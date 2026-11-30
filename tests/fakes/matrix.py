"""Fake Matrix homeserver (client-server API `PUT .../rooms/{roomId}/send/m.room.message/{txnId}`).

Every request is checked against `tests/contracts/matrix.json` and the size limit. Responses come
from `tests/fixtures/matrix/`, modeled on the spec's examples:
- https://spec.matrix.org/latest/client-server-api/#put_matrixclientv3roomsroomidsendeventtypetxnid
- https://spec.matrix.org/latest/client-server-api/#standard-error-response
Like a real homeserver, a repeated txnId returns the original event instead of a new one.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote

import httpx
from jsonschema import Draft202012Validator

ROOT = Path(__file__).parent.parent
CONTRACT = json.loads((ROOT / "contracts" / "matrix.json").read_text())
VALIDATOR = Draft202012Validator(CONTRACT)
MAX_CONTENT_BYTES = 32_768
PREFIX = "/_matrix/client/v3/rooms/"


def fixture(name: str) -> dict:
    return json.loads((ROOT / "fixtures" / "matrix" / f"{name}.json").read_text())


# Scripted replies by name: (HTTP status, fixture, extra headers)
REPLIES = {
    "forbidden": (403, "M_FORBIDDEN", {}),
    "unknown_token": (401, "M_UNKNOWN_TOKEN", {}),
    "missing_token": (401, "M_MISSING_TOKEN", {}),
    "rate_limited": (429, "M_LIMIT_EXCEEDED", {}),  # retry_after_ms 2000 in the body
    "rate_limited_header": (429, "M_LIMIT_EXCEEDED", {"Retry-After": "5"}),
    "too_large": (413, "M_TOO_LARGE", {}),
    "server_error": (500, "M_UNKNOWN", {}),
}
RAW = {
    "redirect": lambda: httpx.Response(302, headers={"Location": "https://evil.example/collect"}),
    "html_body": lambda: httpx.Response(502, text="<html>Bad Gateway</html>"),
}
# A timeout after the request reached the server: the event *was* stored.
FAILURES = {"connect_error": httpx.ConnectError, "read_timeout": httpx.ReadTimeout}


@dataclass
class FakeHomeserver:
    """`script` is consumed one reply per request; when empty every request succeeds."""

    token: str = "fake-matrix-token-for-tests"
    host: str = "matrix.example.org"
    room_id: str = "!cURbafjkfsMDVwdRDQ:example.org"
    script: list[str] = field(default_factory=list)
    requests: list[dict] = field(default_factory=list)  # every PUT, retries included
    txn_ids: list[str] = field(default_factory=list)
    events: dict[str, dict] = field(default_factory=dict)  # txnId -> stored content

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.method == "PUT"
        assert request.url.host == self.host
        raw_path = request.url.raw_path.decode()
        assert raw_path.startswith(PREFIX), raw_path
        room, kind, event_type, txn = raw_path[len(PREFIX) :].split("/")
        assert unquote(room) == self.room_id and "!" not in room  # room id is percent-encoded
        assert (kind, event_type) == ("send", "m.room.message")
        assert request.headers["Authorization"] == f"Bearer {self.token}"
        assert request.headers["Content-Type"] == "application/json"
        assert len(request.content) <= MAX_CONTENT_BYTES, len(request.content)
        body = json.loads(request.content)
        errors = sorted(VALIDATOR.iter_errors(body), key=str)
        assert not errors, f"contract violation: {[e.message for e in errors]}"
        txn = unquote(txn)
        self.requests.append(body)
        self.txn_ids.append(txn)
        reply = self.script.pop(0) if self.script else "ok"
        if reply == "read_timeout":
            self.events.setdefault(txn, body)  # stored, but the answer never arrived
        if reply in FAILURES:
            raise FAILURES[reply](reply, request=request)
        if reply in RAW:
            return RAW[reply]()
        if reply == "ok":
            self.events.setdefault(txn, body)  # a repeated txnId is not stored twice
            return httpx.Response(200, json=fixture("success"))
        status, name, headers = REPLIES[reply]
        return httpx.Response(status, json=fixture(name), headers=headers)

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
