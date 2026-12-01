"""Fake Slack incoming webhook (`POST https://hooks.slack.com/services/...`).

Every request is checked against `tests/contracts/slack.json`. Replies (status and plain-text
body) come from `tests/fixtures/slack/replies.json`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
VALIDATOR = Draft202012Validator(json.loads((ROOT / "contracts" / "slack.json").read_text()))
REPLIES = json.loads((ROOT / "fixtures" / "slack" / "replies.json").read_text())
URL = "https://hooks.slack.com/services/T000/B000/fake-slack-path-for-tests"


@dataclass
class FakeSlack:
    """`script` is consumed one reply per request; when empty every request succeeds."""

    script: list[str] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST" and str(request.url) == URL
        assert request.headers["Content-Type"] == "application/json"
        body = json.loads(request.content)
        errors = sorted(VALIDATOR.iter_errors(body), key=str)
        assert not errors, f"contract violation: {[e.message for e in errors]}"
        self.requests.append(body)
        status, text = REPLIES[self.script.pop(0) if self.script else "ok"]
        headers = {"Retry-After": "2"} if status == 429 else {}
        return httpx.Response(status, text=text, headers=headers)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
