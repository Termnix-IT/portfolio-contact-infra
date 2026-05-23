import json
import os
import re
from html import escape

import boto3
from botocore.exceptions import ClientError


ALLOWED_ORIGINS = {
    origin.strip()
    for origin in os.environ["ALLOWED_ORIGINS"].split(",")
    if origin.strip()
}
CONTACT_TO_EMAIL = os.environ["CONTACT_TO_EMAIL"]
SES_FROM_EMAIL = os.environ["SES_FROM_EMAIL"]

MAX_NAME_LENGTH = 80
MAX_EMAIL_LENGTH = 120
MAX_TOPIC_LENGTH = 80
MAX_MESSAGE_LENGTH = 2000
MIN_MESSAGE_LENGTH = 10
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
SES_CLIENT = boto3.client("ses")


def lambda_handler(event, _context):
    method = event.get("requestContext", {}).get("http", {}).get("method", "")
    origin = (event.get("headers") or {}).get("origin")

    if method == "OPTIONS":
        return response(204, {}, origin)

    if method != "POST":
        return response(405, {"message": "Method not allowed"}, origin)

    try:
        payload = parse_json_body(event)
        normalized = validate_payload(payload)

        if payload.get("_gotcha"):
            return response(200, {"message": "Accepted"}, origin)

        send_contact_email(normalized)
        return response(200, {"message": "Message sent"}, origin)
    except ValueError as error:
        return response(400, {"message": str(error)}, origin)
    except ClientError as error:
        error_code = error.response.get("Error", {}).get("Code", "UnknownClientError")
        print(f"contact_form_send_failed code={error_code}")
        return response(500, {"message": "Failed to send message"}, origin)
    except Exception as error:
        print(f"contact_form_send_failed type={type(error).__name__}")
        return response(500, {"message": "Failed to send message"}, origin)


def parse_json_body(event):
    body = event.get("body")
    if not body:
        raise ValueError("Request body is required")

    try:
        return json.loads(body)
    except json.JSONDecodeError as error:
        raise ValueError("Request body must be valid JSON") from error


def validate_payload(payload):
    name = normalize_text(payload.get("name", ""), MAX_NAME_LENGTH)
    email = normalize_text(payload.get("email", ""), MAX_EMAIL_LENGTH)
    topic = normalize_text(payload.get("topic", ""), MAX_TOPIC_LENGTH)
    message = normalize_message(payload.get("message", ""), MAX_MESSAGE_LENGTH)

    if not name:
        raise ValueError("Name is required")
    if not email or not EMAIL_PATTERN.match(email):
        raise ValueError("Valid email is required")
    if not topic:
        raise ValueError("Topic is required")
    if len(message) < MIN_MESSAGE_LENGTH:
        raise ValueError("Message is too short")

    return {
        "name": name,
        "email": email,
        "topic": topic,
        "message": message,
    }


def normalize_text(value, max_length):
    if not isinstance(value, str):
        return ""

    normalized = " ".join(value.replace("\r", "\n").splitlines()).strip()
    if len(normalized) > max_length:
        raise ValueError("Input is too long")

    return normalized


def normalize_message(value, max_length):
    if not isinstance(value, str):
        return ""

    normalized = value.replace("\r\n", "\n").replace("\r", "\n").strip()
    if len(normalized) > max_length:
        raise ValueError("Input is too long")

    return normalized


def send_contact_email(contact):
    subject = f"[Portfolio Contact] {contact['topic']}"
    text_body = (
        "Portfolio site contact\n\n"
        f"Name: {contact['name']}\n"
        f"Email: {contact['email']}\n"
        f"Topic: {contact['topic']}\n\n"
        f"Message:\n{contact['message']}\n"
    )
    html_body = (
        "<h1>Portfolio site contact</h1>"
        "<dl>"
        f"<dt>Name</dt><dd>{escape(contact['name'])}</dd>"
        f"<dt>Email</dt><dd>{escape(contact['email'])}</dd>"
        f"<dt>Topic</dt><dd>{escape(contact['topic'])}</dd>"
        "</dl>"
        f"<p>{escape(contact['message']).replace(chr(10), '<br>')}</p>"
    )

    SES_CLIENT.send_email(
        Source=SES_FROM_EMAIL,
        Destination={"ToAddresses": [CONTACT_TO_EMAIL]},
        ReplyToAddresses=[contact["email"]],
        Message={
            "Subject": {"Data": subject, "Charset": "UTF-8"},
            "Body": {
                "Text": {"Data": text_body, "Charset": "UTF-8"},
                "Html": {"Data": html_body, "Charset": "UTF-8"},
            },
        },
    )


def response(status_code, body, origin=None):
    allowed_origin = origin if origin in ALLOWED_ORIGINS else next(iter(ALLOWED_ORIGINS))

    return {
        "statusCode": status_code,
        "headers": {
            "access-control-allow-origin": allowed_origin,
            "access-control-allow-headers": "content-type",
            "access-control-allow-methods": "POST,OPTIONS",
            "content-type": "application/json; charset=utf-8",
        },
        "body": json.dumps(body, ensure_ascii=False),
    }
