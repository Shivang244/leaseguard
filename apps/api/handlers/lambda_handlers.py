"""AWS Lambda handlers for API Gateway HTTP API and Step Functions tasks."""

from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any

import boto3

from apps.api.shared.analyzer import analyze_extracted_document
from apps.api.shared.schemas import ExtractedDocument, ReviewStatus

REGION = os.getenv("AWS_REGION", "ap-south-1")
BUCKET = os.getenv("S3_BUCKET", "")
TABLE = os.getenv("DDB_TABLE", "leaseguard-reviews")
TTL_SECONDS = 86400  # 24-hour ephemeral zero-retention vault


def _client(service: str):
    endpoint = os.getenv("LOCALSTACK_ENDPOINT") or None
    kwargs: dict[str, Any] = {"region_name": REGION}
    if endpoint and os.getenv("STORAGE_MODE") == "localstack":
        kwargs["endpoint_url"] = endpoint
    return boto3.client(service, **kwargs)


def _resp(status: int, body: dict[str, Any]) -> dict[str, Any]:
    return {
        "statusCode": status,
        "headers": {
            "Content-Type": "application/json",
            "Access-Control-Allow-Origin": "*",
        },
        "body": json.dumps(body),
    }


def _owner_from_event(event: dict[str, Any]) -> str:
    claims = (
        event.get("requestContext", {})
        .get("authorizer", {})
        .get("jwt", {})
        .get("claims", {})
    )
    if claims.get("sub"):
        return str(claims["sub"])
    headers = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    return headers.get("x-guest-id", "guest")


def create_upload_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    body = json.loads(event.get("body") or "{}")
    filename = str(body.get("filename") or "contract.pdf").replace("/", "_")
    doc_type = str(body.get("doc_type") or "lease")
    owner = _owner_from_event(event)
    review_id = f"rev_{uuid.uuid4().hex[:10]}"
    s3_key = f"raw/{review_id}/{filename}"
    now = int(time.time())

    ddb = _client("dynamodb")
    ddb.put_item(
        TableName=TABLE,
        Item={
            "review_id": {"S": review_id},
            "owner_id": {"S": owner},
            "filename": {"S": filename},
            "doc_type": {"S": doc_type},
            "status": {"S": ReviewStatus.PENDING.value},
            "s3_key": {"S": s3_key},
            "created_at": {"N": str(now)},
            "expires_at": {"N": str(now + TTL_SECONDS)},
        },
    )

    s3 = _client("s3")
    upload_url = s3.generate_presigned_url(
        "put_object",
        Params={"Bucket": BUCKET, "Key": s3_key, "ContentType": "application/pdf"},
        ExpiresIn=300,
    )
    return _resp(200, {"review_id": review_id, "s3_key": s3_key, "upload_url": upload_url, "expires_at": now + TTL_SECONDS})


def get_review_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    review_id = (event.get("pathParameters") or {}).get("id", "")
    ddb = _client("dynamodb")
    item = ddb.get_item(TableName=TABLE, Key={"review_id": {"S": review_id}}).get("Item")
    if not item:
        return _resp(404, {"error": "Review not found"})

    s3 = _client("s3")
    s3_key = item["s3_key"]["S"]
    pdf_url = s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": BUCKET, "Key": s3_key},
        ExpiresIn=300,
    )
    return _resp(
        200,
        {
            "review_id": review_id,
            "filename": item["filename"]["S"],
            "doc_type": item.get("doc_type", {}).get("S", "lease"),
            "status": item["status"]["S"],
            "page_count": int(item.get("page_count", {}).get("N", "0")),
            "risk_score": int(item.get("risk_score", {}).get("N", "0")),
            "summary": item.get("summary", {}).get("S", ""),
            "llm_provider": item.get("llm_provider", {}).get("S", ""),
            "ocr_engine": item.get("ocr_engine", {}).get("S", ""),
            "flags": json.loads(item.get("flags_json", {}).get("S", "[]")),
            "expires_at_epoch": int(item.get("expires_at", {}).get("N", "0")),
            "pdf_url": pdf_url,
        },
    )


def delete_review_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    review_id = (event.get("pathParameters") or {}).get("id", "")
    ddb = _client("dynamodb")
    item = ddb.get_item(TableName=TABLE, Key={"review_id": {"S": review_id}}).get("Item")
    if not item:
        return _resp(404, {"error": "Review not found"})

    s3 = _client("s3")
    s3.delete_object(Bucket=BUCKET, Key=item["s3_key"]["S"])
    if "extracted_key" in item:
        s3.delete_object(Bucket=BUCKET, Key=item["extracted_key"]["S"])
    ddb.delete_item(TableName=TABLE, Key={"review_id": {"S": review_id}})
    return _resp(200, {"deleted": True, "review_id": review_id})


def analyze_clauses_sfn_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """Step Functions task: fetches extracted.json from S3, runs Gemini/Bedrock risk analyzer, persists."""
    review_id = event["review_id"]
    bucket = event["bucket"]
    extracted_key = event["extracted_key"]

    s3 = _client("s3")
    ddb = _client("dynamodb")

    raw = s3.get_object(Bucket=bucket, Key=extracted_key)["Body"].read().decode("utf-8")
    extracted = ExtractedDocument.model_validate_json(raw)
    item = ddb.get_item(TableName=TABLE, Key={"review_id": {"S": review_id}}).get("Item", {})
    doc_type = item.get("doc_type", {}).get("S", "lease")

    score, summary, flags, provider_used = analyze_extracted_document(extracted, doc_type=doc_type)

    ddb.update_item(
        TableName=TABLE,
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
    return {"review_id": review_id, "risk_score": score, "flags_count": len(flags), "status": "READY"}


def mark_failed_sfn_handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    review_id = event.get("review_id", "")
    err = str(event.get("error", "Processing failed"))[:300]
    ddb = _client("dynamodb")
    ddb.update_item(
        TableName=TABLE,
        Key={"review_id": {"S": review_id}},
        UpdateExpression="SET #s = :st, error_message = :em",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":st": {"S": ReviewStatus.FAILED.value}, ":em": {"S": err}},
    )
    return {"review_id": review_id, "status": "FAILED"}
