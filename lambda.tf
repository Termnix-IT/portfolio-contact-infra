data "archive_file" "lambda" {
  type        = "zip"
  source_file = local.lambda_source_path
  output_path = local.lambda_zip_path
}

resource "aws_lambda_function" "contact" {
  function_name                  = local.lambda_function_name
  role                           = aws_iam_role.lambda.arn
  handler                        = "contact_handler.lambda_handler"
  runtime                        = "python3.12"
  filename                       = data.archive_file.lambda.output_path
  source_code_hash               = data.archive_file.lambda.output_base64sha256
  timeout                        = 10
  memory_size                    = 128
  reserved_concurrent_executions = var.lambda_reserved_concurrency

  environment {
    variables = {
      ALLOWED_ORIGINS  = join(",", var.allowed_origins)
      CONTACT_TO_EMAIL = var.contact_to_email
      SES_FROM_EMAIL   = var.ses_from_email
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.lambda,
    aws_iam_role_policy.lambda,
  ]

  tags = local.common_tags
}

resource "aws_lambda_function_url" "contact" {
  function_name      = aws_lambda_function.contact.function_name
  authorization_type = "NONE"

  cors {
    allow_credentials = false
    allow_headers     = ["content-type"]
    allow_methods     = ["POST"]
    allow_origins     = var.allowed_origins
    max_age           = 300
  }
}

resource "aws_lambda_permission" "allow_function_url" {
  statement_id           = "AllowFunctionUrlInvoke"
  action                 = "lambda:InvokeFunctionUrl"
  function_name          = aws_lambda_function.contact.function_name
  principal              = "*"
  function_url_auth_type = "NONE"
}

resource "aws_lambda_permission" "allow_function_url_invoke_function" {
  statement_id             = "AllowFunctionUrlInvokeFunction"
  action                   = "lambda:InvokeFunction"
  function_name            = aws_lambda_function.contact.function_name
  principal                = "*"
  invoked_via_function_url = true
}
