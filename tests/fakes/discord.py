"""Fake Discord webhook (`POST https://discord.com/api/webhooks/{id}/{token}`).

Every request is checked against `tests/contracts/discord.json`. Success is 204 No Content (no
`?wait=true`); error bodies come from `tests/fixtures/discord/`, modeled on Discord's JSON error
format and its 429 answer (`Retry-After` header, `retry_after` float in the body).
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
VALIDATOR = Draft202012Validator(json.loads((ROOT / "contracts" / "discord.json").read_text()))
URL = "https://discord.com/api/webhooks/123456789012345678/fake-discord-token-for-tests"
HEADERS = {429: {"Retry-After": "1.5", "X-RateLimit-Scope": "user"}}


def fixture(status: int) -> dict:
    return json.loads((ROOT / "fixtures" / "discord" / f"{status}.json").read_text())


@dataclass
class FakeDiscord:
    """`script`: one status per request (204 once it runs out)."""

    script: list[int] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and str(request.url) == URL
        assert request.headers["Content-Type"] == "application/json"
        body = json.loads(request.content)
        errors = sorted(VALIDATOR.iter_errors(body), key=str)
        assert not errors, f"contract violation: {[e.message for e in errors]}"
        self.requests.append(body)
        status = self.script.pop(0) if self.script else 204
        if status == 204:
            return httpx.Response(204)
        return httpx.Response(status, json=fixture(status), headers=HEADERS.get(status, {}))

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
