"""Telegram bot delivery (Bot API sendMessage, HTML parse mode, chunked at 4096 chars)."""

from __future__ import annotations

from ..config import require
from . import Briefing, DeliveryResult, Notifier, register
from .markup import chunk, to_telegram_html

API = "https://api.telegram.org/bot{token}/sendMessage"
LIMIT = 4000  # Telegram max is 4096; leave room for tags


@register
class TelegramNotifier(Notifier):
    """conf: bot_token, chat_id (user, group or @channel), languages."""

    type = "telegram"

    async def send(self, briefing: Briefing) -> DeliveryResult:
        token = require(self.conf.get("bot_token"), "telegram bot_token")
        chat_id = require(str(self.conf.get("chat_id") or ""), "telegram chat_id")
        parts = chunk(to_telegram_html(briefing.markdown), LIMIT)
        for n, text in enumerate(parts, 1):
            resp = await self.ctx.fetcher.client.post(
                API.format(token=token),
                json={
                    "chat_id": chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                    "disable_notification": n > 1,
                },
            )
            data = (
                resp.json()
                if resp.headers.get("content-type", "").startswith("application/json")
                else {}
            )
            if resp.status_code != 200 or not data.get("ok"):
                return DeliveryResult(
                    self.type,
                    False,
                    f"part {n}/{len(parts)}: {data.get('description', resp.status_code)}",
                )
        return DeliveryResult(self.type, True, f"{len(parts)} messages")
