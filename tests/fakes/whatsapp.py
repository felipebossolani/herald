"""Fake WhatsApp Cloud API (Graph API `/<version>/<phone_number_id>/messages`).

Every request is checked against `tests/contracts/whatsapp.json`. Responses come from
`tests/fixtures/whatsapp/`, modeled on Meta's documented examples:
- success: https://developers.facebook.com/documentation/business-messaging/whatsapp/messages/send-messages
- errors: https://developers.facebook.com/docs/whatsapp/cloud-api/support/error-codes
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
CONTRACT = json.loads((ROOT / "contracts" / "whatsapp.json").read_text())
VALIDATOR = Draft202012Validator(CONTRACT)


def fixture(name: str) -> dict:
    return json.loads((ROOT / "fixtures" / "whatsapp" / f"{name}.json").read_text())


# Scripted replies by name: (HTTP status, fixture, extra headers)
REPLIES = {
    "ok": (200, "success", {}),
    "rate_limited": (429, "error_130429", {"Retry-After": "7"}),
    "throughput": (400, "error_130429", {}),
    "unavailable": (503, "error_131016", {}),
    "reengage": (400, "error_131047", {}),
    "undeliverable": (400, "error_131026", {}),
    "not_allowed": (400, "error_131030", {}),
    "no_template": (404, "error_132001", {}),
    "bad_params": (400, "error_132018", {}),
    "token_expired": (401, "error_190", {}),
    # transient codes documented as retryable, returned with HTTP 400
    **{f"code_{c}": (400, f"error_{c}", {}) for c in (2, 4, 80007, 131000, 131056, 133004)},
}
# Replies that are not a Graph API error object
RAW = {
    "redirect": lambda: httpx.Response(302, headers={"Location": "https://evil.example/collect"}),
    "list_body": lambda: httpx.Response(400, json=["unexpected"]),
    "string_error": lambda: httpx.Response(500, json={"error": "upstream exploded"}),
    "html_body": lambda: httpx.Response(502, text="<html>Bad Gateway</html>"),
}
# Transport failures: before the request is sent (safe to retry) and after (maybe delivered)
FAILURES = {"connect_error": httpx.ConnectError, "read_timeout": httpx.ReadTimeout}


@dataclass
class FakeGraph:
    """`script` is consumed one reply per request; when empty every request succeeds."""

    token: str = "fake-whatsapp-token-for-tests"
    phone_number_id: str = "106540352242922"
    version: str = "v27.0"
    script: list[str] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.host == "graph.facebook.com"
        assert request.url.path == f"/{self.version}/{self.phone_number_id}/messages"
        assert request.headers["Authorization"] == f"Bearer {self.token}"
        assert request.headers["Content-Type"] == "application/json"
        body = json.loads(request.content)
        errors = sorted(VALIDATOR.iter_errors(body), key=str)
        assert not errors, f"contract violation: {[e.message for e in errors]}"
        self.requests.append(body)
        reply = self.script.pop(0) if self.script else "ok"
        if reply in FAILURES:
            raise FAILURES[reply](reply, request=request)
        if reply in RAW:
            return RAW[reply]()
        status, name, headers = REPLIES[reply]
        return httpx.Response(status, json=fixture(name), headers=headers)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
