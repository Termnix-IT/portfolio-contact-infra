import json
import os
import re
from html import escape

import boto3
from botocore.exceptions import ClientError


CONTACT_TO_EMAIL = os.environ["CONTACT_TO_EMAIL"]
SES_FROM_EMAIL = os.environ["SES_FROM_EMAIL"]

MAX_BODY_BYTES = 32 * 1024
MAX_NAME_LENGTH = 80
MAX_EMAIL_LENGTH = 120
MAX_TOPIC_LENGTH = 80
MAX_MESSAGE_LENGTH = 2000
MIN_MESSAGE_LENGTH = 10
EMAIL_LOCAL = re.compile(r"[a-zA-Z0-9.!#$%&'*+/=?^_`{|}~-]{1,64}")
DOMAIN_LABEL = re.compile(r"[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?")
INVALID_TEXT = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]")
SES_CLIENT = boto3.client("ses")


class InvalidPayload(ValueError):
    """Only fixed, public validation messages may reach the caller."""


def lambda_handler(event, _context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "")

    if method == "OPTIONS":
        return response(204, {})

    if method != "POST":
        return response(405, {"message": "Method not allowed"})

    headers = event.get("headers") or {}
    content_type = headers.get("content-type", headers.get("Content-Type", ""))
    if content_type.partition(";")[0].strip().lower() != "application/json" or event.get("isBase64Encoded"):
        return response(415, {"message": "Expected application/json"})

    try:
        body = event.get("body")
        if not isinstance(body, str) or not body:
            raise InvalidPayload("Request body is required")
        if len(body) > MAX_BODY_BYTES or len(body.encode("utf-8")) > MAX_BODY_BYTES:
            return response(413, {"message": "Request body is too large"})
        payload = json.loads(body)
        if not isinstance(payload, dict):
            raise InvalidPayload("Expected a JSON object")
        normalized = validate_payload(payload)
    except InvalidPayload as error:
        return response(400, {"message": str(error)})
    except (ValueError, RecursionError):
        return response(400, {"message": "Request body must be valid JSON"})

    if payload.get("_gotcha"):
        return response(200, {"message": "Accepted"})

    try:
        send_contact_email(normalized)
        return response(200, {"message": "Message sent"})
    except ClientError as error:
        error_code = error.response.get("Error", {}).get("Code")
        if error_code not in ("AccessDenied", "MessageRejected", "Throttling", "MailFromDomainNotVerifiedException"):
            error_code = "OtherClientError"
        print(f"contact_form_send_failed code={error_code}")
    except Exception:
        print("contact_form_send_failed code=UnexpectedError")
    return response(500, {"message": "Failed to send message"})


def valid_reply_address(email):
    local, _, domain = email.partition("@")
    labels = domain.split(".")
    return (
        EMAIL_LOCAL.fullmatch(local)
        and not local.startswith(".")
        and not local.endswith(".")
        and ".." not in local
        and len(labels) >= 2
        and all(DOMAIN_LABEL.fullmatch(label) for label in labels)
    )


def validate_payload(payload):
    for key in ("name", "email", "topic", "message", "_gotcha"):
        value = payload.get(key, "")
        if not isinstance(value, str) or INVALID_TEXT.search(value):
            raise InvalidPayload("Invalid field value")

    name = normalize_text(payload.get("name", ""), MAX_NAME_LENGTH)
    email = payload.get("email", "").strip(" ")
    topic = normalize_text(payload.get("topic", ""), MAX_TOPIC_LENGTH)
    message = normalize_message(payload.get("message", ""), MAX_MESSAGE_LENGTH)

    if not name:
        raise InvalidPayload("Name is required")
    if email and (len(email) > MAX_EMAIL_LENGTH or not valid_reply_address(email)):
        raise InvalidPayload("Valid email is required")
    if not topic:
        raise InvalidPayload("Topic is required")
    if len(message) < MIN_MESSAGE_LENGTH:
        raise InvalidPayload("Message is too short")

    return {
        "name": name,
        "email": email,
        "topic": topic,
        "message": message,
    }


def normalize_text(value, max_length):
    normalized = " ".join(value.replace("\r", "\n").splitlines()).strip()
    if len(normalized) > max_length:
        raise InvalidPayload("Input is too long")

    return normalized


def normalize_message(value, max_length):
    normalized = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(normalized) > max_length:
        raise InvalidPayload("Input is too long")

    return normalized


def send_contact_email(contact):
    subject = f"[Portfolio Contact] {contact['topic']}"
    reply_to_email = contact["email"]
    email_display = reply_to_email or "Not provided"
    text_body = (
        "Portfolio site contact\n\n"
        f"Name: {contact['name']}\n"
        f"Email: {email_display}\n"
        f"Topic: {contact['topic']}\n\n"
        f"Message:\n{contact['message']}\n"
    )
    html_body = (
        "<h1>Portfolio site contact</h1>"
        "<dl>"
        f"<dt>Name</dt><dd>{escape(contact['name'])}</dd>"
        f"<dt>Email</dt><dd>{escape(email_display)}</dd>"
        f"<dt>Topic</dt><dd>{escape(contact['topic'])}</dd>"
        "</dl>"
        f"<p>{escape(contact['message']).replace(chr(10), '<br>')}</p>"
    )

    email_request = {
        "Source": SES_FROM_EMAIL,
        "Destination": {"ToAddresses": [CONTACT_TO_EMAIL]},
        "Message": {
            "Subject": {"Data": subject, "Charset": "UTF-8"},
            "Body": {
                "Text": {"Data": text_body, "Charset": "UTF-8"},
                "Html": {"Data": html_body, "Charset": "UTF-8"},
            },
        },
    }
    if reply_to_email:
        email_request["ReplyToAddresses"] = [reply_to_email]

    SES_CLIENT.send_email(**email_request)


def response(status_code, body):
    return {
        "statusCode": status_code,
        "headers": {
            "content-type": "application/json; charset=utf-8",
            "cache-control": "no-store",
        },
        "body": json.dumps(body, ensure_ascii=False),
    }
