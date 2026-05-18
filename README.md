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

> 現在、`termnix-it.jp` は取得手続き中です。ドメイン取得と NS 委任の準備が完了するまでは、`terraform plan` までに留め、`terraform apply` は実行しないでください。

## 注意

Route 53 Hosted Zone を作成しただけでは、ドメインの権威 DNS は切り替わりません。`terraform apply` 後に出力される `route53_name_servers` をレジストラ側に設定して、NS 委任を行います。

既存サイトで独自ドメインを使っている場合、NS 委任前に CloudFront の alias record も Route 53 側に用意してください。用意しないまま NS を切り替えると、既存サイトが名前解決できなくなります。

## terraform.tfvars 例

`terraform.tfvars.example` を `terraform.tfvars` にコピーして、ローカル環境の値を入れてください。`terraform.tfvars` は秘密値を含むため Git 管理しません。

```hcl
domain_name      = "example.com"
allowed_origin   = "https://example.com"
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

`terraform apply` 後、レジストラ側に `route53_name_servers` を設定します。DNS 反映後に SES domain identity と DKIM が検証されます。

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

- CORS は `allowed_origin` のみ許可
- Lambda 側で入力値を検証
- honeypot フィールド `_gotcha` を確認
- 問い合わせ内容は保存しない
- CloudWatch Logs に本文やメールアドレスを出力しない
- Lambda reserved concurrency を低めに設定
