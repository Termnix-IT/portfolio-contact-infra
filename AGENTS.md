# AGENTS.md

## Project Overview
- This directory contains Terraform for the portfolio contact form backend.
- The MVP architecture is `Lambda Function URL -> Lambda -> Amazon SES`.
- DNS and SES verification records are managed with Route 53.
- The target AWS region is `ap-northeast-1`.
- The related static portfolio site lives outside this directory at `C:\Users\lugep\デスクトップ\ProjectFolder\WebProject\PortfolioPage`.

## Current Status
- The intended domain is `termnix-it.jp`.
- Initial Terraform apply has completed and created the Lambda Function URL, Route 53 hosted zone, SES identity/DKIM records, IAM role/policy, and CloudWatch Logs group.
- Function URL: `https://74lhuwdzmjjv6rfhk6auutx5gq0okeyl.lambda-url.ap-northeast-1.on.aws/`.
- Route 53 hosted zone ID: `Z044555217D7LP82BNGNY`.
- SES domain verification and DKIM verification cannot complete until the domain's name servers are delegated to the Route 53 hosted zone created by this stack.
- The user has registered the Route 53 name servers at お名前.com; public DNS propagation and SES verification may still be pending.

## Key Commands
- `terraform init`: install Terraform providers.
- `terraform fmt -check`: check Terraform formatting.
- `terraform validate`: validate Terraform syntax and provider schema.
- `terraform plan`: inspect the AWS changes before creation.
- `python -m py_compile .\lambda\contact_handler.py`: syntax-check the Lambda handler.

## Repository Structure
- `main.tf`: AWS resources for Route 53, SES, IAM, Lambda, Function URL, and CloudWatch Logs.
- `variables.tf`: Terraform inputs and validation rules.
- `outputs.tf`: Function URL, Route 53 name servers, hosted zone ID, and SES identity ARN.
- `versions.tf`: Terraform and provider version constraints.
- `lambda/contact_handler.py`: Python Lambda handler for validating contact form payloads and sending SES email.
- `README.md`: operational notes and `terraform.tfvars` example.
- `iam-policies/terraform-contactpage-policy.json`: IAM policy example for the Terraform execution principal.
- `権限付与手順.md`: Japanese console steps for attaching the Terraform execution policy.

## Configuration Rules
- Put local values in `terraform.tfvars`; do not hard-code them into `main.tf`.
- Keep each `allowed_origins` entry as an origin only, such as `https://example.com`; do not include `/contact.html` or a trailing slash.
- `cloudfront_domain_name` must be the CloudFront distribution hostname only, such as `dxxxxxxxxxxxxx.cloudfront.net`; do not include `https://`.
- Use `ses_from_email` as a sender on the verified domain, such as `noreply@example.com`.
- Treat `contact_to_email` as sensitive.
- Leave `lambda_reserved_concurrency` unset unless the AWS account has enough Lambda concurrency quota; low quotas can make `PutFunctionConcurrency` fail.

## Security And Secrets
- Do not print or expose `terraform.tfvars`, `terraform.tfstate`, or `terraform.tfstate.*`.
- Do not commit local state, local variable files, ZIP artifacts, `.terraform/`, or Python cache files.
- Lambda logs must not include message bodies or email addresses.
- User-submitted email addresses should be used as `Reply-To`, not as the SES `From` address.
- Keep CORS restricted to the portfolio site origin.
- Public Lambda Function URL access requires both `lambda:InvokeFunctionUrl` and `lambda:InvokeFunction` resource permissions for new function URLs.

## Testing And Validation
- For Terraform-only edits, run `terraform fmt -check` and `terraform validate`.
- For Lambda handler edits, also run `python -m py_compile .\lambda\contact_handler.py`.
- Run `terraform plan` before any proposed AWS change, but inspect the output for wrong domains, origins, or CloudFront aliases before applying.
- Do not rely on SES email sending tests until domain verification, DKIM verification, and SES sandbox status are confirmed.
- If `terraform apply` fails with `AccessDenied`, do not retry repeatedly. Confirm the AWS principal has Route 53, SES, IAM, Lambda, and CloudWatch Logs creation permissions.

## Agent Workflow Notes
- This directory is a Git repository connected to `https://github.com/Termnix-IT/portfolio-contact-infra.git`.
- Preserve user-filled `terraform.tfvars` and state files. Do not rewrite or delete them.
- If Route 53 NS delegation is not complete, SES verification will remain pending even though Terraform can create the identity and DNS records.
- Before NS delegation, ensure any existing CloudFront DNS records needed for the portfolio site are represented in Route 53 to avoid breaking the site.
