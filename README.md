# 問い合わせフォームの AWS 基盤

ポートフォリオの問い合わせを受け取り、Amazon SES で管理者に通知します。
Terraform の管理対象は東京リージョン（`ap-northeast-1`）の Lambda、SES、ログと、関連する IAM・Route 53 の設定です。

```text
/contact.html → Lambda Function URL → Lambda（Python 3.12）→ SES → 管理者メール
```

サイト本体と CloudFront 配信は別管理です。フォームの実装と送信先は、サイト側の
`src/components/ContactForm.astro` にあります。

## 作業の入口

| 目的 | 参照先 |
|---|---|
| AWS に接続せず動作を確認する | [ローカルテスト](#ローカルテスト) |
| 稼働中の環境を変更する | [既存環境の更新](#既存環境の更新) |
| 受信できない原因を調べる | [メールが届かないとき](#メールが届かないとき) |
| 新しい環境を作る | [初回構築](#初回構築) |

## ファイル構成

| ファイル | 役割 |
|---|---|
| `main.tf`、`versions.tf` | 共通設定、Terraform とプロバイダーのバージョン、リージョン |
| `variables.tf`、`outputs.tf` | 入力値の検証と構築後の出力 |
| `dns.tf` | Route 53 ホストゾーンと既存 CloudFront 向けの A / AAAA レコード |
| `ses.tf` | SES ドメイン認証、DKIM、SPF、DMARC と関連する DNS レコード |
| `lambda.tf`、`lambda/contact_handler.py` | ZIP 作成、関数、Function URL、入力検証、メール送信 |
| `iam.tf`、`monitoring.tf` | Lambda 実行ロールと CloudWatch Logs の保存期間 |
| `iam-policies/terraform-contactpage-policy.json` | 既存環境の通常運用向けの権限例。初回構築・IAM 変更は別権限 |
| `tests/`、`.github/workflows/checks.yml` | ハンドラーと IAM の自動テスト、GitHub Actions の検証手順 |

すべての `.tf` は同じディレクトリでまとめて実行します。以下のコマンドはリポジトリ直下で実行してください。

## ローカルテスト

Python 3.12 の標準ライブラリで実行できます。テストでは AWS SDK をモックに置き換えるため、
AWS 認証情報、`terraform.tfvars`、追加パッケージは不要です。実際のメールは送信しません。

```powershell
python -m unittest discover -s tests -v
```

返信先の有無、文字数の境界、HTML のエスケープ、送信失敗時のログ、下記の JSON 例などを検証します。
Terraform の静的検証には Terraform 1.6 以上と、初回にプロバイダーを取得できる環境が必要です。

```powershell
terraform fmt -check
terraform init -backend=false -input=false -lockfile=readonly
terraform validate
```

IAM のテストでは AWS と ZIP 作成をモックに置き換え、架空のアドレスで権限を検証します。CI と同じ Terraform 1.14.6 で実行できます。

```powershell
terraform fmt -check tests/terraform
terraform test -test-directory=tests/terraform
```

GitHub Actions は `main` 宛てのプルリクエストと `main` 更新時にこれらの検証を実行します。
本番環境への接続や適用は行いません。GitHub に反映しても本番の Lambda は更新されません。

## フォームの送信仕様

Function URL に `Content-Type: application/json` で UTF-8 の JSON オブジェクトを POST します。
本文全体は 32 KiB までです。各項目は文字列で、配列や `null` は受け付けません。次の例はテストでも使用します。

```json
{
  "name": "Example",
  "email": "visitor@example.com",
  "topic": "technical-question",
  "message": "問い合わせフォームの動作確認です。",
  "_gotcha": ""
}
```

| 項目 | 入力条件 |
|---|---|
| `name`、`topic` | 必須。各 1〜80 文字 |
| `email` | 任意。ASCII の単一アドレスで 120 文字以内、@ より前は 64 文字以内。空文字または省略で返信先なし |
| `message` | 必須。前後の空白を除いて 10〜2,000 文字 |
| `_gotcha` | ボット対策用の隠し項目。空のまま送信する |

送信元と宛先は設定で固定し、入力されたメールアドレスは返信先（`Reply-To`）と通知本文に使用します。
本文は通知メールに含まれます。Lambda は問い合わせ内容をデータベースに保存せず、本文やアドレスをログにも出力しません。

実行ロールの送信権限は `ses:SendEmail` に限定し、SES の認証ドメイン、送信元、検証済み固定宛先の ARN を指定します。
送信元は `ses:FromAddress`、全宛先は `ses:Recipients` で照合します。宛先がない場合も拒否します。
**送信先は適用後の IAM ポリシーと Lambda 環境変数に含まれます。** 両方の参照権限を運用担当者に限定してください。

CORS ヘッダーは Function URL 側で設定します。Lambda のレスポンスに重ねて追加しないでください。
公開 URL の呼び出しには `lambda:InvokeFunctionUrl` と URL 経由に限定した `lambda:InvokeFunction` を許可しています。
CORS はブラウザ向けの制限なので、公開 URL に対する自動送信を単独では防げません。

## 既存環境の更新

**既存の AWS 環境を管理するには、対応するローカルの state が必要です。** 別の PC に clone した直後や
state が見つからない場合は、先に[復旧手順](#バックアップと復旧)を確認してください。

1. AWS の接続先アカウントとリージョンを確認し、対象環境の `terraform.tfstate` と `terraform.tfvars` が揃っていることを確認します。
2. 対象ファイルを編集します。Lambda の変更は `lambda/contact_handler.py` に加えます。ZIP は自動生成されます。
3. [ローカルテスト](#ローカルテスト)を実行し、以下のコマンドで差分を確認します。

   ```powershell
   terraform init -lockfile=readonly
   terraform plan
   ```

   ホストゾーンの再作成、意図しない削除、ドメイン・許可元・CloudFront の変更が出たら適用を中止します。
4. 本番変更が必要な場合だけ `terraform apply` を実行し、確認画面で再度差分を確認します。差分がなければ適用は不要です。
5. 更新後は `terraform plan` で差分が残っていないことを確認します。Function URL が変わった場合はサイト側の送信先も更新します。

### バックアップと復旧

- 作業前に `terraform.tfstate` と `terraform.tfvars` を同じ環境の組として暗号化された保管先へ退避し、適用後の最新版も保管します。
- state、変数ファイル、保存した plan は機密情報を含み得ます。Git や作業ログに載せないでください。生成された ZIP や `.terraform/` も Git 管理対象外です。
- PC 移行時は対応するコードとロックファイルを取得し、最新の state と変数ファイルを復元してから `terraform init` と `terraform plan` で照合します。
- 正しい state が復元できない場合は適用を止め、実在するリソースと Terraform の対応を調べてからインポートを検討します。古い state を戻しても AWS の変更は元に戻りません。

## メールが届かないとき

1. ブラウザの開発者ツールで送信先と HTTP ステータスを確認します。送信先は `terraform output -raw lambda_function_url` と照合します。入力内容を含む画面やログの共有は避けます。
2. 以下の表で障害箇所を絞り込みます。

   | 症状 | 確認すること |
   |---|---|
   | POST がない・CORS エラー | フォームの入力チェック、送信先、`allowed_origins` とサイトのオリジンの一致 |
   | 400 / 405 | JSON の形式、項目の型、必須項目、文字数、POST の使用 |
   | 413 / 415 | リクエスト全体のバイト数、Content-Type、Base64 になっていないか |
   | 429 / 5xx | Lambda の同時実行数、Function URL の `Url5xxCount`、CloudWatch Logs の `contact_form_send_failed` |
   | 200 でも届かない | `_gotcha` に値があると送信を省略。通常の受付後は SES の配信状況と迷惑メールフォルダを確認 |

3. 東京リージョンの SES でドメイン認証、DKIM、送信の有効状態、送信枠、Sandbox の状態を確認します。
   Sandbox では宛先にも検証が必要です。送信枠の数値だけで本番アクセスの有無は判断できません。
4. 急激な送信増加があれば、Function URL の `UrlRequestCount` と SES の送信実績を照合します。
   ロググループは `/aws/lambda/<project_name>-handler`、既定の保存期間は 14 日です。アラームはこの構成に含まれていません。

## 初回構築

1. ドメインを用意し、既存 DNS レコードを確認します。[権限付与手順](権限付与手順.md)に従い、構築用の権限を用意します。通常運用用の権限例だけでは作成できません。
2. [設定例](terraform.tfvars.example)を `terraform.tfvars` にコピーし、次の値を設定します。既存の設定ファイルは上書きしないでください。

   | 変数 | 設定方法 |
   |---|---|
   | `domain_name` | ドメイン名のみ。例は `example.com` |
   | `allowed_origins` | HTTPS のオリジンのリスト。パスや末尾のスラッシュは含めない |
   | `ses_from_email`、`contact_to_email` | 認証するドメインの送信元と管理者の受信先 |
   | `create_cloudfront_alias_records` | 設定例では有効。既存配信の DNS を管理しない場合は `false` |
   | `cloudfront_domain_name`、`create_www_alias_record` | 有効時は配信ホスト名のみを指定。必要な場合のみ www も作成 |
   | `lambda_reserved_concurrency` | 既定は未設定。アカウントの同時実行枠に余裕がある場合のみ指定 |

3. ローカルテスト後に `terraform init`、`terraform plan` の順に実行し、作成対象を確認してから `terraform apply` を実行します。
   `AccessDenied` の場合は実行権限を確認します。同時実行枠が不足すると `PutFunctionConcurrency` が失敗する場合があります。
4. **NS 委任前に**、既存サイトやメールに必要なレコードが新しいホストゾーンに揃っていることを確認します。
   `terraform output route53_name_servers` で取得したネームサーバーをレジストラに登録します。
5. DNS の反映後に SES のドメイン認証、DKIM、Sandbox の状態を確認してから送信を試します。Terraform は認証完了を待ちません。

必要に応じて `terraform output -raw route53_zone_id` と `terraform output -raw ses_domain_identity_arn` で管理対象を確認できます。
