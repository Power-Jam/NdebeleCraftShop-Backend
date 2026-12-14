import json
from base64 import b64encode
from typing import cast
from urllib.parse import urlsplit
from unittest.mock import patch

from starlette.types import Message, Scope

from app.main import app


def basic_authorization(email: str, password: str) -> str:
    encoded = b64encode(f"{email}:{password}".encode("ascii")).decode("ascii")
    return "Basic " + encoded


async def request(
    method: str,
    url: str,
    body: dict[str, object] | None = None,
    authorization: str | None = None,
    *,
    raw_body: bytes | None = None,
    content_type: str | None = None,
    extra_headers: dict[str, str] | None = None,
) -> tuple[int, bytes, dict[str, str]]:
    parts = urlsplit(url)
    messages: list[Message] = []
    payload = raw_body if raw_body is not None else (
        b"" if body is None else json.dumps(body).encode()
    )
    received = False

    async def receive() -> Message:
        nonlocal received
        if received:
            return {"type": "http.disconnect"}
        received = True
        return {"type": "http.request", "body": payload, "more_body": False}

    async def send(message: Message) -> None:
        messages.append(message)

    headers = [(b"accept", b"application/json")]
    if extra_headers is not None:
        headers.extend(
            (name.lower().encode("ascii"), value.encode("ascii"))
            for name, value in extra_headers.items()
        )
    if content_type is not None:
        headers.append((b"content-type", content_type.encode("ascii")))
    elif body is not None:
        headers.append((b"content-type", b"application/json"))
    if authorization is not None:
        headers.append((b"authorization", authorization.encode("ascii")))
    scope: Scope = {
        "type": "http", "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1", "method": method, "scheme": "http",
        "path": parts.path, "raw_path": parts.path.encode(), "root_path": "",
        "query_string": parts.query.encode(), "headers": headers,
        "client": ("127.0.0.1", 12345), "server": ("testserver", 80),
    }
    # API tests must never use real SMTP credentials from a developer's .env.
    with patch("app.mail.MailService.get_mail_service"):
        await app(scope, receive, send)
    start = next(message for message in messages if message["type"] == "http.response.start")
    status = cast(int, start["status"])
    header_items = cast(list[tuple[bytes, bytes]], start.get("headers", []))
    response_headers = {
        key.decode("latin-1").lower(): value.decode("latin-1")
        for key, value in header_items
    }
    response_body = b"".join(
        cast(bytes, message.get("body", b""))
        for message in messages if message["type"] == "http.response.body"
    )
    return status, response_body, response_headers
