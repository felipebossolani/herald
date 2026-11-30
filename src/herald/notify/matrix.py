"""Matrix delivery through the client-server API, on any homeserver.

Each part of the briefing is one `m.room.message` (`m.text`) event with a plain `body` and an
HTML `formatted_body`, sent with `PUT .../rooms/{roomId}/send/m.room.message/{txnId}`. The
transaction id is derived from the day, language, part number and part text, so a retry (or a
rerun with the same text) is deduplicated by the homeserver instead of posting twice.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from datetime import date
from typing import Any
from urllib.parse import quote

import httpx

from ..config import require
from ..http import redact, safe_for_token
from . import Briefing, DeliveryResult, Notifier, register
from .markup import chunk, to_html_fragment, to_plain_text

PATH = "/_matrix/client/v3/rooms/{room}/send/m.room.message/{txn}"
CHUNK_CHARS = 12_000
# A whole event, signatures included, must stay under 65536 bytes; keep the content at half that.
MAX_CONTENT_BYTES = 32_768
MAX_ATTEMPTS = 3
RETRY_AFTER_CAP_S = 30.0
ROOM_ID = re.compile(r"^![^\s/]+$")  # room v12 ids have no :server part

ERROR_HINTS = {
    "M_UNKNOWN_TOKEN": "access token not recognised: check MATRIX_TOKEN",
    "M_MISSING_TOKEN": "no access token sent: check MATRIX_TOKEN",
    "M_FORBIDDEN": "not allowed to post: invite the bot user and make it join the room",
    "M_NOT_FOUND": "room not found: check room_id",
    "M_LIMIT_EXCEEDED": "rate limited by the homeserver",
    "M_TOO_LARGE": "event too large",
    "M_BAD_JSON": "homeserver rejected the event",
    "M_NOT_JSON": "homeserver rejected the event",
}


def txn_id(day: date, lang: str, part: int, text: str) -> str:
    """Stable per (day, language, part, text): retries reuse it, changed text gets a new one."""
    digest = hashlib.sha256(text.encode()).hexdigest()[:16]
    return f"herald.{day.isoformat()}.{lang}.{part}.{digest}"


def content(markdown: str) -> dict[str, Any]:
    return {
        "msgtype": "m.text",
        "body": to_plain_text(markdown),
        "format": "org.matrix.custom.html",
        "formatted_body": to_html_fragment(markdown),
    }


def encode(event: dict[str, Any]) -> bytes:
    return json.dumps(event, ensure_ascii=False).encode()


def split(markdown: str) -> list[str]:
    """Chunk at story boundaries, halving the size until every event fits MAX_CONTENT_BYTES."""
    limit = CHUNK_CHARS
    while True:
        parts = chunk(markdown, limit)
        if limit <= 500 or all(len(encode(content(p))) <= MAX_CONTENT_BYTES for p in parts):
            return parts
        limit //= 2


@register
class MatrixNotifier(Notifier):
    """conf: homeserver (https://matrix.example), access_token, room_id (starts with !), languages."""

    type = "matrix"
    sleep = staticmethod(asyncio.sleep)

    async def send(self, briefing: Briefing) -> DeliveryResult:
        homeserver = require(self.conf.get("homeserver"), "matrix homeserver").rstrip("/")
        token = require(self.conf.get("access_token"), "matrix access_token")
        room = require(str(self.conf.get("room_id") or ""), "matrix room_id").strip()
        if not safe_for_token(homeserver):
            return DeliveryResult(
                self.type,
                False,
                "homeserver must be an https URL (plain http only for localhost or private hosts)",
            )
        if not ROOM_ID.match(room):
            return DeliveryResult(
                self.type, False, "room_id must be a room ID starting with ! (not a #alias)"
            )
        parts = split(briefing.markdown)
        for n, part in enumerate(parts, 1):
            txn = txn_id(briefing.day, briefing.lang, n, part)
            url = homeserver + PATH.format(room=quote(room, safe=""), txn=quote(txn, safe=""))
            err = await self._put(url, token, encode(content(part)))
            if err:
                detail = f"part {n}/{len(parts)}: {err}" if len(parts) > 1 else err
                return DeliveryResult(self.type, False, detail.replace(token, "***")[:500])
        return DeliveryResult(self.type, True, f"{len(parts)} message(s)")

    async def _put(self, url: str, token: str, body: bytes) -> str | None:
        """PUT with bounded retries on 429, 5xx and transport errors.

        The transaction id makes the request idempotent, so even a timeout after the request
        was sent is safe to retry: the homeserver returns the original event instead of a copy.
        """
        headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        err = "not sent"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            delay = float(2 ** (attempt - 1))
            try:
                resp = await self.ctx.fetcher.client.put(
                    url, content=body, headers=headers, follow_redirects=False
                )
            except httpx.TransportError as e:
                err = redact(f"{type(e).__name__}: {e}")
            else:
                if resp.status_code == 200:
                    return None
                err, retry_ms = describe(resp)
                if resp.status_code != 429 and resp.status_code < 500:
                    return err  # 3xx and other 4xx: retrying will not help
                retry_after = resp.headers.get("retry-after", "")
                if retry_after.isdigit():
                    delay = min(float(retry_after), RETRY_AFTER_CAP_S)
                elif retry_ms is not None:
                    delay = min(retry_ms / 1000, RETRY_AFTER_CAP_S)
            if attempt < MAX_ATTEMPTS:
                await self.sleep(delay)
        return f"{err} (gave up after {MAX_ATTEMPTS} attempts)"


def describe(resp: httpx.Response) -> tuple[str, int | None]:
    """Turn a Matrix error body into `HTTP 403 M_FORBIDDEN hint: server message`."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("errcode"), str):
        return redact(f"HTTP {resp.status_code}: {resp.text[:200]}"), None
    code = data["errcode"]
    retry_ms = data.get("retry_after_ms")
    retry_ms = retry_ms if isinstance(retry_ms, int) and retry_ms >= 0 else None
    hint = ERROR_HINTS.get(code, "Matrix error")
    message = str(data.get("error", ""))
    return redact(f"HTTP {resp.status_code} {code} {hint}: {message}"[:300]), retry_ms
