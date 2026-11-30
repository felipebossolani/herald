"""Fake ntfy server (publish as JSON: `POST <server>/`).

Every request is checked against `tests/contracts/ntfy.json` plus the byte limits. Responses come
from `tests/fixtures/ntfy/`, modeled on https://docs.ntfy.sh/publish/ and ntfy's JSON error
format (`{code, http, error, link}`).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
CONTRACT = json.loads((ROOT / "contracts" / "ntfy.json").read_text())
VALIDATOR = Draft202012Validator(CONTRACT)


def fixture(name: str) -> dict:
    return json.loads((ROOT / "fixtures" / "ntfy" / f"{name}.json").read_text())


REPLIES = {
    "ok": (200, "success", {}),
    "unauthorized": (401, "error_401", {}),
    "forbidden": (403, "error_403", {}),
    "rate_limited": (429, "error_429", {"Retry-After": "7"}),
    "server_error": (500, "error_500", {}),
    "unavailable": (503, "error_503", {}),
}
RAW = {
    "redirect": lambda: httpx.Response(302, headers={"Location": "https://evil.example/collect"}),
    "html_body": lambda: httpx.Response(502, text="<html>Bad Gateway</html>"),
}
FAILURES = {"connect_error": httpx.ConnectError, "read_timeout": httpx.ReadTimeout}


@dataclass
class FakeNtfy:
    """`script` is consumed one reply per request; when empty every request succeeds."""

    host: str = "ntfy.sh"
    token: str | None = None
    script: list[str] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url.host == self.host and request.url.path == "/"  # the server root
        assert request.headers["Content-Type"] == "application/json"
        if self.token is None:
            assert "Authorization" not in request.headers
        else:
            assert request.headers["Authorization"] == f"Bearer {self.token}"
        body = json.loads(request.content)
        errors = sorted(VALIDATOR.iter_errors(body), key=str)
        assert not errors, f"contract violation: {[e.message for e in errors]}"
        assert len(body["message"].encode()) <= 4096 and len(body["title"].encode()) <= 1024
        assert len("".join(body.get("tags", [])).encode()) <= 512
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
