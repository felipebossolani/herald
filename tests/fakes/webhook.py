"""Fake webhook receiver: scripted statuses with recorded bodies from tests/fixtures/webhook/."""

from __future__ import annotations

import httpx

from tests.conftest import FIXTURES

BODIES = {
    200: ("200.json", "application/json"),
    400: ("400.json", "application/json"),
    401: ("401.json", "application/json"),
    429: ("429.json", "application/json"),
    503: ("503.html", "text/html"),
}


class FakeReceiver:
    """Answers each request with the next scripted step: a status code, or "error" for a
    connection failure. Once the script runs out it answers 200."""

    def __init__(self, *script: int | str, retry_after: str | None = None) -> None:
        self.script = list(script)
        self.retry_after = retry_after
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        step = self.script.pop(0) if self.script else 200
        if step == "error":
            raise httpx.ConnectError("connection refused", request=request)
        name, ctype = BODIES.get(int(step), BODIES[503])
        headers = {"Content-Type": ctype}
        if step == 429 and self.retry_after is not None:
            headers["Retry-After"] = self.retry_after
        return httpx.Response(
            int(step), content=(FIXTURES / "webhook" / name).read_bytes(), headers=headers
        )

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)
