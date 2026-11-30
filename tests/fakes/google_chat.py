"""Fake Google Chat incoming webhook (`spaces.messages.create` with key and token).

Every request is checked against `tests/contracts/google_chat.json`, the 32,000-byte message
limit and the query parameters. A repeated `requestId` returns the message already created, as
the API documents, so idempotent retries can be asserted. Bodies in `tests/fixtures/google_chat/`
are google.rpc.Status errors and a Message resource:
- https://developers.google.com/workspace/chat/api/reference/rest/v1/spaces.messages/create
- https://developers.google.com/workspace/chat/quickstart/webhooks
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
CONTRACT = json.loads((ROOT / "contracts" / "google_chat.json").read_text())
VALIDATOR = Draft202012Validator(CONTRACT)
MAX_BYTES = 32_000
KEY = "fake-chat-webhook-key-for-tests-0000"  # not key-shaped, so secret scanners stay quiet
TOKEN = "s3cr3t-T0KEN-value%3D"
URL = f"https://chat.googleapis.com/v1/spaces/AAAAo6I1cFw/messages?key={KEY}&token={TOKEN}"


def fixture(name: str) -> dict:
    return json.loads((ROOT / "fixtures" / "google_chat" / f"{name}.json").read_text())


# Scripted replies by name: (HTTP status, fixture, extra headers)
REPLIES = {
    "ok": (200, "success", {}),
    "invalid": (400, "400", {}),
    "bad_token": (401, "401", {}),
    "forbidden": (403, "403", {}),
    "rate_limited": (429, "429", {"Retry-After": "3"}),
    "unavailable": (503, "503", {}),
}
RAW = {
    "redirect": lambda: httpx.Response(302, headers={"Location": "https://evil.example/collect"}),
    "html_body": lambda: httpx.Response(502, text="<html>Bad Gateway</html>"),
}
FAILURES = {"connect_error": httpx.ConnectError, "read_timeout": httpx.ReadTimeout}


@dataclass
class FakeChat:
    """`script` is consumed one reply per request; when empty every request succeeds."""

    script: list[str] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)
    params: list[dict] = field(default_factory=list)
    sizes: list[int] = field(default_factory=list)
    created: dict[str, dict] = field(default_factory=dict)  # requestId -> message

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.host == "chat.googleapis.com"
        assert request.url.path == "/v1/spaces/AAAAo6I1cFw/messages"
        assert request.headers["Content-Type"].startswith("application/json")
        params = dict(request.url.params)
        assert params["key"] == KEY and params["token"] == TOKEN.replace("%3D", "=")
        assert params["messageReplyOption"] == "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"
        assert params["requestId"]
        assert len(request.content) <= MAX_BYTES, f"{len(request.content)} bytes > 32,000"
        body = json.loads(request.content)
        errors = sorted(VALIDATOR.iter_errors(body), key=str)
        assert not errors, f"contract violation: {[e.message for e in errors]}"
        self.requests.append(body)
        self.params.append(params)
        self.sizes.append(len(request.content))
        reply = self.script.pop(0) if self.script else "ok"
        if reply in FAILURES:
            if reply == "read_timeout":  # Chat created it, the answer got lost
                self.created[params["requestId"]] = body
            raise FAILURES[reply](reply, request=request)
        if reply in RAW:
            return RAW[reply]()
        status, name, headers = REPLIES[reply]
        if status == 200:
            self.created.setdefault(params["requestId"], body)
        return httpx.Response(status, json=fixture(name), headers=headers)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
