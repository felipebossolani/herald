"""Phone push notifications: ntfy (ntfy.sh or self-hosted) and Pushover.

Both send the same short summary instead of the briefing: the date, the story count, the top 3
headlines by score and, when `site.base_url` is set, a link to the day's page. Run-failure
alerts go out with a higher priority.
"""

from __future__ import annotations

import asyncio
import re
from datetime import date
from typing import Any

import httpx

from ..config import require
from ..http import redact, safe_for_token
from . import Briefing, DeliveryResult, Notifier, register
from .markup import to_plain_text

MAX_ATTEMPTS = 3
RETRY_AFTER_CAP_S = 30.0
HEADLINE_LIMIT = 200

TEXT = {
    "pt-BR": {
        "title": "Seu Herald de {date} está pronto",
        "count": "{n} notícias. Destaques:",
        "count_one": "1 notícia:",
        "open": "Abrir o briefing",
        "alert": "Herald: a execução falhou",
    },
    "en": {
        "title": "Your Herald for {date} is ready",
        "count": "{n} stories. Top:",
        "count_one": "1 story:",
        "open": "Open the briefing",
        "alert": "Herald: the run failed",
    },
}


def clip(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def clip_bytes(text: str, limit: int) -> str:
    """Cut to at most `limit` UTF-8 bytes without breaking a character."""
    if len(text.encode()) <= limit:
        return text
    return text.encode()[: limit - 3].decode(errors="ignore").rstrip() + "…"


def summary(briefing: Briefing, base_url: str | None) -> tuple[str, str, str | None]:
    """(title, message, page URL or None) for a briefing."""
    from ..pipeline.render import long_date

    lang = briefing.lang
    words = TEXT.get(lang, TEXT["en"])
    stories = sorted(
        (b for b in briefing.briefs if lang in b.text), key=lambda b: b.score or 0, reverse=True
    )
    lines = [words["count_one"] if len(stories) == 1 else words["count"].format(n=len(stories))]
    lines += [
        "• " + clip(re.sub(r"\s+", " ", b.text[lang].headline).strip(), HEADLINE_LIMIT)
        for b in stories[:3]
    ]
    url = f"{base_url.rstrip('/')}/{briefing.day}.{lang}.html" if base_url else None
    return words["title"].format(date=long_date(briefing.day, lang)), "\n".join(lines), url


class PushNotifier(Notifier):
    """Shared delivery for the push channels: bounded retries, no redirects, readable errors."""

    sleep = staticmethod(asyncio.sleep)
    min_delay = 1.0

    def retryable(self, status: int) -> bool:
        raise NotImplementedError

    async def post(self, url: str, secrets: list[str], **kw: Any) -> str | None:
        """POST with bounded retries on connect errors and the statuses `retryable` accepts.

        A timeout after the request was sent is not retried: the push may already be on the
        phone, and a retry would deliver it twice.
        """
        err = "not sent"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            delay = max(float(2 ** (attempt - 1)), self.min_delay)
            try:
                resp = await self.ctx.fetcher.client.post(url, follow_redirects=False, **kw)
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                err = redact(f"{type(e).__name__}: {e}")
            except httpx.HTTPError as e:
                err = f"{type(e).__name__}: {e} (not retried: may have been delivered)"
                return hide(redact(err), secrets)
            else:
                if resp.status_code == 200:
                    return None
                err = describe(resp)
                if not self.retryable(resp.status_code):
                    return hide(err, secrets)
                retry_after = resp.headers.get("retry-after", "")
                if retry_after.isdigit():
                    delay = min(max(float(retry_after), self.min_delay), RETRY_AFTER_CAP_S)
            if attempt < MAX_ATTEMPTS:
                await self.sleep(delay)
        return hide(f"{err} (gave up after {MAX_ATTEMPTS} attempts)", secrets)

    def result(self, err: str | None, what: str) -> DeliveryResult:
        return DeliveryResult(self.type, err is None, err[:500] if err else what)


def hide(text: str, secrets: list[str]) -> str:
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


def describe(resp: httpx.Response) -> str:
    """ntfy errors are `{code, http, error, link}`; Pushover's are `{errors: [...], status: 0}`."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    if isinstance(data, dict):
        if isinstance(data.get("errors"), list):
            return redact(f"HTTP {resp.status_code}: " + "; ".join(map(str, data["errors"])))[:300]
        if isinstance(data.get("error"), str):
            code = f" ({data['code']})" if isinstance(data.get("code"), int) else ""
            return redact(f"HTTP {resp.status_code}{code}: {data['error']}")[:300]
    return redact(f"HTTP {resp.status_code}: {resp.text[:200]}")


NTFY_TOPIC = re.compile(r"^[-_A-Za-z0-9]{1,64}$")
NTFY_MESSAGE_BYTES = 4096  # longer messages become attachments
NTFY_TITLE_LIMIT = 250  # ntfy rejects titles over 1 KB


@register
class NtfyNotifier(PushNotifier):
    """conf: server (default https://ntfy.sh), topic, token (optional), priority (1-5, default 3),
    alert_priority (default 4), tags, languages."""

    type = "ntfy"

    def retryable(self, status: int) -> bool:
        # 429 (rate limit) and 503 (overloaded) mean "not accepted"; after other 5xx the server
        # may already have fanned the message out, and a retry would push it twice
        return status in (429, 503)

    async def send(self, briefing: Briefing) -> DeliveryResult:
        title, message, url = summary(briefing, self.ctx.cfg.site.base_url)
        payload = {"title": title, "message": message, "tags": self.conf.get("tags", ["newspaper"])}
        if url:
            payload["click"] = url
        return await self._publish(payload, int(self.conf.get("priority", 3)), "briefing")

    async def alert(self, day: date, text: str, error: str = "") -> DeliveryResult:
        words = TEXT.get(self.languages[0], TEXT["en"])
        payload = {"title": words["alert"], "message": to_plain_text(text), "tags": ["warning"]}
        return await self._publish(payload, int(self.conf.get("alert_priority", 4)), "alert")

    async def _publish(self, payload: dict[str, Any], priority: int, what: str) -> DeliveryResult:
        server = (self.conf.get("server") or "https://ntfy.sh").rstrip("/")
        topic = require(self.conf.get("topic"), "ntfy topic")
        token = self.conf.get("token") or ""
        if not safe_for_token(server):  # the token and the topic both work as credentials
            return DeliveryResult(
                self.type,
                False,
                "server must be an https URL (plain http only for localhost or private hosts)",
            )
        if not NTFY_TOPIC.match(topic):
            return DeliveryResult(self.type, False, "topic must be 1-64 of [-_A-Za-z0-9]")
        if token:
            token = require(token, "ntfy token")  # an unset ${VAR} is a mistake, not "no auth"
        body = {
            "topic": topic,
            **payload,
            "title": clip(payload["title"], NTFY_TITLE_LIMIT),
            "message": clip_bytes(payload["message"], NTFY_MESSAGE_BYTES),
            "priority": min(max(priority, 1), 5),
        }
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        err = await self.post(server + "/", [token, topic], json=body, headers=headers)
        return self.result(err, f"{what} pushed")


PUSHOVER_API = "https://api.pushover.net/1/messages.json"
PUSHOVER_KEY = re.compile(r"^[A-Za-z0-9]{30}$")
PUSHOVER_MESSAGE_LIMIT = 1024
PUSHOVER_TITLE_LIMIT = 250
PUSHOVER_URL_LIMIT = 512
PUSHOVER_URL_TITLE_LIMIT = 100


@register
class PushoverNotifier(PushNotifier):
    """conf: token (app API token), user (user or group key), device, sound, priority (-2..1,
    default 0), alert_priority (default 1), languages."""

    type = "pushover"
    min_delay = 5.0  # Pushover: retry 5xx no sooner than 5 seconds later

    def retryable(self, status: int) -> bool:
        # Pushover's API asks clients to repeat on 5xx; its 429 means the monthly quota is used up
        return status >= 500

    async def send(self, briefing: Briefing) -> DeliveryResult:
        title, message, url = summary(briefing, self.ctx.cfg.site.base_url)
        fields = {"title": title, "message": message}
        if url and len(url) <= PUSHOVER_URL_LIMIT:
            words = TEXT.get(briefing.lang, TEXT["en"])
            fields |= {"url": url, "url_title": clip(words["open"], PUSHOVER_URL_TITLE_LIMIT)}
        return await self._push(fields, int(self.conf.get("priority", 0)), "briefing")

    async def alert(self, day: date, text: str, error: str = "") -> DeliveryResult:
        words = TEXT.get(self.languages[0], TEXT["en"])
        fields = {"title": words["alert"], "message": to_plain_text(text)}
        return await self._push(fields, int(self.conf.get("alert_priority", 1)), "alert")

    async def _push(self, fields: dict[str, str], priority: int, what: str) -> DeliveryResult:
        token = require(self.conf.get("token"), "pushover token")
        user = require(self.conf.get("user"), "pushover user")
        if not PUSHOVER_KEY.match(token) or not PUSHOVER_KEY.match(user):
            # Pushover blocks IPs that keep sending bad requests: catch typos before sending
            return DeliveryResult(self.type, False, "token and user must be 30 of [A-Za-z0-9]")
        data = {
            "token": token,
            "user": user,
            **fields,
            "title": clip(fields["title"], PUSHOVER_TITLE_LIMIT),
            "message": clip(fields["message"], PUSHOVER_MESSAGE_LIMIT),
            # 2 (emergency) needs retry/expire receipts; Herald stops at 1 (high)
            "priority": str(min(max(priority, -2), 1)),
        }
        for key in ("device", "sound"):
            if self.conf.get(key):
                data[key] = str(self.conf[key])
        err = await self.post(PUSHOVER_API, [token, user], data=data)
        return self.result(err, f"{what} pushed")
