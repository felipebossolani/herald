"""Fake Teams Workflows webhook (Power Automate "When a Teams webhook request is received").

Every request is checked against `tests/contracts/teams.json` and the 28 KB message limit.
A successful trigger answers 202 with an empty body; error bodies in `tests/fixtures/teams/`
follow the Logic Apps `{"error": {"code", "message"}}` shape the trigger endpoint returns.
- https://learn.microsoft.com/en-us/connectors/teams/
- https://learn.microsoft.com/en-us/microsoftteams/platform/webhooks-and-connectors/how-to/add-incoming-webhook
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
CONTRACT = json.loads((ROOT / "contracts" / "teams.json").read_text())
VALIDATOR = Draft202012Validator(CONTRACT)
MAX_BYTES = 28 * 1024
SIG = "fake-teams-sig-for-tests"
URL = (
    "https://default0c1b.2a.environment.api.powerplatform.com:443/powerautomate/automations/"
    "direct/workflows/0c1b2a3d4e5f/triggers/manual/paths/invoke"
    f"?api-version=1&sp=%2Ftriggers%2Fmanual%2Frun&sv=1.0&sig={SIG}"
)


def fixture(name: str) -> dict:
    return json.loads((ROOT / "fixtures" / "teams" / f"{name}.json").read_text())


# Scripted replies by name: (HTTP status, fixture, extra headers)
REPLIES = {
    "bad_schema": (400, "400", {}),
    "bad_sig": (401, "401", {}),
    "flow_deleted": (404, "404", {}),
    "too_large": (413, "413", {}),
    "throttled": (429, "429", {"Retry-After": "5"}),
    "bad_gateway": (502, "502", {}),
}
RAW = {
    "ok": lambda: httpx.Response(202),
    "redirect": lambda: httpx.Response(302, headers={"Location": "https://evil.example/collect"}),
    "html_body": lambda: httpx.Response(503, text="<html>Service Unavailable</html>"),
}
FAILURES = {"connect_error": httpx.ConnectError, "read_timeout": httpx.ReadTimeout}


@dataclass
class FakeWorkflow:
    """`script` is consumed one reply per request; when empty every request succeeds."""

    script: list[str] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)
    sizes: list[int] = field(default_factory=list)

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        expected = httpx.URL(URL)
        assert (request.url.host, request.url.path) == (expected.host, expected.path)
        assert request.url.params["sig"] == SIG
        assert request.headers["Content-Type"].startswith("application/json")
        assert "Authorization" not in request.headers  # "Anyone" trigger: no auth header
        assert len(request.content) <= MAX_BYTES, f"{len(request.content)} bytes > 28 KB"
        body = json.loads(request.content)
        errors = sorted(VALIDATOR.iter_errors(body), key=str)
        assert not errors, f"contract violation: {[e.message for e in errors]}"
        self.requests.append(body)
        self.sizes.append(len(request.content))
        reply = self.script.pop(0) if self.script else "ok"
        if reply in FAILURES:
            raise FAILURES[reply](reply, request=request)
        if reply in RAW:
            return RAW[reply]()
        status, name, headers = REPLIES[reply]
        return httpx.Response(status, json=fixture(name), headers=headers)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
