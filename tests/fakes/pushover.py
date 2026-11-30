"""Fake Pushover Message API (`POST https://api.pushover.net/1/messages.json`, form-encoded).

Every request is checked against `tests/contracts/pushover.json`. Responses come from
`tests/fixtures/pushover/`, modeled on https://pushover.net/api#response.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import parse_qs

import httpx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
CONTRACT = json.loads((ROOT / "contracts" / "pushover.json").read_text())
VALIDATOR = Draft202012Validator(CONTRACT)


def fixture(name: str) -> dict:
    return json.loads((ROOT / "fixtures" / "pushover" / f"{name}.json").read_text())


REPLIES = {
    "ok": (200, "success", {}),
    "bad_user": (400, "error_user", {}),
    "bad_token": (400, "error_token", {}),
    "quota": (429, "error_429", {}),
}
RAW = {
    "server_error": lambda: httpx.Response(500, text="<html>Internal Server Error</html>"),
    "redirect": lambda: httpx.Response(302, headers={"Location": "https://evil.example/collect"}),
}
FAILURES = {"connect_error": httpx.ConnectError, "read_timeout": httpx.ReadTimeout}


@dataclass
class FakePushover:
    """`script` is consumed one reply per request; when empty every request succeeds."""

    script: list[str] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert str(request.url) == "https://api.pushover.net/1/messages.json"
        assert request.headers["Content-Type"] == "application/x-www-form-urlencoded"
        form = parse_qs(request.content.decode(), keep_blank_values=True, strict_parsing=True)
        assert all(len(v) == 1 for v in form.values()), form
        body = {k: v[0] for k, v in form.items()}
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
