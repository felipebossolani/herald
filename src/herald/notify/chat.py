"""Slack and Discord incoming webhooks."""

from __future__ import annotations

import json
import re

from ..config import require
from . import Briefing, DeliveryResult, Notifier, register
from .markup import chunk, to_slack_mrkdwn


def _json(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode()


async def _post(
    notifier: Notifier, url: str, body: bytes, headers: dict | None = None
) -> str | None:
    resp = await notifier.ctx.fetcher.client.post(
        url, content=body, headers={"Content-Type": "application/json", **(headers or {})}
    )
    if resp.status_code >= 300:
        return f"HTTP {resp.status_code}: {resp.text[:200]}"
    return None


@register
class SlackNotifier(Notifier):
    """conf: webhook_url. Sends mrkdwn sections, split under Slack's 3000-char block limit."""

    type = "slack"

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

    async def send(self, briefing: Briefing) -> DeliveryResult:
        url = require(self.conf.get("webhook_url"), "discord webhook_url")
        # wrap link URLs in <...> so Discord does not unfurl every source
        text = re.sub(r"\]\((https?://[^)\s]+)\)", r"](<\1>)", briefing.markdown)
        parts = chunk(text, 1900)
        for p in parts:
            err = await _post(self, url, _json({"content": p, "flags": 4}))  # 4 = SUPPRESS_EMBEDS
            if err:
                return DeliveryResult(self.type, False, err)
        return DeliveryResult(self.type, True, f"{len(parts)} messages")
