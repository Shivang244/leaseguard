# 7-day CloudWatch log retention caps avoid lingering storage fees
resource "aws_cloudwatch_log_group" "api" {
  name              = "/aws/lambda/${aws_lambda_function.create_upload.function_name}"
  retention_in_days = 7
}

resource "aws_cloudwatch_log_group" "analyze" {
  name              = "/aws/lambda/${aws_lambda_function.analyze_clauses.function_name}"
  retention_in_days = 7
}

# Alert immediately if any poison PDF lands in the Dead-Letter Queue
resource "aws_cloudwatch_metric_alarm" "dlq_non_empty" {
  alarm_name          = "${var.project_name}-dlq-alarm-${var.environment}"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "ApproximateNumberOfMessagesVisible"
  namespace           = "AWS/SQS"
  period              = 300
  statistic           = "Sum"
  threshold           = 0
  alarm_description   = "One or more PDF OCR jobs exhausted 3 retries and entered the DLQ"
  dimensions = {
    QueueName = aws_sqs_queue.dlq.name
  }
}

# Automated monthly spend anomaly alert (configure limit in terraform.tfvars if needed)
resource "aws_budgets_budget" "monthly_cost_guard" {
  name         = "${var.project_name}-monthly-cost-guard"
  budget_type  = "COST"
  limit_amount = "25.0"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "ACTUAL"
    subscriber_email_addresses = [var.alert_email]
  }
}
