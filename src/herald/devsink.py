"""`herald dev sink`: a local webhook receiver for end-to-end tests without an agent platform.

It checks the HMAC signature, the Standard Webhooks signature or the bearer token, validates `herald.event/v1` envelopes against
docs/schemas/herald-event-v1.json, prints one line per event and saves each body as JSON.
"""

from __future__ import annotations

import hmac
import json
import re
import time
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from jsonschema import Draft202012Validator

from .notify.webhook import SIGNATURE_HEADER, sw_key, sw_verify, verify

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "docs" / "schemas" / "herald-event-v1.json"


def load_schema() -> dict:
    return json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))


def summarize(event: dict) -> str:
    data = event["data"]
    head = f"{event['type']} {event['id']} {data['language']} {data['date']}"
    if event["type"] == "briefing.published":
        return f"{head}: {data['story_count']} stories, {len(data['sections'])} sections"
    return f"{head}: run {data['run_id']} failed: {data['error'][:120]}"


def make_sink(
    host: str = "127.0.0.1",
    port: int = 8787,
    secret: str | None = None,
    token: str | None = None,
    out: Path = Path("herald-sink"),
    log: Callable[[str], None] = print,
    sw_secret: str | None = None,
) -> HTTPServer:
    """Build the server (port 0 picks a free port); call serve_forever() to run it."""
    if sw_secret:
        sw_key(sw_secret)  # fail at start on a malformed whsec_ secret
    validator = Draft202012Validator(load_schema())
    out.mkdir(parents=True, exist_ok=True)

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if secret and not verify(secret, self.headers.get(SIGNATURE_HEADER, ""), body):
                return self._reply(401, "bad or missing signature")
            if sw_secret and not sw_verify(sw_secret, self.headers, body):
                return self._reply(401, "bad, stale or missing Standard Webhooks signature")
            got = self.headers.get("Authorization", "").encode("utf-8", "replace")
            if token and not hmac.compare_digest(got, f"Bearer {token}".encode()):
                return self._reply(401, "bad or missing bearer token")
            try:
                event = json.loads(body)
            except ValueError:
                return self._reply(400, "body is not JSON")
            if isinstance(event, dict) and "spec" in event:
                error = next(iter(sorted(validator.iter_errors(event), key=str)), None)
                if error is not None:
                    return self._reply(400, f"schema: {error.message}")
                name, line = event["id"], summarize(event)
            else:  # format markdown/text or a template: no envelope to validate
                name = (
                    self.headers.get("X-Herald-Event-Id")
                    or self.headers.get("webhook-id")
                    or f"raw-{time.time_ns()}"
                )
                line = f"{self.headers.get('X-Herald-Event', '?')} {name}: non-envelope payload"
            name = re.sub(r"[^A-Za-z0-9_.-]", "_", name)
            (out / f"{name}.json").write_bytes(body)  # same id overwrites: duplicates collapse
            log(line)
            self._reply(200, "ok")

        def _reply(self, status: int, text: str) -> None:
            if status >= 400:
                log(f"rejected ({status}): {text}")
            payload = json.dumps({"status": status, "detail": text}).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, format: str, *args) -> None:  # one line per event is enough
            pass

    return HTTPServer((host, port), Handler)


def serve(
    host: str,
    port: int,
    secret: str | None,
    token: str | None,
    out: Path,
    sw_secret: str | None = None,
) -> int:
    def say(line: str) -> None:  # flushed: the sink usually runs in the background, logged
        print(line, flush=True)

    try:
        server = make_sink(host, port, secret, token, out, log=say, sw_secret=sw_secret)
    except ValueError as e:
        say(f"herald sink: {e}")
        return 2
    auth = (
        "hmac" if secret else "standard-webhooks" if sw_secret else "bearer" if token else "no auth"
    )
    say(f"herald sink on http://{host}:{server.server_port}/ ({auth}), saving to {out}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0
