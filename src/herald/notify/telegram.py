"""Telegram bot delivery (Bot API sendMessage, HTML parse mode, chunked at 4096 chars).

With `"subscribers": true` every confirmed bot subscriber (see `herald bot telegram`) gets
the briefing in their language, limited to the categories they follow. `chat_id` is then
optional and, when set, still gets the full briefing and the operator alerts; subscribers
never get alerts.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

import httpx

from ..config import require
from ..http import redact
from . import Briefing, DeliveryResult, Notifier, register
from .markup import chunk, to_telegram_html

log = logging.getLogger(__name__)

API = "https://api.telegram.org/bot{token}/{method}"
LIMIT = 4000  # Telegram max is 4096; leave room for tags
# Bot API FAQ: at most ~30 messages per second across chats, so pace sends at 20 per second,
# and avoid more than one message per second in a single chat (multi-part briefings)
SEND_INTERVAL = 0.05
CHAT_INTERVAL = 1.0
RETRIES = 3
MAX_WAIT = 60.0
_sleep = asyncio.sleep  # replaced in tests
# errors raised before the request reached Telegram: safe to resend even a sendMessage
_NOT_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)


class TelegramError(Exception):
    def __init__(self, method: str, status: int, description: str) -> None:
        super().__init__(f"{method}: {description}")
        self.status = status
        self.description = description


class TelegramAPI:
    """Minimal Bot API client: JSON calls and paced sendMessage.

    Retries: 429 (`retry_after`) and connection failures always; 5xx and read timeouts only for
    `idempotent` calls (getUpdates), since a sendMessage may already have been delivered."""

    def __init__(
        self,
        client: httpx.AsyncClient,
        token: str,
        interval: float = SEND_INTERVAL,
        chat_interval: float = CHAT_INTERVAL,
    ) -> None:
        self.client = client
        self.token = token
        self.interval = interval
        self.chat_interval = chat_interval
        self._last = 0.0
        self._last_chat: dict[str, float] = {}

    async def call(
        self,
        method: str,
        payload: dict[str, Any],
        timeout: float | None = None,
        idempotent: bool = False,
    ):
        url = API.format(token=self.token, method=method)
        kw: dict[str, Any] = {"timeout": timeout} if timeout else {}
        for attempt in range(RETRIES + 1):
            try:
                resp = await self.client.post(url, json=payload, **kw)
            except httpx.TransportError as e:
                if attempt == RETRIES or not (idempotent or isinstance(e, _NOT_SENT)):
                    raise TelegramError(method, 0, redact(f"{type(e).__name__}: {e}")) from None
                await _sleep(2**attempt)
                continue
            data: dict[str, Any] = {}
            if resp.headers.get("content-type", "").startswith("application/json"):
                try:
                    data = resp.json()
                except ValueError:
                    data = {"description": "invalid JSON in response"}
                if not isinstance(data, dict):
                    data = {"description": "unexpected response"}
            if resp.status_code == 200 and data.get("ok"):
                return data.get("result")
            retryable = resp.status_code == 429 or (idempotent and resp.status_code >= 500)
            if retryable and attempt < RETRIES:
                wait = (data.get("parameters") or {}).get("retry_after") or 2**attempt
                await _sleep(min(float(wait), MAX_WAIT))
                continue
            raise TelegramError(
                method, resp.status_code, str(data.get("description") or resp.status_code)
            )
        raise AssertionError("unreachable")

    async def send(self, chat_id: str, markdown: str, buttons: list[str] | None = None) -> int:
        """Send Markdown as HTML messages split at story boundaries; returns the count.
        `buttons` become a one-time reply keyboard on the last message (one tap sends it)."""
        parts = chunk(to_telegram_html(markdown), LIMIT)
        for n, text in enumerate(parts, 1):
            now = time.monotonic()
            wait = max(
                self._last + self.interval - now,
                self._last_chat.get(chat_id, -1e9) + self.chat_interval - now,
            )
            if wait > 0:
                await _sleep(wait)
            payload: dict[str, Any] = {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "link_preview_options": {"is_disabled": True},
                "disable_notification": n > 1,
            }
            if buttons and n == len(parts):
                payload["reply_markup"] = {
                    "keyboard": [[{"text": b}] for b in buttons],
                    "resize_keyboard": True,
                    "one_time_keyboard": True,
                }
            try:
                await self.call("sendMessage", payload)
            except TelegramError as e:
                raise TelegramError(
                    "sendMessage", e.status, f"part {n}/{len(parts)}: {e.description}"
                ) from None
            finally:
                self._last = self._last_chat[chat_id] = time.monotonic()
        return len(parts)


def _configured(value: Any) -> str | None:
    text = str(value or "")
    return text if text and "${" not in text else None


@register
class TelegramNotifier(Notifier):
    """conf: bot_token, chat_id (user, group or @channel), languages, subscribers."""

    type = "telegram"

    @property
    def subscribers_mode(self) -> bool:
        return bool(self.conf.get("subscribers"))

    @property
    def languages(self) -> list[str]:
        """Subscribers pick their own language; `languages` then applies to `chat_id` only."""
        if self.subscribers_mode:
            return list(self.ctx.cfg.output.languages)
        return super().languages

    def _api(self) -> TelegramAPI:
        token = require(self.conf.get("bot_token"), "telegram bot_token")
        return TelegramAPI(self.ctx.http.client, token)

    def _chat_id(self) -> str | None:
        if self.subscribers_mode:
            return _configured(self.conf.get("chat_id"))
        return require(str(self.conf.get("chat_id") or ""), "telegram chat_id")

    async def send(self, briefing: Briefing) -> DeliveryResult:
        api = self._api()
        chat_id = self._chat_id()
        details: list[str] = []
        ok, reached = True, 0
        if chat_id and briefing.lang in super().languages:
            try:
                details.append(f"{await api.send(chat_id, briefing.markdown)} messages")
                reached += 1
            except TelegramError as e:  # still deliver to subscribers below
                ok = False
                details.append(f"chat_id failed: {redact(e.description)}")
        if self.subscribers_mode:
            sent, failed = await self._send_subscribers(api, briefing)
            details.append(f"{sent} subscribers" + (f", {failed} failed" if failed else ""))
            ok, reached = ok and not failed, reached + sent
        return DeliveryResult(self.type, ok, ", ".join(details), reached)

    async def _send_subscribers(self, api: TelegramAPI, briefing: Briefing) -> tuple[int, int]:
        from ..bot.commands import TEXT, enabled_categories, has_calendar, personalize

        store = self.ctx.store
        cats = enabled_categories(self.ctx.cfg)
        note = TEXT.get(briefing.lang, TEXT["en"])["today_empty"]
        # a run limited to some categories (an edition of `run --scheduled`, or --profile)
        # skips subscribers who follow none of them, unless it carries the calendar: they get
        # that, without the "nothing in your categories" note (theirs come in another edition)
        covered = set(self.ctx.profiles) if self.ctx.stats.profiles else None
        calendar = has_calendar(briefing.markdown, briefing.lang)
        sent = failed = 0
        for sub in store.active_chat_subscribers(self.type, briefing.lang):
            follow = sub["categories"]
            outside = covered is not None and bool(follow) and not covered & set(follow)
            if outside and not calendar:
                continue
            md = personalize(
                briefing.markdown, briefing.lang, follow, cats, "" if outside else note
            )
            try:
                await api.send(sub["chat_id"], md)
                sent += 1
            except TelegramError as e:
                if e.status == 403:  # the person blocked the bot or deleted the chat
                    store.unsubscribe_chat(self.type, sub["chat_id"])
                    continue
                failed += 1
                log.warning("telegram subscriber delivery failed: %s", redact(e.description))
        return sent, failed

    async def alert(self, day, text: str, error: str = "") -> DeliveryResult:
        """Operator alerts go to `chat_id` only, never to subscribers."""
        chat_id = self._chat_id()
        if not chat_id:
            return DeliveryResult(self.type, True, "no operator chat_id: alert skipped")
        try:
            n = await self._api().send(chat_id, text)
        except TelegramError as e:
            return DeliveryResult(self.type, False, redact(e.description))
        return DeliveryResult(self.type, True, f"{n} messages")
