"""AWS に接続せず、Function URL から SES 呼び出しまでの処理を確認する。"""

import io
import json
import os
import re
import runpy
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]
ENV = {
    "CONTACT_TO_EMAIL": "inbox@example.com",
    "SES_FROM_EMAIL": "sender@example.com",
}
CONTACT = {
    "name": "Example",
    "email": "visitor@example.com",
    "topic": "other",
    "message": "問い合わせのテストです。",
}


class ClientError(Exception):
    response = {"Error": {"Code": "MessageRejected"}}


class ContactHandlerTest(unittest.TestCase):
    def setUp(self):
        # ハンドラーは読み込み時に SES クライアントを作るため、先に SDK を差し替える。
        self.ses = Mock(spec=["send_email"])
        sdk = {
            "boto3": SimpleNamespace(client=Mock(return_value=self.ses)),
            "botocore.exceptions": SimpleNamespace(ClientError=ClientError),
        }
        with patch.dict(os.environ, ENV, clear=True), patch.dict(sys.modules, sdk):
            module = runpy.run_path(str(ROOT / "lambda" / "contact_handler.py"))
        self.handler = module["lambda_handler"]

    def invoke(self, payload, method="POST", content_type="application/json", encoded=False):
        event = {
            "requestContext": {"http": {"method": method}},
            "headers": {"origin": "https://example.com", "content-type": content_type},
            "isBase64Encoded": encoded,
            "body": payload if isinstance(payload, str) else json.dumps(payload),
        }
        return self.handler(event, None)

    def test_fixed_sender_and_recipient_with_visitor_reply_to(self):
        result = self.invoke(CONTACT)
        self.assertEqual(result["statusCode"], 200)
        self.ses.send_email.assert_called_once()
        request = self.ses.send_email.call_args.kwargs
        self.assertEqual(request["Source"], ENV["SES_FROM_EMAIL"])
        self.assertEqual(request["Destination"], {"ToAddresses": [ENV["CONTACT_TO_EMAIL"]]})
        self.assertEqual(request["ReplyToAddresses"], [CONTACT["email"]])

    def test_reply_address_is_optional(self):
        no_email = CONTACT.copy()
        del no_email["email"]
        for payload in (no_email, dict(CONTACT, email=""), dict(CONTACT, email="  ")):
            with self.subTest(payload=payload):
                self.ses.reset_mock()
                self.assertEqual(self.invoke(payload)["statusCode"], 200)
                self.ses.send_email.assert_called_once()
                self.assertNotIn("ReplyToAddresses", self.ses.send_email.call_args.kwargs)

    def test_only_function_url_adds_cors_headers(self):
        for method in ("POST", "OPTIONS"):
            with self.subTest(method=method):
                headers = self.invoke(CONTACT, method)["headers"]
                self.assertFalse(any(k.lower().startswith("access-control-") for k in headers))

    def test_readme_payload_is_accepted(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        example = re.search(r"```json\n(.*?)\n```", readme, re.DOTALL)
        self.assertIsNotNone(example, "Missing JSON request example")
        self.assertEqual(self.invoke(example[1])["statusCode"], 200)
        self.ses.send_email.assert_called_once()

    def test_non_post_methods_do_not_send(self):
        for method, status in [("OPTIONS", 204), ("GET", 405), ("PUT", 405)]:
            with self.subTest(method=method):
                self.assertEqual(self.invoke(CONTACT, method)["statusCode"], status)
        self.ses.send_email.assert_not_called()

    def test_honeypot_returns_success_without_sending(self):
        result = self.invoke(dict(CONTACT, _gotcha="filled"))
        self.assertEqual(result["statusCode"], 200)
        self.ses.send_email.assert_not_called()

    def test_invalid_input_does_not_send(self):
        for payload in (
            "",
            "{",
            {},
            dict(CONTACT, name=" "),
            dict(CONTACT, topic=""),
            dict(CONTACT, email="invalid"),
            dict(CONTACT, message="短" * 9),
            dict(CONTACT, message="長" * 2001),
            dict(CONTACT, name="n" * 81),
            dict(CONTACT, topic="t" * 81),
            dict(CONTACT, email="a" * 64 + "@" + "b" * 52 + ".com"),
        ):
            with self.subTest(payload=payload):
                self.assertEqual(self.invoke(payload)["statusCode"], 400)
        self.ses.send_email.assert_not_called()

    def test_length_limits_are_inclusive(self):
        for length in (10, 2000):
            with self.subTest(length=length):
                payload = dict(
                    CONTACT,
                    name="n" * 80,
                    topic="t" * 80,
                    email="a" * 64 + "@" + "b" * 51 + ".com",
                    message="文" * length,
                )
                self.assertEqual(self.invoke(payload)["statusCode"], 200)
        self.assertEqual(self.ses.send_email.call_count, 2)

    def test_wrong_json_types_are_bad_requests(self):
        for payload in ([], None, 42, True, '"text"', "[" * 1500 + "]" * 1500):
            with self.subTest(kind=type(payload)):
                self.assertEqual(self.invoke(payload)["statusCode"], 400)
        for key in (*CONTACT, "_gotcha"):
            for value in (None, [], {}, 123, False):
                with self.subTest(key=key, value=value):
                    self.assertEqual(self.invoke({**CONTACT, key: value})["statusCode"], 400)
        self.ses.send_email.assert_not_called()

    def test_only_json_text_within_byte_limit_is_parsed(self):
        for content_type in ("text/plain", "application/jsonp", ""):
            self.assertEqual(self.invoke(CONTACT, content_type=content_type)["statusCode"], 415)
        self.assertEqual(self.invoke(CONTACT, encoded=True)["statusCode"], 415)
        for body in ("x" * 32769, "字" * 11000):
            self.assertEqual(self.invoke(body)["statusCode"], 413)
        self.ses.send_email.assert_not_called()

    def test_rejects_invalid_reply_addresses(self):
        for email in (
            "user@example.com\r\n", "one@example.com,two@example.com",
            "Name <user@example.com>", "user@-example.com", "user@a..com",
            "a..b@example.com", "a" * 65 + "@example.com", "例@example.com",
        ):
            with self.subTest(email=email):
                self.assertEqual(self.invoke(dict(CONTACT, email=email))["statusCode"], 400)
        self.ses.send_email.assert_not_called()

    def test_unicode_and_tagged_address_are_supported(self):
        payload = dict(CONTACT, name="テスト", message="📨" * 2000, email="a.b+tag@example.com")
        result = self.invoke(payload, content_type="application/json; charset=UTF-8")
        self.assertEqual(result["statusCode"], 200)
        self.assertEqual(result["headers"]["cache-control"], "no-store")
        self.assertEqual(self.ses.send_email.call_args.kwargs["ReplyToAddresses"], [payload["email"]])

    def test_validation_does_not_echo_input(self):
        for char in ("\x00", "\x1b", "\ud800"):
            with redirect_stdout(io.StringIO()) as log:
                result = self.invoke(dict(CONTACT, message=CONTACT["message"] + char))
            self.assertEqual(result["statusCode"], 400)
            self.assertNotIn(CONTACT["message"], log.getvalue() + result["body"])
        self.ses.send_email.assert_not_called()

    def test_mail_content_is_escaped_and_normalized(self):
        payload = dict(CONTACT, name="<name>", topic="one\ntwo", message="<b>hello</b>\r\n&")
        self.assertEqual(self.invoke(payload)["statusCode"], 200)
        mail = self.ses.send_email.call_args.kwargs["Message"]
        self.assertEqual(mail["Subject"]["Data"], "[Portfolio Contact] one two")
        html = mail["Body"]["Html"]["Data"]
        self.assertIn("&lt;name&gt;", html)
        self.assertIn("&lt;b&gt;hello&lt;/b&gt;<br>&amp;", html)
        self.assertIn("<b>hello</b>\n&", mail["Body"]["Text"]["Data"])

    def test_send_failures_do_not_disclose_contact_data(self):
        for failure in (ClientError, RuntimeError, ValueError):
            with self.subTest(failure=failure):
                self.ses.send_email.side_effect = failure(json.dumps(CONTACT, ensure_ascii=False))
                with redirect_stdout(io.StringIO()) as log:
                    result = self.invoke(CONTACT)
                self.assertEqual(result["statusCode"], 500)
                self.assertIn("contact_form_send_failed", log.getvalue())
                for value in [CONTACT["message"], CONTACT["email"], ENV["CONTACT_TO_EMAIL"]]:
                    self.assertNotIn(value, log.getvalue() + result["body"])

    def test_unexpected_ses_code_is_redacted(self):
        failure = ClientError()
        failure.response = {"Error": {"Code": CONTACT["email"]}}
        self.ses.send_email.side_effect = failure
        with redirect_stdout(io.StringIO()) as log:
            result = self.invoke(CONTACT)
        self.assertEqual(result["statusCode"], 500)
        self.assertNotIn(CONTACT["email"], log.getvalue() + result["body"])
