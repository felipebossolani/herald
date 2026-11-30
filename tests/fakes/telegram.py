"""Fake Telegram Bot API: getUpdates batches and scripted sendMessage outcomes, with bodies
from tests/fixtures/telegram/. Every request is checked against tests/contracts/telegram.json."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import httpx
from jsonschema import Draft202012Validator

from tests.conftest import FIXTURES

CONTRACT = json.loads((Path(__file__).parent.parent / "contracts" / "telegram.json").read_text())
ERRORS = {
    400: "400.json",
    401: "401.json",
    403: "403.json",
    409: "409.json",
    429: "429.json",
}


def validator(name: str) -> Draft202012Validator:
    return Draft202012Validator({"$ref": f"#/$defs/{name}", "$defs": CONTRACT["$defs"]})


def body(name: str) -> bytes:
    return (FIXTURES / "telegram" / name).read_bytes()


def error(status: int) -> httpx.Response:
    if status in ERRORS:
        return httpx.Response(
            status, content=body(ERRORS[status]), headers={"Content-Type": "application/json"}
        )
    return httpx.Response(status, content=body("502.html"), headers={"Content-Type": "text/html"})


class FakeBotAPI:
    """`updates`: getUpdates answers in order (a list of updates, or a status code). When they
    run out, `on_idle` is called (tests stop the poller there) and an empty list is returned.
    `send_script`: sendMessage outcomes in order (status codes); 200 once it runs out."""

    def __init__(
        self,
        updates: list[list[dict] | int | str] | None = None,
        send_script: list[int] | None = None,
        on_idle: Callable[[], None] | None = None,
        token: str = "fake-telegram-token-for-tests",
    ) -> None:
        self.updates = list(updates or [])
        self.send_script = list(send_script or [])
        self.on_idle = on_idle
        self.token = token
        self.calls: list[tuple[str, dict]] = []

    @property
    def sent(self) -> list[dict]:
        return [p for m, p in self.calls if m == "sendMessage"]

    def handler(self, request: httpx.Request) -> httpx.Response:
        prefix = f"/bot{self.token}/"
        assert request.url.host == "api.telegram.org" and request.url.path.startswith(prefix)
        method = request.url.path[len(prefix) :]
        payload = json.loads(request.content or b"{}")
        errors = sorted(validator(f"{method}Request").iter_errors(payload), key=str)
        assert not errors, f"{method} request breaks the contract: {errors[0].message}"
        self.calls.append((method, payload))
        if method == "getUpdates":
            if not self.updates:
                if self.on_idle:
                    self.on_idle()
                return httpx.Response(200, json={"ok": True, "result": []})
            step = self.updates.pop(0)
            if step == "badjson":
                return httpx.Response(
                    200, content=b"{not json", headers={"Content-Type": "application/json"}
                )
            if isinstance(step, int):
                return error(step)
            return httpx.Response(200, json={"ok": True, "result": step})
        step = self.send_script.pop(0) if self.send_script else 200
        if step != 200:
            return error(step)
        return httpx.Response(
            200, content=body("sendMessage.json"), headers={"Content-Type": "application/json"}
        )

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handler)


def recorded_updates() -> list[dict]:
    return json.loads(body("getUpdates.json"))["result"]
