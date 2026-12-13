locals {
  lambda_function_name = "${var.project_name}-handler"
  lambda_source_path   = "${path.module}/lambda/contact_handler.py"
  lambda_zip_path      = "${path.module}/contact_handler.zip"
  common_tags = {
    Project   = var.project_name
    ManagedBy = "Terraform"
  }
}

data "aws_caller_identity" "current" {}
