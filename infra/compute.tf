# Package Lambda code cleanly (zipped from apps/api/handlers)
data "archive_file" "api_zip" {
  type        = "zip"
  source_dir  = "${path.module}/../apps/api/handlers"
  output_path = "${path.module}/build/api.zip"
}

# Least-privilege IAM Role for Lambda functions
resource "aws_iam_role" "lambda_exec" {
  name = "${var.project_name}-lambda-role-${var.environment}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "lambda.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "lambda_scoped" {
  name = "leaseguard-lambda-scoped"
  role = aws_iam_role.lambda_exec.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["logs:CreateLogGroup", "logs:CreateLogStream", "logs:PutLogEvents"]
        Resource = "arn:aws:logs:${var.aws_region}:*:*"
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = "${aws_s3_bucket.vault.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:GetItem", "dynamodb:PutItem", "dynamodb:UpdateItem", "dynamodb:DeleteItem", "dynamodb:Query"]
        Resource = [aws_dynamodb_table.reviews.arn, "${aws_dynamodb_table.reviews.arn}/index/*"]
      }
    ]
  })
}

resource "aws_lambda_function" "create_upload" {
  function_name    = "${var.project_name}-create-upload-${var.environment}"
  role             = aws_iam_role.lambda_exec.arn
  runtime          = "python3.13"
  handler          = "lambda_handlers.create_upload_handler"
  filename         = data.archive_file.api_zip.output_path
  source_code_hash = data.archive_file.api_zip.output_base64sha256
  timeout          = 15
  memory_size      = 256
  environment {
    variables = {
      S3_BUCKET = aws_s3_bucket.vault.id
      DDB_TABLE = aws_dynamodb_table.reviews.name
    }
  }
}

resource "aws_lambda_function" "get_review" {
  function_name    = "${var.project_name}-get-review-${var.environment}"
  role             = aws_iam_role.lambda_exec.arn
  runtime          = "python3.13"
  handler          = "lambda_handlers.get_review_handler"
  filename         = data.archive_file.api_zip.output_path
  source_code_hash = data.archive_file.api_zip.output_base64sha256
  timeout          = 15
  memory_size      = 256
  environment {
    variables = {
      S3_BUCKET = aws_s3_bucket.vault.id
      DDB_TABLE = aws_dynamodb_table.reviews.name
    }
  }
}

resource "aws_lambda_function" "delete_review" {
  function_name    = "${var.project_name}-delete-review-${var.environment}"
  role             = aws_iam_role.lambda_exec.arn
  runtime          = "python3.13"
  handler          = "lambda_handlers.delete_review_handler"
  filename         = data.archive_file.api_zip.output_path
  source_code_hash = data.archive_file.api_zip.output_base64sha256
  timeout          = 15
  memory_size      = 256
  environment {
    variables = {
      S3_BUCKET = aws_s3_bucket.vault.id
      DDB_TABLE = aws_dynamodb_table.reviews.name
    }
  }
}

resource "aws_lambda_function" "analyze_clauses" {
  function_name    = "${var.project_name}-analyze-clauses-${var.environment}"
  role             = aws_iam_role.lambda_exec.arn
  runtime          = "python3.13"
  handler          = "lambda_handlers.analyze_clauses_sfn_handler"
  filename         = data.archive_file.api_zip.output_path
  source_code_hash = data.archive_file.api_zip.output_base64sha256
  timeout          = 60
  memory_size      = 512
  environment {
    variables = {
      S3_BUCKET      = aws_s3_bucket.vault.id
      DDB_TABLE      = aws_dynamodb_table.reviews.name
      LLM_PROVIDER   = "gemini"
      GEMINI_MODEL   = var.gemini_model
      GEMINI_API_KEY = var.gemini_api_key
    }
  }
}

resource "aws_lambda_function" "mark_failed" {
  function_name    = "${var.project_name}-mark-failed-${var.environment}"
  role             = aws_iam_role.lambda_exec.arn
  runtime          = "python3.13"
  handler          = "lambda_handlers.mark_failed_sfn_handler"
  filename         = data.archive_file.api_zip.output_path
  source_code_hash = data.archive_file.api_zip.output_base64sha256
  timeout          = 15
  memory_size      = 128
  environment {
    variables = {
      DDB_TABLE = aws_dynamodb_table.reviews.name
    }
  }
}

# Step Functions State Machine
resource "aws_iam_role" "sfn_role" {
  name = "${var.project_name}-sfn-role-${var.environment}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "states.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "sfn_invoke" {
  name = "invoke-leaseguard-lambdas"
  role = aws_iam_role.sfn_role.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["lambda:InvokeFunction"]
      Resource = [aws_lambda_function.analyze_clauses.arn, aws_lambda_function.mark_failed.arn]
    }]
  })
}

resource "aws_sfn_state_machine" "review_workflow" {
  name     = "${var.project_name}-review-workflow-${var.environment}"
  role_arn = aws_iam_role.sfn_role.arn
  definition = templatefile("${path.module}/state_machine.asl.json", {
    analyze_lambda_arn     = aws_lambda_function.analyze_clauses.arn
    mark_failed_lambda_arn = aws_lambda_function.mark_failed.arn
  })
}

# EC2 OCR Worker (t3.micro in public subnet with outbound-only SG — avoids NAT Gateway overhead)
resource "aws_security_group" "worker" {
  name        = "${var.project_name}-worker-sg-${var.environment}"
  description = "Outbound-only SG for SQS polling OCR worker (no open SSH/HTTP ports)"
  vpc_id      = data.aws_vpc.default.id

  egress {
    from_port   = 0
    to_port     = 0
    protocol    = "-1"
    cidr_blocks = ["0.0.0.0/0"]
  }
}

resource "aws_iam_role" "worker_role" {
  name = "${var.project_name}-ec2-worker-role-${var.environment}"
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow"
      Principal = { Service = "ec2.amazonaws.com" }
      Action    = "sts:AssumeRole"
    }]
  })
}

resource "aws_iam_role_policy" "worker_scoped" {
  name = "leaseguard-worker-scoped"
  role = aws_iam_role.worker_role.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect   = "Allow"
        Action   = ["sqs:ReceiveMessage", "sqs:DeleteMessage", "sqs:GetQueueAttributes"]
        Resource = aws_sqs_queue.jobs.arn
      },
      {
        Effect   = "Allow"
        Action   = ["s3:GetObject", "s3:PutObject"]
        Resource = "${aws_s3_bucket.vault.arn}/*"
      },
      {
        Effect   = "Allow"
        Action   = ["dynamodb:UpdateItem", "dynamodb:GetItem"]
        Resource = aws_dynamodb_table.reviews.arn
      },
      {
        Effect   = "Allow"
        Action   = ["states:StartExecution"]
        Resource = aws_sfn_state_machine.review_workflow.arn
      }
    ]
  })
}

resource "aws_iam_instance_profile" "worker" {
  name = "${var.project_name}-worker-profile-${var.environment}"
  role = aws_iam_role.worker_role.name
}

resource "aws_instance" "ocr_worker" {
  ami                         = data.aws_ami.al2023.id
  instance_type               = var.ec2_instance_type
  subnet_id                   = data.aws_subnets.default.ids[0]
  vpc_security_group_ids      = [aws_security_group.worker.id]
  iam_instance_profile        = aws_iam_instance_profile.worker.name
  associate_public_ip_address = true

  root_block_device {
    volume_size = 8
    volume_type = "gp3"
    encrypted   = true
  }

  user_data = <<-EOF
    #!/bin/bash
    set -euxo pipefail
    dnf install -y docker git
    systemctl enable --now docker
    printf '%s\n' \
      "AWS_REGION=${var.aws_region}" \
      "S3_BUCKET=${aws_s3_bucket.vault.id}" \
      "SQS_QUEUE_URL=${aws_sqs_queue.jobs.id}" \
      "DDB_TABLE=${aws_dynamodb_table.reviews.name}" \
      "STEP_FUNCTION_ARN=${aws_sfn_state_machine.review_workflow.arn}" \
      "STORAGE_MODE=aws" \
      > /etc/leaseguard.env
    git clone https://github.com/Shivang244/leaseguard.git /opt/leaseguard
    docker build -f /opt/leaseguard/apps/worker/Dockerfile -t leaseguard-worker /opt/leaseguard
    docker run -d --restart unless-stopped --env-file /etc/leaseguard.env leaseguard-worker
  EOF

  tags = {
    Name = "${var.project_name}-ocr-worker-${var.environment}"
  }
}
