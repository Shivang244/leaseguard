# Dead-Letter Queue isolates poison/corrupt PDFs after 3 retries
resource "aws_sqs_queue" "dlq" {
  name                      = "${var.project_name}-ocr-dlq-${var.environment}"
  message_retention_seconds = 604800 # 7 days
}

# Main OCR Jobs Queue (20s long polling minimizes empty receives)
resource "aws_sqs_queue" "jobs" {
  name                       = "${var.project_name}-ocr-jobs-${var.environment}"
  visibility_timeout_seconds = 180
  receive_wait_time_seconds  = 20
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.dlq.arn
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue_policy" "allow_s3" {
  queue_url = aws_sqs_queue.jobs.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect    = "Allow"
        Principal = { Service = "s3.amazonaws.com" }
        Action    = "sqs:SendMessage"
        Resource  = aws_sqs_queue.jobs.arn
        Condition = {
          ArnEquals = { "aws:SourceArn" = aws_s3_bucket.vault.arn }
        }
      }
    ]
  })
}

resource "aws_s3_bucket_notification" "pdf_uploaded" {
  bucket = aws_s3_bucket.vault.id
  queue {
    queue_arn     = aws_sqs_queue.jobs.arn
    events        = ["s3:ObjectCreated:*"]
    filter_prefix = "raw/"
    filter_suffix = ".pdf"
  }
  depends_on = [aws_sqs_queue_policy.allow_s3]
}
