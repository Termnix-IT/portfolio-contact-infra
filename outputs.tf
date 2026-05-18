output "route53_name_servers" {
  description = "Name servers to configure at the domain registrar."
  value       = aws_route53_zone.primary.name_servers
}

output "route53_zone_id" {
  description = "Route 53 hosted zone ID."
  value       = aws_route53_zone.primary.zone_id
}

output "lambda_function_url" {
  description = "Contact form Lambda Function URL."
  value       = aws_lambda_function_url.contact.function_url
}

output "ses_domain_identity_arn" {
  description = "SES domain identity ARN."
  value       = aws_ses_domain_identity.primary.arn
}
