"""Slack and Discord incoming webhooks.

Both answer 429 when a webhook posts too fast (Slack about one message a second, Discord a
per-webhook bucket and 30 messages a minute per channel), and a long briefing is many Discord
messages: a 429 waits `Retry-After` and retries the same message instead of failing midway.
"""

from __future__ import annotations

import asyncio
import json
import math
import re

import httpx

from ..config import require
from . import Briefing, DeliveryResult, Notifier, register
from .markup import chunk, to_slack_mrkdwn

MAX_ATTEMPTS = 3
RETRY_AFTER_CAP_S = 60.0


def _retry_after(resp: httpx.Response) -> float:
    """Seconds from `Retry-After` (Discord may send decimals), capped; 1 s when unusable."""
    try:
        seconds = float(resp.headers.get("retry-after", ""))
    except ValueError:
        return 1.0
    return min(max(seconds, 0.0), RETRY_AFTER_CAP_S) if math.isfinite(seconds) else 1.0


def _json(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode()


async def _post(
    notifier: Notifier, url: str, body: bytes, headers: dict | None = None
) -> str | None:
    for attempt in range(1, MAX_ATTEMPTS + 1):
        resp = await notifier.ctx.http.client.post(
            url, content=body, headers={"Content-Type": "application/json", **(headers or {})}
        )
        if resp.status_code != 429 or attempt == MAX_ATTEMPTS:
            break
        await notifier.sleep(_retry_after(resp))  # type: ignore[attr-defined]
    if resp.status_code >= 300:
        return f"HTTP {resp.status_code}: {resp.text[:200]}"
    return None


@register
class SlackNotifier(Notifier):
    """conf: webhook_url. Sends mrkdwn sections, split under Slack's 3000-char block limit."""

    type = "slack"
    sleep = staticmethod(asyncio.sleep)

    async def send(self, briefing: Briefing) -> DeliveryResult:
        url = require(self.conf.get("webhook_url"), "slack webhook_url")
        parts = chunk(to_slack_mrkdwn(briefing.markdown), 2900)
        for i in range(0, len(parts), 45):  # max 50 blocks per message
            blocks = [
                {"type": "section", "text": {"type": "mrkdwn", "text": p}}
                for p in parts[i : i + 45]
            ]
            err = await _post(self, url, _json({"text": briefing.title, "blocks": blocks}))
            if err:
                return DeliveryResult(self.type, False, err)
        return DeliveryResult(self.type, True, f"{len(parts)} blocks")


@register
class DiscordNotifier(Notifier):
    """conf: webhook_url. Discord renders Markdown natively; 2000 chars per message."""

    type = "discord"
    sleep = staticmethod(asyncio.sleep)

    async def send(self, briefing: Briefing) -> DeliveryResult:
        url = require(self.conf.get("webhook_url"), "discord webhook_url")
        # wrap link URLs in <...> so Discord does not unfurl every source
        text = re.sub(r"\]\((https?://[^)\s]+)\)", r"](<\1>)", briefing.markdown)
        parts = chunk(text, 1900)
        for n, p in enumerate(parts, 1):
            payload = {
                "content": p,
                "flags": 4,  # SUPPRESS_EMBEDS
                "allowed_mentions": {"parse": []},  # third-party text never pings anyone
            }
            err = await _post(self, url, _json(payload))
            if err:
                return DeliveryResult(self.type, False, f"message {n}/{len(parts)}: {err}")
        return DeliveryResult(self.type, True, f"{len(parts)} messages")
