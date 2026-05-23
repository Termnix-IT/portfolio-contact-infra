# 問い合わせフォーム AWS 基盤

既存ポートフォリオサイトの `contact.html` から送信された問い合わせを、Lambda Function URL で受け取り、Amazon SES で管理者宛に送信するための Terraform 構成です。

## 構成

```text
contact.html
  -> Lambda Function URL
  -> Lambda
  -> Amazon SES
  -> 管理者メール
```

DNS とメール認証は Route 53 で管理します。

```text
Route 53 Hosted Zone
  -> SES domain verification TXT
  -> SES DKIM CNAME
  -> SPF TXT
  -> DMARC TXT
```

## 前提

- AWS region は `ap-northeast-1`
- ドメイン取得済み
- レジストラ側で NS を Route 53 に委任できる
- SES sandbox の状態を確認できる
- 既存の S3 / CloudFront 配信に使っている DNS レコードを Route 53 側へ移行できる

> 初回 `terraform apply` 後に出力される `route53_name_servers` をレジストラ側に設定します。NS 委任が反映されるまでは、SES domain identity と DKIM は検証完了になりません。

## 注意

Route 53 Hosted Zone を作成しただけでは、ドメインの権威 DNS は切り替わりません。`terraform apply` 後に出力される `route53_name_servers` をレジストラ側に設定して、NS 委任を行います。

既存サイトで独自ドメインを使っている場合、NS 委任前に CloudFront の alias record も Route 53 側に用意してください。用意しないまま NS を切り替えると、既存サイトが名前解決できなくなります。

## 現在の出力値

```text
lambda_function_url = https://74lhuwdzmjjv6rfhk6auutx5gq0okeyl.lambda-url.ap-northeast-1.on.aws/
route53_zone_id     = Z044555217D7LP82BNGNY
ses_identity        = arn:aws:ses:ap-northeast-1:277048079345:identity/termnix-it.jp
```

お名前.com側へ設定するRoute 53 name serverは以下です。

```text
ns-1098.awsdns-09.org
ns-1613.awsdns-09.co.uk
ns-197.awsdns-24.com
ns-873.awsdns-45.net
```

## terraform.tfvars 例

`terraform.tfvars.example` を `terraform.tfvars` にコピーして、ローカル環境の値を入れてください。`terraform.tfvars` は秘密値を含むため Git 管理しません。

```hcl
domain_name      = "example.com"
allowed_origins  = ["https://example.com", "https://www.example.com"]
ses_from_email   = "noreply@example.com"
contact_to_email = "owner@example.com"

# 既存 CloudFront distribution を apex / www に向ける場合だけ有効化する。
create_cloudfront_alias_records = true
cloudfront_domain_name          = "dxxxxxxxxxxxxx.cloudfront.net"
create_www_alias_record         = true
```

## 適用手順

```powershell
terraform init
terraform plan
terraform apply
```

実行ユーザーには、少なくとも Route 53 hosted zone / record、SES domain identity / DKIM、IAM role / inline policy、Lambda function / Function URL、CloudWatch Logs log group を作成できる権限が必要です。権限が不足している場合、`terraform apply` は `AccessDenied` で停止します。

このリポジトリには、現在の構成向けのIAMポリシー例として `iam-policies/terraform-contactpage-policy.json` を置いています。AWS IAMでこのポリシーを作成し、Terraformを実行するIAMユーザーまたはロールへ付与してください。

`terraform apply` 後、レジストラ側に `route53_name_servers` を設定します。DNS 反映後に SES domain identity と DKIM が検証されます。Terraform は SES 検証完了を待たないため、NS 委任後に AWS console または SES API で検証状態を確認してください。

SES が sandbox のままだと、未検証の宛先へ送信できません。本番運用する場合は SES production access の申請も確認してください。

## フロントエンド接続

`lambda_function_url` の出力値を `contact.html` / `static/main.js` の送信先として使います。

送信 payload は以下を想定しています。

```json
{
  "name": "Your Name",
  "email": "your@example.com",
  "topic": "technical-question",
  "message": "問い合わせ本文",
  "_gotcha": ""
}
```

## セキュリティ方針

- CORS は `allowed_origins` のみ許可
- Lambda Function URL の公開呼び出し用に `lambda:InvokeFunctionUrl` と `lambda:InvokeFunction` の両方を resource-based policy で許可する
- Lambda実行ロールのSES送信権限は `ses:FromAddress` 条件で `ses_from_email` のみに制限する
- Lambda 側で入力値を検証
- honeypot フィールド `_gotcha` を確認
- 問い合わせ内容は保存しない
- CloudWatch Logs に本文やメールアドレスを出力しない
- Lambda reserved concurrency は、アカウントの同時実行数クォータに余裕がある場合だけ設定する

## Lambda reserved concurrency

`lambda_reserved_concurrency` はデフォルトで `null` です。AWSアカウントの同時実行数クォータが低い状態で小さい値を予約すると、未予約同時実行数がAWSの最低値を下回り、`PutFunctionConcurrency` が失敗します。

将来クォータに余裕ができたら、`terraform.tfvars` に以下のように追加して制限できます。

```hcl
lambda_reserved_concurrency = 2
```
