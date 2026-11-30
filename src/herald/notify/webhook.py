"""Generic agent webhook: versioned `herald.event/v1` envelopes any agent platform can consume.

Contract: docs/schemas/herald-event-v1.json. Auth per target (HMAC signature, bearer token,
static headers), payload shaping (`format` or a `template`) and retries on 5xx/429/network.
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import math
import re
import time
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime
from typing import Any

import httpx

from ..http import redact
from . import Briefing, DeliveryResult, Notifier, register
from .markup import to_plain_text

SPEC = "herald.event/v1"
EVENTS = ("briefing.published", "run.failed")
FORMATS = ("full", "markdown", "text")
TEMPLATE_VARS = ("date", "language", "title", "markdown", "text", "url", "count")
SIGNATURE_HEADER = "X-Herald-Signature"
MAX_RETRIES = 3
BACKOFF_S = 2.0
MAX_RETRY_AFTER_S = 60.0
DEFAULT_TIMEOUT_S = 10.0

_UNRESOLVED = re.compile(r"\$\{[^}]*\}")
_TEMPLATE_VAR = re.compile(r"\$(" + "|".join(TEMPLATE_VARS) + r")(?![A-Za-z0-9_])")


def event_id(key: str, event_type: str, lang: str) -> str:
    """Stable id: the same (day or run, type, language) always yields the same id."""
    return "evt_" + hashlib.sha256(f"{key}|{event_type}|{lang}".encode()).hexdigest()[:32]


def envelope(event_type: str, eid: str, data: dict[str, Any]) -> dict[str, Any]:
    now = datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {"spec": SPEC, "id": eid, "type": event_type, "created_at": now, "data": data}


def sign(secret: str, body: bytes, ts: int | None = None) -> str:
    """`t=<unix ts>,v1=<hex HMAC-SHA256 of "<ts>." + body>`."""
    t = str(int(time.time()) if ts is None else ts)
    sig = hmac.new(secret.encode(), t.encode() + b"." + body, hashlib.sha256).hexdigest()
    return f"t={t},v1={sig}"


def verify(
    secret: str, header: str, body: bytes, tolerance_s: int = 300, now: float | None = None
) -> bool:
    """Check an X-Herald-Signature header; rejects timestamps older than `tolerance_s`."""
    try:
        parts = dict(p.strip().split("=", 1) for p in header.split(","))
        ts, sig = int(parts["t"]), parts["v1"]
    except (ValueError, KeyError):
        return False
    if abs((time.time() if now is None else now) - ts) > tolerance_s:
        return False
    expected = sign(secret, body, ts).split("v1=", 1)[1]
    return hmac.compare_digest(
        expected.encode(), sig.encode("utf-8", "replace")
    )  # bytes: non-ASCII safe


def briefing_data(b: Briefing, profiles: dict, url: str | None) -> dict[str, Any]:
    sections: dict[str, list[dict[str, Any]]] = {}
    for brief in b.briefs:
        if b.lang not in brief.text:
            continue
        sections.setdefault(brief.profile, []).append(
            {
                "score": brief.score,
                **brief.text[b.lang].model_dump(),
                "sources": [s.model_dump() for s in brief.sources],
            }
        )
    return {
        "date": b.day.isoformat(),
        "language": b.lang,
        "title": b.title,
        "url": url,
        "markdown": b.markdown,
        "story_count": sum(len(s) for s in sections.values()),
        "sections": [
            {
                "profile": pid,
                "name": profiles[pid].name(b.lang) if pid in profiles else pid,
                "stories": stories,
            }
            for pid, stories in sections.items()
        ],
    }


def _retry_after(resp: httpx.Response) -> float | None:
    value = resp.headers.get("Retry-After")
    if not value:
        return None
    try:
        seconds = float(value)
    except ValueError:
        try:
            seconds = (parsedate_to_datetime(value) - datetime.now(UTC)).total_seconds()
        except (TypeError, ValueError):
            return None
    if not math.isfinite(seconds):  # "nan"/"inf" parse as floats
        return None
    return min(max(seconds, 0.0), MAX_RETRY_AFTER_S)


@register
class WebhookNotifier(Notifier):
    """conf: url, auth {type: hmac|bearer, secret|token}, headers, events, format, template,
    timeout_s, name. Legacy `secret` means HMAC auth."""

    type = "webhook"

    def __init__(self, conf: dict[str, Any], ctx) -> None:
        super().__init__(conf, ctx)
        self.sleep = asyncio.sleep  # injectable for tests

    @property
    def name(self) -> str:
        return f"webhook:{self.conf['name']}" if self.conf.get("name") else self.type

    @property
    def events(self) -> list[str]:
        return self.conf.get("events") or list(EVENTS)

    @property
    def wants_alerts(self) -> bool:
        return bool(self.conf.get("alerts", True)) and "run.failed" in self.events

    async def send(self, briefing: Briefing) -> DeliveryResult:
        if "briefing.published" not in self.events:
            return DeliveryResult(self.name, True, "skipped: briefing.published not in events")
        base = self.ctx.cfg.site.base_url
        url = f"{base.rstrip('/')}/{briefing.day}.{briefing.lang}.html" if base else None
        data = briefing_data(briefing, self.ctx.profiles, url)
        variables = {
            "date": data["date"],
            "language": briefing.lang,
            "title": briefing.title,
            "markdown": briefing.markdown,
            "text": to_plain_text(briefing.markdown),
            "url": url or "",
            "count": str(data["story_count"]),
        }
        eid = event_id(data["date"], "briefing.published", briefing.lang)
        return await self._deliver("briefing.published", eid, data, variables)

    async def alert(self, day: date, text: str, error: str = "") -> DeliveryResult:
        lang = self.languages[0]
        run_id = self.ctx.stats.run_id
        data = {
            "date": day.isoformat(),
            "language": lang,
            "run_id": run_id,
            "error": redact(error or text)[:500],
        }
        variables = {
            "date": data["date"],
            "language": lang,
            "title": f"Herald: the {day} briefing failed",
            "markdown": text,
            "text": to_plain_text(text),
            "url": "",
            "count": "0",
        }
        return await self._deliver(
            "run.failed", event_id(run_id, "run.failed", lang), data, variables
        )

    async def _deliver(
        self, event_type: str, eid: str, data: dict[str, Any], variables: dict[str, str]
    ) -> DeliveryResult:
        try:
            url = self._resolved(self.conf.get("url"), "url")
            headers, secret = self._auth()
            body = self._body(event_type, eid, data, variables)
        except ValueError as e:
            return DeliveryResult(self.name, False, str(e))
        headers = {
            "Content-Type": "application/json",
            "X-Herald-Event": event_type,
            "X-Herald-Event-Id": eid,
            **headers,
        }
        return await self._post(url, body, headers, secret, eid)

    def _resolved(self, value: Any, what: str) -> str:
        if not value or not isinstance(value, str):
            raise ValueError(f"webhook {what} missing")
        if "${" in value:
            names = ", ".join(_UNRESOLVED.findall(value)) or value
            raise ValueError(f"webhook {what} not resolved: {names}; refusing to send")
        return value

    def _auth(self) -> tuple[dict[str, str], str | None]:
        """Static headers plus auth headers; the HMAC secret is returned to sign each attempt."""
        headers = {
            str(k): self._resolved(str(v), f"header {k}")
            for k, v in (self.conf.get("headers") or {}).items()
        }
        auth = self.conf.get("auth")
        if auth is None and self.conf.get("secret"):
            auth = {"type": "hmac", "secret": self.conf["secret"]}  # legacy config
        if not auth:
            return headers, None
        kind = auth.get("type")
        if kind == "hmac":
            return headers, self._resolved(auth.get("secret"), "auth.secret")
        if kind == "bearer":
            headers["Authorization"] = f"Bearer {self._resolved(auth.get('token'), 'auth.token')}"
            return headers, None
        raise ValueError(f"webhook auth.type must be hmac or bearer (got {kind!r})")

    def _body(
        self, event_type: str, eid: str, data: dict[str, Any], variables: dict[str, str]
    ) -> bytes:
        template = self.conf.get("template")
        if template is not None:
            # `${VAR}` belongs to config interpolation: still there means a missing variable.
            # Only the fixed `$name` set is substituted, so any other `$` (for example inside
            # an interpolated env value) stays literal. Values are JSON-escaped, so
            # `{"text": "$text"}` stays valid JSON.
            template = self._resolved(template, "template")
            escaped = {k: json.dumps(v, ensure_ascii=False)[1:-1] for k, v in variables.items()}
            out = _TEMPLATE_VAR.sub(lambda m: escaped[m.group(1)], template)
            try:
                json.loads(out)
            except json.JSONDecodeError as e:
                raise ValueError(
                    f"webhook template output is not valid JSON: {e.msg} at char {e.pos}"
                ) from None
            return out.encode()
        fmt = self.conf.get("format", "full")
        if fmt == "full":
            payload: dict[str, Any] = envelope(event_type, eid, data)
        elif fmt in ("markdown", "text"):
            payload = {"id": eid, "type": event_type, "title": variables["title"]}
            payload[fmt] = variables[fmt]
        else:
            raise ValueError(f"webhook format must be one of {', '.join(FORMATS)} (got {fmt!r})")
        return json.dumps(payload, ensure_ascii=False).encode()

    def _scrub(self, text: str) -> str:
        text = redact(text)
        auth = self.conf.get("auth") or {}
        static = [str(v) for v in (self.conf.get("headers") or {}).values()]
        for secret in (auth.get("secret"), auth.get("token"), self.conf.get("secret"), *static):
            if secret:
                text = text.replace(secret, "***")
        return text

    async def _post(
        self, url: str, body: bytes, headers: dict[str, str], secret: str | None, eid: str
    ) -> DeliveryResult:
        timeout = float(self.conf.get("timeout_s", DEFAULT_TIMEOUT_S))
        client = self.ctx.fetcher.client
        last = ""
        for attempt in range(MAX_RETRIES + 1):
            if secret:  # fresh timestamp per attempt
                headers[SIGNATURE_HEADER] = sign(secret, body)
            wait: float | None = None
            try:
                # never follow redirects: a 301/302 would turn into a GET elsewhere, carrying
                # the signature and custom headers; a 3xx counts as a failed delivery
                resp = await client.post(
                    url, content=body, headers=headers, timeout=timeout, follow_redirects=False
                )
            except httpx.TransportError as e:  # connect errors and timeouts
                last = f"{type(e).__name__}: {e}"
            else:
                if resp.status_code < 300:
                    tries = f" after {attempt + 1} attempts" if attempt else ""
                    return DeliveryResult(self.name, True, f"delivered {eid}{tries}")
                last = f"HTTP {resp.status_code}: {resp.text[:200]}"
                if resp.status_code != 429 and resp.status_code < 500:
                    return DeliveryResult(self.name, False, self._scrub(last))
                wait = _retry_after(resp)
            if attempt < MAX_RETRIES:
                await self.sleep(wait if wait is not None else BACKOFF_S * 2**attempt)
        detail = f"{last} (gave up after {MAX_RETRIES + 1} attempts)"
        return DeliveryResult(self.name, False, self._scrub(detail))
