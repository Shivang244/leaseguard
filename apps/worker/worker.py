"""Dockerized EC2 SQS worker: long-polls S3 upload events, runs PyMuPDF/OCR, triggers analysis."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path
from urllib.parse import unquote_plus

import boto3

from apps.api.shared.analyzer import analyze_extracted_document
from apps.api.shared.schemas import ReviewStatus
from apps.worker.extractor import extract_pdf_blocks


def _aws_client(service: str):
    endpoint = os.getenv("LOCALSTACK_ENDPOINT") or None
    region = os.getenv("AWS_REGION", "ap-south-1")
    kwargs = {"region_name": region}
    if endpoint and os.getenv("STORAGE_MODE") == "localstack":
        kwargs["endpoint_url"] = endpoint
        kwargs["aws_access_key_id"] = os.getenv("AWS_ACCESS_KEY_ID", "test")
        kwargs["aws_secret_access_key"] = os.getenv("AWS_SECRET_ACCESS_KEY", "test")
    return boto3.client(service, **kwargs)


def process_s3_event(bucket: str, key: str) -> None:
    s3 = _aws_client("s3")
    ddb = _aws_client("dynamodb")
    table = os.getenv("DDB_TABLE", "leaseguard-reviews")
    sfn_arn = os.getenv("STEP_FUNCTION_ARN", "")

    # Expected key: raw/<review_id>/<filename>.pdf
    parts = key.split("/")
    review_id = parts[1] if len(parts) >= 3 else Path(key).stem

    ddb.update_item(
        TableName=table,
        Key={"review_id": {"S": review_id}},
        UpdateExpression="SET #s = :st",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":st": {"S": ReviewStatus.EXTRACTING.value}},
    )

    with tempfile.TemporaryDirectory() as tmp:
        pdf_path = Path(tmp) / "input.pdf"
        s3.download_file(bucket, key, str(pdf_path))
        extracted = extract_pdf_blocks(pdf_path, review_id=review_id, ocr_engine=os.getenv("OCR_ENGINE", "pymupdf"))

    extracted_key = f"extracted/{review_id}/extracted.json"
    s3.put_object(
        Bucket=bucket,
        Key=extracted_key,
        Body=extracted.model_dump_json().encode("utf-8"),
        ContentType="application/json",
    )

    if sfn_arn:
        sfn = _aws_client("stepfunctions")
        sfn.start_execution(
            stateMachineArn=sfn_arn,
            name=f"review-{review_id}-{int(time.time())}",
            input=json.dumps({"review_id": review_id, "bucket": bucket, "extracted_key": extracted_key}),
        )
        return

    # LocalStack / direct mode fallback: analyze inline when Step Functions isn't wired
    item = ddb.get_item(TableName=table, Key={"review_id": {"S": review_id}}).get("Item", {})
    doc_type = item.get("doc_type", {}).get("S", "lease")
    score, summary, flags, provider_used = analyze_extracted_document(extracted, doc_type=doc_type)

    ddb.update_item(
        TableName=table,
        Key={"review_id": {"S": review_id}},
        UpdateExpression=(
            "SET #s = :st, extracted_key = :ek, page_count = :pc, risk_score = :rs, "
            "summary = :sm, flags_json = :fj, llm_provider = :lp, ocr_engine = :oe"
        ),
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={
            ":st": {"S": ReviewStatus.READY.value},
            ":ek": {"S": extracted_key},
            ":pc": {"N": str(extracted.page_count)},
            ":rs": {"N": str(score)},
            ":sm": {"S": summary},
            ":fj": {"S": json.dumps([f.model_dump() for f in flags])},
            ":lp": {"S": provider_used},
            ":oe": {"S": extracted.engine},
        },
    )


def main() -> None:
    queue_url = os.environ["SQS_QUEUE_URL"]
    sqs = _aws_client("sqs")
    print(f"[LeaseGuard Worker] Long-polling SQS queue: {queue_url}")
    while True:
        resp = sqs.receive_message(
            QueueUrl=queue_url,
            MaxNumberOfMessages=1,
            WaitTimeSeconds=20,  # Long polling cuts unnecessary empty receives
        )
        for msg in resp.get("Messages", []):
            body = json.loads(msg["Body"])
            if body.get("Event") == "s3:TestEvent":
                sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=msg["ReceiptHandle"])
                continue
            records = body.get("Records", [])
            if records:
                for rec in records:
                    bkt = rec["s3"]["bucket"]["name"]
                    key = unquote_plus(rec["s3"]["object"]["key"])
                    process_s3_event(bkt, key)
            elif "bucket" in body and "key" in body:
                process_s3_event(body["bucket"], body["key"])
            sqs.delete_message(QueueUrl=queue_url, ReceiptHandle=msg["ReceiptHandle"])


if __name__ == "__main__":
    main()
