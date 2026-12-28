variable "aws_region" {
  description = "Primary AWS region (Mumbai ap-south-1)"
  type        = string
  default     = "ap-south-1"
}

variable "project_name" {
  type    = string
  default = "leaseguard"
}

variable "environment" {
  type    = string
  default = "dev"
}

variable "alert_email" {
  description = "Email for $1 AWS Budget & DLQ CloudWatch alarms"
  type        = string
  default     = "replace-me@example.com"
}

variable "gemini_api_key" {
  description = "Free-tier Gemini API key injected into Analyzer Lambda (set via TF_VAR_gemini_api_key)"
  type        = string
  sensitive   = true
  default     = ""
}

variable "gemini_model" {
  type    = string
  default = "gemini-3.1-flash-lite"
}

variable "ec2_instance_type" {
  description = "Free-tier eligible EC2 type for the Dockerized OCR worker"
  type        = string
  default     = "t3.micro"
}
