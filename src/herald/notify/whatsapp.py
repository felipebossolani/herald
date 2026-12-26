"""WhatsApp delivery through the official WhatsApp Business Cloud API (Meta Graph API).

Business-initiated messages outside the 24-hour customer service window must be an approved
template, so the default mode sends a short template (date, story count, top 3 headlines and,
opt-in, a link button to the briefing's page). `mode: "text"` sends the full briefing as plain
text messages, which Meta only accepts while the recipient's 24-hour window is open.
"""

from __future__ import annotations

import asyncio
import re
from datetime import date
from typing import Any

import httpx

from ..config import require
from ..http import redact
from . import Briefing, DeliveryResult, Notifier, register
from .markup import chunk, to_whatsapp

API = "https://graph.facebook.com/{version}/{phone_number_id}/messages"
DEFAULT_VERSION = "v27.0"
TEXT_LIMIT = 4000  # Meta's text.body max is 4096
TITLE_LIMIT = 180  # keeps 5 parameters plus the template text under the 1024-char body limit
ALERT_LIMIT = 500
TEMPLATE_LANGUAGES = {
    "pt-BR": "pt_BR", "en": "en_US", "es": "es", "fr": "fr", "it": "it", "de": "de",
    "nl": "nl", "pl": "pl", "tr": "tr", "id": "id", "ja": "ja", "ko": "ko",
}  # fmt: skip
E164 = re.compile(r"^\+[1-9]\d{7,14}$")
MAX_ATTEMPTS = 3
RETRY_AFTER_CAP_S = 30.0
# Meta codes documented as transient (retry with backoff), whatever the HTTP status:
# 2 temporary API error, 4 app rate limit, 80007 account rate limit, 130429 throughput,
# 131000 unknown error, 131016 service unavailable, 131056 pair rate limit, 133004 server down.
RETRYABLE_CODES = {2, 4, 80007, 130429, 131000, 131016, 131056, 133004}

# Meta error code -> what the operator should know (Cloud API error codes reference).
ERROR_HINTS = {
    0: "authentication failed: check WHATSAPP_TOKEN",
    2: "temporary Graph API error",
    4: "app rate limit reached",
    190: "access token expired or invalid: generate a System User token (WHATSAPP_TOKEN)",
    100: "invalid parameter: check phone_number_id, template and language",
    80007: "WhatsApp Business Account rate limit reached",
    130429: "rate limit: Cloud API throughput reached",
    131000: "unknown error at Meta",
    131016: "Meta service temporarily unavailable",
    131026: "undeliverable: recipient is not on WhatsApp, uses an old app or has not accepted the terms",
    131030: "recipient not in the allowed list of the test number",
    131047: "re-engagement required: more than 24h since the recipient last wrote; use a template",
    131056: "too many messages to this recipient in a short time",
    132000: "template parameter count mismatch: check the template's variables and URL button",
    132001: "template does not exist in this language or is not approved",
    132012: "template parameter format mismatch",
    132018: "template parameter validation error",
    133004: "Meta server temporarily unavailable",
    133010: "sender phone number not registered on the Cloud API",
}


def mask(number: str) -> str:
    """Keep phone numbers out of logs and run reports."""
    return f"{number[:3]}…{number[-2:]}" if len(number) > 6 else "…"


def param(text: str, limit: int = TITLE_LIMIT) -> str:
    """Template parameters cannot hold newlines, tabs or more than 4 consecutive spaces."""
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text or "—"


def body(values: list[str], limit: int = TITLE_LIMIT) -> dict[str, Any]:
    return {
        "type": "body",
        "parameters": [{"type": "text", "text": param(v, limit)} for v in values],
    }


@register
class WhatsAppNotifier(Notifier):
    """conf: phone_number_id, access_token, recipients (E.164), mode (template | text),
    template, template_languages, url_button, alert_template, api_version, languages."""

    type = "whatsapp"
    sleep = staticmethod(asyncio.sleep)

    async def send(self, briefing: Briefing) -> DeliveryResult:
        mode = self.conf.get("mode", "template")
        if mode == "template":
            if self.conf.get("url_button", False) and not self.ctx.cfg.site.base_url:
                return DeliveryResult(self.type, False, "url_button needs site.base_url")
            return await self._deliver([self.template(briefing)], mode)
        if mode == "text":
            return await self._deliver(self.texts(briefing.markdown), mode)
        return DeliveryResult(self.type, False, f"unknown mode: {mode}")

    async def alert(self, day: date, text: str, error: str = "") -> DeliveryResult:
        """A free-form text fails outside the 24h window (131047); `alert_template` avoids it."""
        from ..pipeline.render import long_date

        name = self.conf.get("alert_template")
        if not name:
            return await self._deliver(self.texts(text), "alert text")
        lang = self.languages[0]
        msg = self._template_message(name, lang, [body([long_date(day, lang), text], ALERT_LIMIT)])
        return await self._deliver([msg], "alert template")

    def texts(self, markdown: str) -> list[dict[str, Any]]:
        return [
            {"type": "text", "text": {"body": p, "preview_url": False}}
            for p in chunk(to_whatsapp(markdown), TEXT_LIMIT)
        ]

    def template(self, briefing: Briefing) -> dict[str, Any]:
        from ..pipeline.render import long_date

        lang = briefing.lang
        name = require(self.conf.get("template"), "whatsapp template")
        stories = sorted(
            (b for b in briefing.briefs if lang in b.text), key=lambda b: b.score or 0, reverse=True
        )
        titles = [b.text[lang].headline for b in stories[:3]]
        titles += ["—"] * (3 - len(titles))
        when = long_date(briefing.day, lang)
        if briefing.edition:
            when += f" · {briefing.edition}"
        components = [body([when, str(len(stories)), *titles])]
        if self.conf.get("url_button", False):
            # the template's dynamic URL button is "<site.base_url without trailing />/{{1}}";
            # Meta appends this suffix to it
            components.append(
                {
                    "type": "button",
                    "sub_type": "url",
                    "index": "0",
                    "parameters": [{"type": "text", "text": f"{briefing.page}.html"}],
                }
            )
        return self._template_message(name, lang, components)

    def _template_message(self, name: str, lang: str, components: list) -> dict[str, Any]:
        codes = {**TEMPLATE_LANGUAGES, **(self.conf.get("template_languages") or {})}
        return {
            "type": "template",
            "template": {
                "name": name,
                "language": {"code": codes.get(lang, lang.replace("-", "_"))},
                "components": components,
            },
        }

    async def _deliver(self, messages: list[dict[str, Any]], mode: str) -> DeliveryResult:
        token = require(self.conf.get("access_token"), "whatsapp access_token")
        phone_id = require(str(self.conf.get("phone_number_id") or ""), "whatsapp phone_number_id")
        recipients = [str(r).strip() for r in self.conf.get("recipients") or []]
        if not recipients:
            return DeliveryResult(self.type, False, "no recipients")
        bad = [mask(r) for r in recipients if not E164.match(r)]
        if bad:
            return DeliveryResult(self.type, False, f"recipients must be E.164 (+5511...): {bad}")
        url = API.format(
            version=self.conf.get("api_version") or DEFAULT_VERSION, phone_number_id=phone_id
        )
        errors = []
        for to in recipients:
            for n, msg in enumerate(messages, 1):
                payload = {
                    "messaging_product": "whatsapp",
                    "recipient_type": "individual",
                    "to": to,
                    **msg,
                }
                err = await self._post(url, token, payload)
                if err:
                    part = f" part {n}/{len(messages)}" if len(messages) > 1 else ""
                    errors.append(f"{mask(to)}{part}: {err}")
                    break
        if errors:
            sent = len(recipients) - len(errors)
            detail = f"{sent}/{len(recipients)} delivered; " + "; ".join(errors)
            return DeliveryResult(self.type, False, detail.replace(token, "***")[:500])
        return DeliveryResult(
            self.type, True, f"{mode}: {len(messages)} message(s) to {len(recipients)} recipient(s)"
        )

    async def _post(self, url: str, token: str, payload: dict) -> str | None:
        """POST with bounded retries on 429, 5xx, transient Meta codes and connect errors.

        A timeout or broken connection after the request was sent is not retried: Meta may
        already have accepted the message, and a retry would deliver it twice.
        """
        headers = {"Authorization": f"Bearer {token}"}
        err = "not sent"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            delay = float(2 ** (attempt - 1))
            try:
                resp = await self.ctx.http.client.post(
                    url, json=payload, headers=headers, follow_redirects=False
                )
            except (httpx.ConnectError, httpx.ConnectTimeout) as e:
                err = redact(f"{type(e).__name__}: {e}")
            except httpx.HTTPError as e:
                return redact(f"{type(e).__name__}: {e} (not retried: may have been delivered)")
            else:
                if resp.status_code == 200:
                    return None
                code, err = describe(resp)
                transient = resp.status_code == 429 or resp.status_code >= 500
                if not transient and code not in RETRYABLE_CODES:
                    return err  # 3xx and other 4xx: retrying will not help
                retry_after = resp.headers.get("retry-after", "")
                if retry_after.isdigit():
                    delay = min(float(retry_after), RETRY_AFTER_CAP_S)
            if attempt < MAX_ATTEMPTS:
                await self.sleep(delay)
        return f"{err} (gave up after {MAX_ATTEMPTS} attempts)"


def describe(resp: httpx.Response) -> tuple[int | None, str]:
    """Turn a Graph API error body into `HTTP 400 (#131047) hint: Meta's details`."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    error = data.get("error") if isinstance(data, dict) else None
    if not isinstance(error, dict) or not isinstance(error.get("code"), int):
        return None, redact(f"HTTP {resp.status_code}: {resp.text[:200]}")
    code = error["code"]
    error_data = error.get("error_data")
    details = error_data.get("details") if isinstance(error_data, dict) else None
    details = details or error.get("message", "")
    hint = ERROR_HINTS.get(code, "Graph API error")
    return code, redact(f"HTTP {resp.status_code} (#{code}) {hint}: {details}"[:300])
