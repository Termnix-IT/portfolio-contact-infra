variable "aws_region" {
  description = "AWS region for Lambda and SES resources."
  type        = string
  default     = "ap-northeast-1"
}

variable "project_name" {
  description = "Project name used for resource naming."
  type        = string
  default     = "portfolio-contact"
}

variable "domain_name" {
  description = "Domain name managed by Route 53 and verified in SES. Example: example.com"
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z0-9.-]+\\.[A-Za-z]{2,}$", var.domain_name))
    error_message = "domain_name must be a domain name without scheme or path. Example: example.com"
  }
}

variable "allowed_origins" {
  description = "Portfolio site origins allowed to call the Lambda Function URL. Examples: [\"https://example.com\", \"https://www.example.com\"]"
  type        = list(string)

  validation {
    condition     = length(var.allowed_origins) > 0 && alltrue([for origin in var.allowed_origins : can(regex("^https://[^/]+$", origin))])
    error_message = "allowed_origins must contain HTTPS origins without paths or trailing slashes. Example: [\"https://example.com\"]"
  }
}

variable "ses_from_email" {
  description = "Verified sender email address used in the From header. Example: noreply@example.com"
  type        = string

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.ses_from_email))
    error_message = "ses_from_email must be a valid email address. Example: noreply@example.com"
  }
}

variable "contact_to_email" {
  description = "Destination email address that receives contact form notifications."
  type        = string
  sensitive   = true

  validation {
    condition     = can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.contact_to_email))
    error_message = "contact_to_email must be a valid email address."
  }
}

variable "lambda_reserved_concurrency" {
  description = "Reserved concurrency for the contact Lambda to reduce abuse impact. Set null when the account concurrency quota is too low."
  type        = number
  default     = null
}

variable "log_retention_days" {
  description = "CloudWatch Logs retention period for the Lambda function."
  type        = number
  default     = 14
}

variable "dmarc_record_value" {
  description = "DMARC TXT record value for the domain."
  type        = string
  default     = "v=DMARC1; p=none; pct=100; adkim=s; aspf=s"
}

variable "create_cloudfront_alias_records" {
  description = "Create Route 53 apex and www alias records for an existing CloudFront distribution."
  type        = bool
  default     = false
}

variable "cloudfront_domain_name" {
  description = "Existing CloudFront distribution domain name. Example: dxxxxxxxxxxxxx.cloudfront.net"
  type        = string
  default     = ""
}

variable "create_www_alias_record" {
  description = "Create a www alias record when create_cloudfront_alias_records is true."
  type        = bool
  default     = true
}
