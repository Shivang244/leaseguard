output "cloudfront_url" {
  value = "https://${aws_cloudfront_distribution.web.domain_name}"
}

output "api_endpoint" {
  value = aws_apigatewayv2_api.http.api_endpoint
}

output "vault_bucket" {
  value = aws_s3_bucket.vault.id
}

output "sqs_jobs_queue_url" {
  value = aws_sqs_queue.jobs.id
}

output "sqs_dlq_url" {
  value = aws_sqs_queue.dlq.id
}

output "step_function_arn" {
  value = aws_sfn_state_machine.review_workflow.arn
}

output "ec2_worker_instance_id" {
  value = aws_instance.ocr_worker.id
}

output "cognito_user_pool_id" {
  value = aws_cognito_user_pool.users.id
}
