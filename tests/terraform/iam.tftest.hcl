mock_provider "aws" {
  override_during = plan

  mock_data "aws_caller_identity" {
    defaults = { account_id = "123456789012" }
  }

  mock_resource "aws_ses_domain_identity" {
    override_during = plan
    defaults        = { arn = "arn:aws:ses:ap-northeast-1:123456789012:identity/example.com" }
  }

  mock_resource "aws_cloudwatch_log_group" {
    override_during = plan
    defaults        = { arn = "arn:aws:logs:ap-northeast-1:123456789012:log-group:/aws/lambda/portfolio-contact-handler" }
  }

  mock_resource "aws_ses_domain_dkim" {
    defaults = { dkim_tokens = ["first", "second", "third"] }
  }
}

mock_provider "archive" {}

variables {
  aws_region                      = "ap-northeast-1"
  project_name                    = "portfolio-contact"
  domain_name                     = "example.com"
  allowed_origins                 = ["https://example.com"]
  ses_from_email                  = "sender@example.com"
  contact_to_email                = "inbox@example.com"
  create_cloudfront_alias_records = false
}

run "only_send_contact_notifications" {
  command = plan

  assert {
    condition = (
      length(jsondecode(aws_iam_role_policy.lambda.policy).Statement) == 2 &&
      jsondecode(aws_iam_role_policy.lambda.policy).Statement[1] == {
        Effect = "Allow"
        Action = "ses:SendEmail"
        Resource = [
          "arn:aws:ses:ap-northeast-1:123456789012:identity/example.com",
          "arn:aws:ses:ap-northeast-1:123456789012:identity/sender@example.com",
          "arn:aws:ses:ap-northeast-1:123456789012:identity/inbox@example.com"
        ]
        Condition = {
          StringEquals                = { "ses:FromAddress" = "sender@example.com" }
          "ForAllValues:StringEquals" = { "ses:Recipients" = ["inbox@example.com"] }
          Null                        = { "ses:Recipients" = "false" }
        }
      }
    )
    error_message = "SES の送信アクション、認証済み ID、送信元、宛先の制約を確認してください。"
  }
}

run "maintenance_policy_cannot_change_roles_or_send_mail" {
  command = plan

  assert {
    condition = alltrue(flatten([
      for statement in jsondecode(file("iam-policies/terraform-contactpage-policy.json")).Statement : [
        for action in flatten([statement.Action]) : (
          (action == "lambda:UpdateFunctionCode" && statement.Resource == "arn:aws:lambda:${var.aws_region}:123456789012:function:${var.project_name}-handler") ||
          can(regex("^[a-z0-9]+:(Get|List|Describe)[A-Za-z0-9]+$", action))
          ) && (
          statement.Resource != "*" || (
            contains(["ses:GetIdentityVerificationAttributes", "ses:GetIdentityDkimAttributes", "logs:DescribeLogGroups"], action) &&
            try(statement.Condition.StringEquals["aws:RequestedRegion"], "") == var.aws_region
          )
        )
      ]
    ]))
    error_message = "通常運用で許可する変更は対象関数のコード更新のみです。"
  }
}
