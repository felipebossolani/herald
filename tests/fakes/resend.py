"""Fake Resend API (`POST https://api.resend.com/emails`).

Every request body is checked against `tests/contracts/resend.json` and its HTTP headers against
the contract's `request_headers`. Responses come from `tests/fixtures/resend/`, modeled on the
documented success body and error codes:
- https://resend.com/docs/api-reference/emails/send-email
- https://resend.com/docs/api-reference/errors
- https://resend.com/docs/api-reference/rate-limit (429 with `retry-after`)
Error bodies use the API's `{statusCode, name, message}` shape.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
CONTRACT = json.loads((ROOT / "contracts" / "resend.json").read_text())
VALIDATOR = Draft202012Validator(CONTRACT)
HEADERS_VALIDATOR = Draft202012Validator(CONTRACT["$defs"]["request_headers"])


def fixture(name: str) -> dict:
    return json.loads((ROOT / "fixtures" / "resend" / f"{name}.json").read_text())


# Scripted replies by name: (HTTP status, fixture, extra headers)
REPLIES = {
    "ok": (200, "success", {}),
    "invalid_to": (422, "invalid_to", {}),
    "rate_limited": (429, "rate_limit_exceeded", {"retry-after": "2", "ratelimit-limit": "10"}),
    "daily_quota": (429, "daily_quota_exceeded", {}),
    "server_error": (500, "application_error", {}),
    "unavailable": (503, "service_unavailable", {}),
    "concurrent": (409, "concurrent_idempotent_requests", {}),
    "domain_not_verified": (403, "domain_not_verified", {}),
    "bad_key": (401, "invalid_api_key", {}),
    "missing_field": (422, "missing_required_field", {}),
}
RAW = {
    "redirect": lambda: httpx.Response(302, headers={"Location": "https://evil.example/collect"}),
    "html_body": lambda: httpx.Response(502, text="<html>Bad Gateway</html>"),
}
FAILURES = {"connect_error": httpx.ConnectError, "read_timeout": httpx.ReadTimeout}


@dataclass
class FakeResend:
    """`script` is consumed one reply per request; when empty every request succeeds."""

    api_key: str = "fake-resend-api-key-for-tests"
    script: list[str] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)
    headers: list[dict] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://api.resend.com/emails"
        headers = {k.lower(): v for k, v in request.headers.items()}
        errors = sorted(HEADERS_VALIDATOR.iter_errors(headers), key=str)
        assert not errors, f"header contract violation: {[e.message for e in errors]}"
        assert headers["authorization"] == f"Bearer {self.api_key}"
        body = json.loads(request.content)
        errors = sorted(VALIDATOR.iter_errors(body), key=str)
        assert not errors, f"contract violation: {[e.message for e in errors]}"
        self.requests.append(body)
        self.headers.append(headers)
        reply = self.script.pop(0) if self.script else "ok"
        if reply in FAILURES:
            raise FAILURES[reply](reply, request=request)
        if reply in RAW:
            return RAW[reply]()
        status, name, extra = REPLIES[reply]
        return httpx.Response(status, json=fixture(name), headers=extra)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
