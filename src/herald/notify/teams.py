"""Microsoft Teams delivery through a Workflows webhook (Power Automate).

The flow "Post to a channel when a webhook request is received" takes a `message` whose single
attachment is an Adaptive Card. Office 365 connector webhooks (MessageCard, `webhook.office.com`)
were retired in May 2026, so Herald only sends Adaptive Cards to Workflows URLs.

Teams rejects messages over 28 KB, so the briefing goes out as several cards, each holding
whole sections while they fit. A Workflows trigger is not idempotent: a 5xx or a timeout may
still have posted the card, so only connect errors and 429 are retried.
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import httpx

from ..config import require
from ..http import redact
from . import Briefing, DeliveryResult, Notifier, register
from .markup import chunk, to_teams_markdown

CARD_VERSION = "1.4"  # rendered by Teams desktop, web and mobile
MAX_PAYLOAD_BYTES = 28 * 1024  # Teams: "The message size limit is 28 KB"
BUDGET_BYTES = 24 * 1024  # room for JSON escaping differences and the attachment envelope
MAX_ATTEMPTS = 3
RETRY_AFTER_CAP_S = 30.0
LEGACY_HOSTS = ("webhook.office.com", "outlook.office.com")

TextBlock = dict[str, Any]


def sections(markdown: str) -> list[list[TextBlock]]:
    """One list of TextBlocks per `##` section; the title and intro form the first one."""
    out: list[list[TextBlock]] = [[]]
    for para in re.split(r"\n\s*\n", markdown.strip()):
        lines = [ln for ln in para.splitlines() if ln.strip() != "---"]
        if not lines:
            continue
        heading = re.match(r"^(#{1,3})\s+(.*)$", lines[0])
        if heading:
            level = len(heading.group(1))
            if level == 2:
                out.append([])
            out[-1].append(_heading(level, to_teams_markdown(heading.group(2))))
            lines = lines[1:]
            if not lines:
                continue
        out[-1].append(
            {"type": "TextBlock", "text": to_teams_markdown("\n".join(lines)), "wrap": True}
        )
    return [s for s in out if s]


def _heading(level: int, text: str) -> TextBlock:
    block: TextBlock = {"type": "TextBlock", "text": text, "wrap": True, "weight": "Bolder"}
    if level == 1:
        block["size"] = "Large"
    elif level == 2:
        block.update(size="Medium", spacing="ExtraLarge", separator=True)
    else:
        block["spacing"] = "Medium"
    return block


def payload(body: list[TextBlock]) -> dict[str, Any]:
    card = {
        "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
        "type": "AdaptiveCard",
        "version": CARD_VERSION,
        "msteams": {"width": "Full"},
        "body": body,
    }
    return {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "contentUrl": None,
                "content": card,
            }
        ],
    }


def encode(data: dict[str, Any]) -> bytes:
    return json.dumps(data, ensure_ascii=False).encode()


def _size(blocks: list[TextBlock]) -> int:
    return len(encode(payload(blocks)))


def _split_block(block: TextBlock) -> list[TextBlock]:
    """A single paragraph over budget: cut it on line breaks (never happens with real briefs)."""
    if _size([block]) <= BUDGET_BYTES:
        return [block]
    return [{**block, "text": part} for part in chunk(block["text"], BUDGET_BYTES // 4)]


def cards(markdown: str) -> list[list[TextBlock]]:
    """Pack whole sections into cards under the budget; split a section only if it alone is over."""
    out: list[list[TextBlock]] = []
    cur: list[TextBlock] = []
    for section in sections(markdown):
        if cur and _size(cur + section) > BUDGET_BYTES:
            out.append(cur)
            cur = []
        for block in (b for blk in section for b in _split_block(blk)):
            if cur and _size([*cur, block]) > BUDGET_BYTES:
                out.append(cur)
                cur = []
            cur.append(block)
    if cur:
        out.append(cur)
    return out


@register
class TeamsNotifier(Notifier):
    """conf: webhook_url (a Workflows "Post to a channel when a webhook request is received"
    URL), interval_s (pause between cards, default 1), languages, alerts."""

    type = "teams"
    sleep = staticmethod(asyncio.sleep)

    async def send(self, briefing: Briefing) -> DeliveryResult:
        url = require(self.conf.get("webhook_url"), "teams webhook_url")
        host = httpx.URL(url).host
        if host.endswith(LEGACY_HOSTS):
            return DeliveryResult(
                self.type,
                False,
                "Office 365 connector webhooks were retired in May 2026: create a Teams "
                "Workflows webhook and use its URL",
            )
        if not url.startswith("https://"):
            return DeliveryResult(self.type, False, "webhook_url must be https")
        parts = cards(briefing.markdown)
        interval = float(self.conf.get("interval_s", 1.0))
        for n, body in enumerate(parts, 1):
            if n > 1 and interval > 0:
                await self.sleep(interval)  # flows run in parallel: pacing keeps cards in order
            err = await self._post(url, encode(payload(body)))
            if err:
                where = f"card {n}/{len(parts)}: " if len(parts) > 1 else ""
                return DeliveryResult(self.type, False, redact(where + err).replace(url, "***"))
        return DeliveryResult(self.type, True, f"{len(parts)} card(s)")

    async def _post(self, url: str, body: bytes) -> str | None:
        err = "not sent"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            delay = float(2 ** (attempt - 1))
            try:
                resp = await self.ctx.fetcher.client.post(
                    url,
                    content=body,
                    headers={"Content-Type": "application/json; charset=utf-8"},
                    follow_redirects=False,
                )
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                err = f"{type(e).__name__}: {e}"
            except httpx.HTTPError as e:
                return f"{type(e).__name__}: {e} (not retried: the card may have been posted)"
            else:
                if 200 <= resp.status_code < 300:
                    return None
                err = describe(resp)
                if resp.status_code != 429:
                    return err  # 5xx included: the flow may already have posted the card
                retry_after = resp.headers.get("retry-after", "")
                if retry_after.isdigit():
                    delay = min(float(retry_after), RETRY_AFTER_CAP_S)
            if attempt < MAX_ATTEMPTS:
                await self.sleep(delay)
        return f"{err} (gave up after {MAX_ATTEMPTS} attempts)"


def describe(resp: httpx.Response) -> str:
    """`HTTP 400 TriggerInputSchemaMismatch: ...` from a Logic Apps error body, else the raw text."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict) and isinstance(error.get("code"), str):
        return f"HTTP {resp.status_code} {error['code']}: {error.get('message', '')}"[:300]
    return f"HTTP {resp.status_code}: {resp.text[:200]}"
