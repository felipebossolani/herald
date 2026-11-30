"""Google Chat delivery through a space's incoming webhook.

Each `#`/`##` section becomes a card (`cardsV2`); cards are packed into messages under the
32,000-byte message limit. Every message of a day carries the same `thread.threadKey`, and the
URL gets `messageReplyOption=REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD`, so a day's briefing (and a
failure alert) stays in one thread. Only connect errors and 429 are retried; each message also
carries a deterministic `requestId`, so if the webhook honors it a retry returns the message
Chat already created instead of posting it twice.
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from typing import Any
from urllib.parse import urlencode

import httpx

from ..config import require
from ..http import redact
from . import Briefing, DeliveryResult, Notifier, register
from .markup import chunk, to_card_html

HOST = "chat.googleapis.com"
MAX_MESSAGE_BYTES = 32_000  # "The maximum message size, including the message contents"
BUDGET_BYTES = 30_000
MAX_WIDGETS = 100  # per card; Chat drops the sections that go past it
MAX_CARDS = 10  # per message: keeps one message readable (the API states no limit)
TITLE_LIMIT = 200
MAX_ATTEMPTS = 3
RETRY_AFTER_CAP_S = 30.0

Card = dict[str, Any]


def _title(text: str) -> str:
    text = re.sub(r"\*\*?|\\(?=[\[\]])", "", re.sub(r"\s+", " ", text)).strip()
    return text[: TITLE_LIMIT - 1] + "…" if len(text) > TITLE_LIMIT else text or "Herald"


def _paragraph(html: str) -> dict[str, Any]:
    return {"textParagraph": {"text": html}}


def sections(markdown: str, fallback_title: str) -> list[tuple[str, list[dict[str, Any]]]]:
    """(card title, widgets) per `#`/`##` heading; text before any heading goes under the title."""
    out: list[tuple[str, list[dict[str, Any]]]] = []
    for para in re.split(r"\n\s*\n", markdown.strip()):
        lines = [ln for ln in para.splitlines() if ln.strip() != "---"]
        if not lines:
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", lines[0])
        if heading and len(heading.group(1)) <= 2:
            out.append((_title(heading.group(2)), []))
            lines = lines[1:]
        elif heading:
            lines[0] = f"**{heading.group(2)}**"
        if not lines:
            continue
        if not out:
            out.append((_title(fallback_title), []))
        text = "\n".join(lines)
        out[-1][1].extend(_paragraph(to_card_html(p)) for p in chunk(text, BUDGET_BYTES // 8))
    return [(t, w) for t, w in out if w]


def _card(n: int, title: str, widgets: list[dict[str, Any]]) -> Card:
    return {
        "cardId": f"herald-{n}",
        "card": {"header": {"title": title}, "sections": [{"widgets": widgets}]},
    }


def message(cards: list[Card], fallback: str, thread_key: str) -> dict[str, Any]:
    return {"fallbackText": fallback, "cardsV2": cards, "thread": {"threadKey": thread_key}}


def encode(data: dict[str, Any]) -> bytes:
    return json.dumps(data, ensure_ascii=False).encode()


def messages(markdown: str, title: str, thread_key: str) -> list[dict[str, Any]]:
    """Pack section cards into messages under the byte budget; split a card that is too big."""

    def size(cards: list[Card]) -> int:
        return len(encode(message(cards, title, thread_key)))

    cards: list[Card] = []
    for heading, widgets in sections(markdown, title):
        part: list[dict[str, Any]] = []
        for w in widgets:
            candidate = [*part, w]
            too_big = size([_card(0, heading, candidate)]) > BUDGET_BYTES
            if part and (len(candidate) > MAX_WIDGETS or too_big):
                cards.append(_card(len(cards), heading, part))
                part = []
            part.append(w)
        if part:
            cards.append(_card(len(cards), heading, part))

    out: list[list[Card]] = []
    for card in cards:
        if out and len(out[-1]) < MAX_CARDS and size([*out[-1], card]) <= BUDGET_BYTES:
            out[-1].append(card)
        else:
            out.append([card])
    total = len(out)
    return [
        message(group, f"{title} ({i}/{total})" if total > 1 else title, thread_key)
        for i, group in enumerate(out, 1)
    ]


@register
class GoogleChatNotifier(Notifier):
    """conf: webhook_url (the space's incoming webhook, with key and token), interval_s
    (pause between messages, default 1.1: Chat allows 1 request per second per space),
    languages, alerts."""

    type = "google_chat"
    sleep = staticmethod(asyncio.sleep)

    async def send(self, briefing: Briefing) -> DeliveryResult:
        url = require(self.conf.get("webhook_url"), "google_chat webhook_url")
        if not url.startswith("https://"):
            return DeliveryResult(
                self.type, False, f"webhook_url must be https (https://{HOST}/...)"
            )
        thread_key = f"herald-{briefing.day.isoformat()}"
        msgs = messages(briefing.markdown, briefing.title, thread_key)
        interval = float(self.conf.get("interval_s", 1.1))
        for n, msg in enumerate(msgs, 1):
            if n > 1 and interval > 0:
                await self.sleep(interval)
            # stable across retries of this run, new for the next run
            request_id = uuid.uuid5(
                uuid.NAMESPACE_URL,
                f"herald:{self.ctx.stats.run_id}:{thread_key}:{briefing.lang}:{n}:{briefing.title}",
            )
            err = await self._post(self._url(url, str(request_id)), encode(msg))
            if err:
                where = f"message {n}/{len(msgs)}: " if len(msgs) > 1 else ""
                return DeliveryResult(self.type, False, redact(where + err).replace(url, "***"))
        cards = sum(len(m["cardsV2"]) for m in msgs)
        return DeliveryResult(self.type, True, f"{len(msgs)} message(s), {cards} card(s)")

    @staticmethod
    def _url(url: str, request_id: str) -> str:
        # append, never rebuild: the configured URL keeps its exact key/token encoding
        params = {"requestId": request_id}
        if "messageReplyOption=" not in url:
            params["messageReplyOption"] = "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"
        return url + ("&" if "?" in url else "?") + urlencode(params)

    async def _post(self, url: str, body: bytes) -> str | None:
        """Retries only connect errors and 429. Webhooks are not documented to honor the
        requestId, so a 5xx or a timeout may already have posted and is not retried."""
        err = "not sent"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            delay = float(2 ** (attempt - 1))
            try:
                resp = await self.ctx.fetcher.client.post(
                    url,
                    content=body,
                    headers={"Content-Type": "application/json; charset=UTF-8"},
                    follow_redirects=False,
                )
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                err = f"{type(e).__name__}: {e}"
            except httpx.HTTPError as e:
                return f"{type(e).__name__}: {e} (not retried: may have been delivered)"
            else:
                if resp.status_code == 200:
                    return None
                err = describe(resp)
                if resp.status_code >= 500:
                    return f"{err} (not retried: may have been delivered)"
                if resp.status_code != 429:
                    return err  # 3xx and other 4xx: retrying will not help
                retry_after = resp.headers.get("retry-after", "")
                if retry_after.isdigit():
                    delay = min(float(retry_after), RETRY_AFTER_CAP_S)
            if attempt < MAX_ATTEMPTS:
                await self.sleep(delay)
        return f"{err} (gave up after {MAX_ATTEMPTS} attempts)"


HINTS = {
    "UNAUTHENTICATED": "check the webhook key and token",
    "PERMISSION_DENIED": "the webhook was deleted or the space no longer allows it",
    "NOT_FOUND": "space or webhook not found",
    "INVALID_ARGUMENT": "Chat rejected the message",
    "RESOURCE_EXHAUSTED": "rate limit: 1 message per second per space",
}


def describe(resp: httpx.Response) -> str:
    """`HTTP 400 INVALID_ARGUMENT (hint): message` from a google.rpc.Status body."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    status = data.get("error", data) if isinstance(data, dict) else None
    if isinstance(status, dict) and isinstance(status.get("status"), str):
        hint = HINTS.get(status["status"])
        hint = f" ({hint})" if hint else ""
        return f"HTTP {resp.status_code} {status['status']}{hint}: {status.get('message', '')}"[
            :300
        ]
    return f"HTTP {resp.status_code}: {resp.text[:200]}"
