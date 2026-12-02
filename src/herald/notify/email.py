"""Email delivery to opted-in subscribers, over SMTP or the Resend API.

Both transports send the same message, built once by `EmailNotifier.build`: the branded HTML
(`email_html.py`), a plain-text alternative, a per-recipient unsubscribe link and the
List-Unsubscribe headers (one-click, RFC 8058, when an HTTPS endpoint is configured).

LGPD: only subscribers with status 'active' (confirmed opt-in) receive the briefing. A permanent
failure (an SMTP 5xx recipient refusal, or Resend rejecting the address) marks the subscriber
'bounced', so it is not mailed again. See docs/privacy.md.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import secrets
import smtplib
import ssl
from collections.abc import Callable
from email import policy
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr
from typing import Any

import httpx

from ..config import DEFAULT_USER_AGENT, require
from ..http import redact
from ..i18n import EMAIL_CONFIRM, EMAIL_FOOTER, pick
from . import Briefing, DeliveryResult, Notifier, register
from .email_html import to_email_html
from .markup import to_plain_text, truncate_markdown

RESEND_API = "https://api.resend.com/emails"
MAX_ATTEMPTS = 3
RETRY_AFTER_CAP_S = 30.0
# Resend errors that no retry fixes and that hit every recipient alike: stop the run.
RESEND_FATAL = {"daily_quota_exceeded", "monthly_quota_exceeded"}

OK, BOUNCED, FAILED, FATAL = "ok", "bounced", "failed", "fatal"
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_ENHANCED = re.compile(rb"\b([245]\.\d{1,3}\.\d{1,3})\b")
SMTP_AUTH_CODES = {530, 535}  # authentication required / failed: the sender's problem
# Headers fold only past RFC 5322's 998-character line limit. At the default 78, the email
# package turns a List-Unsubscribe URL that does not fit on a line into RFC 2047 encoded-words,
# which RFC 2369 parsers (the mailbox providers' unsubscribe buttons) do not decode.
HEADER_POLICY = policy.default.clone(max_line_length=998)
# Gmail clips a message whose HTML is over 102 KB; keep a margin under it
HTML_BUDGET_BYTES = 100_000


def smtp_settings(conf: dict) -> tuple[str, int, tuple[str, str] | None]:
    """(host, port, login or None), resolved: the checks a delivery and a preview share.

    No login when `username` is empty (`${SMTP_USER:-}` with SMTP_USER unset): a relay or a
    local server without authentication."""
    host = require(conf.get("smtp_host"), "email smtp_host")
    try:
        port = int(conf.get("smtp_port", 587))
    except (TypeError, ValueError):
        raise ValueError(
            f"email smtp_port must be a number (got {conf.get('smtp_port')!r})"
        ) from None
    if not conf.get("username"):
        return host, port, None
    login = (
        require(conf["username"], "email username"),
        require(conf.get("password"), "email password"),
    )
    return host, port, login


def smtp_factory(conf: dict) -> smtplib.SMTP:
    host, port, login = smtp_settings(conf)
    if conf.get("ssl") or port == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(
            host, port, context=ssl.create_default_context(), timeout=30
        )
    else:
        server = smtplib.SMTP(host, port, timeout=30)
        if conf.get("starttls", True):
            server.starttls(context=ssl.create_default_context())
    if login:
        server.login(*login)
    return server


def link(base: str | None, action: str, token: str, fallback_mailto: str) -> str:
    if base and "${" not in base:
        sep = "&" if "?" in base else "?"
        return f"{base}{sep}action={action}&token={token}"
    return f"mailto:{fallback_mailto}?subject={action}%20{token}"


def _set(value: Any) -> str | None:
    """A config string that is present and not an unresolved `${VAR}`."""
    return value if isinstance(value, str) and value and "${" not in value else None


def mask_emails(text: str) -> str:
    """Subscriber addresses never reach logs, alerts or run reports."""
    return _EMAIL.sub("<address>", text)


def smtp_status(code: int, reply: bytes | str) -> tuple[str, bool]:
    """`("SMTP 550 5.1.1", permanent recipient failure?)`; the reply text itself is dropped.

    5.7.x (policy, relay, authentication) and 530/535 blame the sender, never the address.
    """
    raw = reply.encode(errors="replace") if isinstance(reply, str) else bytes(reply or b"")
    m = _ENHANCED.search(raw)
    enhanced = m.group(1).decode() if m else ""
    bounce = 500 <= code < 600 and code not in SMTP_AUTH_CODES and not enhanced.startswith("5.7.")
    return f"SMTP {code} {enhanced}".strip(), bounce


def resend_payload(msg: EmailMessage) -> dict[str, Any]:
    """The Resend request body for a message built by `EmailNotifier.build`."""
    payload: dict[str, Any] = {
        "from": msg["From"],
        "to": [msg["To"]],
        "subject": msg["Subject"],
        "text": msg.get_body(("plain",)).get_content(),
    }
    html = msg.get_body(("html",))
    if html is not None:
        payload["html"] = html.get_content()
    headers = {h: str(msg[h]) for h in ("List-Unsubscribe", "List-Unsubscribe-Post") if msg[h]}
    if headers:
        payload["headers"] = headers
    return payload


def idempotency_key(payload: dict[str, Any], nonce: str = "") -> str:
    """Same message, same key: a retry (or a re-run with identical content) is not sent twice
    within Resend's 24-hour idempotency window. A `nonce` makes each send distinct."""
    digest = hashlib.sha256((repr(sorted(payload.items())) + nonce).encode()).hexdigest()
    return f"herald-{digest}"


def describe_resend(resp: httpx.Response) -> tuple[str, str]:
    """`(error name, "HTTP 422 validation_error: message")` from a Resend error body."""
    try:
        data = resp.json()
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("name"), str):
        return "", redact(f"HTTP {resp.status_code}: {resp.text[:200]}")
    name, message = data["name"], str(data.get("message", ""))
    return name, redact(f"HTTP {resp.status_code} {name}: {message}"[:300])


def invalid_recipient(resp: httpx.Response, name: str) -> bool:
    """Resend rejects a malformed or undeliverable `to` address with a validation error."""
    if resp.status_code not in (400, 422) or name not in ("validation_error", "invalid_to_address"):
        return False
    try:
        message = str(resp.json().get("message", "")).lower()
    except (ValueError, AttributeError):
        return False
    return "`to`" in message or " to field" in message or "recipient" in message


@register
class EmailNotifier(Notifier):
    """conf: transport (smtp | resend), from, unsubscribe_base_url, privacy_url, logo_url,
    languages; smtp: smtp_host, smtp_port, starttls|ssl, username, password; resend: api_key."""

    type = "email"
    connect: Callable[[dict], smtplib.SMTP] = staticmethod(smtp_factory)
    sleep = staticmethod(asyncio.sleep)
    # only for `send_confirmation`, which runs from the CLI without a pipeline context
    http_client: Callable[[str], httpx.AsyncClient] = staticmethod(
        lambda ua: httpx.AsyncClient(timeout=30, headers={"User-Agent": ua})
    )

    @property
    def transport(self) -> str:
        return self.conf.get("transport", "smtp")

    def logos(self) -> tuple[str | None, str | None]:
        """A hosted PNG (Gmail strips SVG): `logo_url`, else the copy the static site publishes
        next to the briefings; without either the template uses a text wordmark."""
        from ..site import EMAIL_LOGOS

        url = _set(self.conf.get("logo_url"))
        if url:
            return url, None
        site = self.ctx.cfg.site if self.ctx else None
        if site and site.enabled and _set(site.base_url):
            base = site.base_url.rstrip("/")  # type: ignore[union-attr]
            return f"{base}/{EMAIL_LOGOS[0]}", f"{base}/{EMAIL_LOGOS[1]}"
        return None, None

    def build(self, briefing: Briefing, to: str, token: str) -> EmailMessage:
        from ..pipeline.render import long_date

        sender = require(self.conf.get("from"), "email from")
        sender_addr = parseaddr(sender)[1]
        unsub = link(self.conf.get("unsubscribe_base_url"), "unsubscribe", token, sender_addr)
        privacy = _set(self.conf.get("privacy_url")) or unsub
        footer = pick(EMAIL_FOOTER, briefing.lang).format(unsub=unsub, privacy=privacy)
        msg = EmailMessage()
        msg["Subject"] = briefing.title
        msg["From"] = sender
        msg["To"] = to
        msg["Message-ID"] = make_msgid(domain=sender_addr.split("@")[-1] or None)
        msg["List-Unsubscribe"] = f"<{unsub}>" + (
            f", <mailto:{sender_addr}?subject=unsubscribe%20{token}>"
            if unsub.startswith("http")
            else ""
        )
        if unsub.startswith("https:"):  # RFC 8058 requires HTTPS for one-click
            msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        plain_footer = footer.split("<a")[0].strip() + f"\n{unsub}"
        msg.set_content(f"{to_plain_text(briefing.markdown)}\n\n--\n{plain_footer}\n")
        logo, logo_dark = self.logos()

        def render(markdown: str) -> str:
            return to_email_html(
                markdown,
                footer,
                lang=briefing.lang,
                title=briefing.title,
                kicker=long_date(briefing.day, briefing.lang),
                logo_url=logo,
                logo_dark_url=logo_dark,
            )

        msg.add_alternative(self.fit(briefing, render), subtype="html")
        # set last: the parts above were already encoded under the default policy (76-character
        # quoted-printable or base64 lines); from here on it only changes how headers fold
        msg.policy = HEADER_POLICY
        return msg

    def fit(self, briefing: Briefing, render: Callable[[str], str]) -> str:
        """The HTML, cut to whole sections when over Gmail's clip limit: past it Gmail hides the
        rest of the message, footer and unsubscribe link included. The cut ends with a note and,
        when the static site is on, a link to the full briefing page. The text part is whole."""
        html = render(briefing.markdown)
        size = len(html.encode())
        if size <= HTML_BUDGET_BYTES:
            return html
        site = self.ctx.cfg.site if self.ctx else None
        base = _set(site.base_url) if site and site.enabled else None
        url = f"{base.rstrip('/')}/{briefing.day}.{briefing.lang}.html" if base else None
        # the HTML grows roughly in step with the Markdown: start there, shrink until it fits
        budget = len(briefing.markdown.encode()) * HTML_BUDGET_BYTES // size
        while (cut := truncate_markdown(briefing.markdown, briefing.lang, url, budget)) is not None:
            html = render(cut)
            if len(html.encode()) <= HTML_BUDGET_BYTES:
                break
            budget = budget * 9 // 10
        return html

    def check(self) -> None:
        """Raise on a setting the transport needs that is missing or an unresolved `${VAR}`.
        Runs before the subscribers are read, so a preview catches what a send would hit."""
        require(self.conf.get("from"), "email from")
        if self.transport == "resend":
            require(self.conf.get("api_key"), "email api_key")
        else:
            smtp_settings(self.conf)

    async def send(self, briefing: Briefing) -> DeliveryResult:
        if self.transport not in ("smtp", "resend"):
            return DeliveryResult(self.type, False, f"unknown transport: {self.transport}")
        self.check()
        recipients = self.ctx.store.active_subscribers(briefing.lang)
        if not recipients:
            lang, herald = briefing.lang, os.environ.get("HERALD_COMMAND") or "herald"
            # one address gets one language: adding an existing one again switches it
            hint = f"{herald} subscribers add <address> --lang {lang} --confirmed"
            detail = f"no active {lang} subscribers ({hint}; an address gets one language)"
            return DeliveryResult(self.type, True, detail, 0)
        messages = [self.build(briefing, email, token) for email, token in recipients]
        if self.transport == "resend":
            outcomes = await self._resend_all(messages, self.ctx.http.client)
        else:
            outcomes = await asyncio.to_thread(self._smtp_all, messages)
        return self._report(outcomes)

    def _report(self, outcomes: list[tuple[str, str, str]]) -> DeliveryResult:
        """outcomes: (address, OK | BOUNCED | FAILED | FATAL, error detail)."""
        sent = sum(1 for _, o, _ in outcomes if o == OK)
        bounced = [a for a, o, _ in outcomes if o == BOUNCED]
        errors = [d for _, o, d in outcomes if o in (FAILED, FATAL)]
        parts = [f"{sent} emails"]
        ok = not errors
        if bounced and not sent:
            # nothing delivered at all points at the sender (relay, domain), not the list
            parts.append(f"{len(bounced)} refused; nobody marked inactive, check the sender")
            errors.append(next(d for _, o, d in outcomes if o == BOUNCED))
            ok = False
        elif bounced:
            for address in bounced:
                self.ctx.store.mark_bounced(address)
            parts.append(f"{len(bounced)} bounced (marked inactive)")
        if errors:
            failed = sum(1 for _, o, _ in outcomes if o in (FAILED, FATAL))
            parts.append(f"{failed} failed: {errors[0]}")
        return DeliveryResult(self.type, ok, mask_emails(", ".join(parts))[:500], sent)

    # SMTP ------------------------------------------------------------------
    def _smtp_all(self, messages: list[EmailMessage]) -> list[tuple[str, str, str]]:
        server = self.connect(self.conf)
        out: list[tuple[str, str, str]] = []
        try:
            for i, m in enumerate(messages):
                to = str(m["To"])
                try:
                    try:
                        server.send_message(m)
                    except smtplib.SMTPServerDisconnected:
                        try:
                            server = self.connect(self.conf)  # reconnect once and retry
                        except OSError as e:
                            detail = f"reconnect failed: {type(e).__name__}"
                            out += [(str(r["To"]), FAILED, detail) for r in messages[i:]]
                            break
                        server.send_message(m)
                    out.append((to, OK, ""))
                except smtplib.SMTPRecipientsRefused as e:
                    code, reply = next(iter(e.recipients.values()), (0, b""))
                    status, bounce = smtp_status(code, reply)
                    out.append((to, BOUNCED if bounce else FAILED, status))
                except smtplib.SMTPResponseException as e:
                    out.append((to, FAILED, smtp_status(e.smtp_code, e.smtp_error)[0]))
                except OSError as e:  # other SMTP errors and broken sockets
                    out.append((to, FAILED, type(e).__name__))
        finally:
            try:
                server.quit()
            except OSError:
                pass
        return out

    # Resend ----------------------------------------------------------------
    async def _resend_all(
        self, messages: list[EmailMessage], client: httpx.AsyncClient
    ) -> list[tuple[str, str, str]]:
        out: list[tuple[str, str, str]] = []
        for i, m in enumerate(messages):
            outcome, detail = await self._resend_post(client, resend_payload(m))
            out.append((str(m["To"]), outcome, detail))
            if outcome == FATAL:  # bad key, unverified domain, quota: same for everyone
                out += [(str(r["To"]), FAILED, "not sent") for r in messages[i + 1 :]]
                break
        return out

    async def _resend_post(
        self, client: httpx.AsyncClient, payload: dict, nonce: str = ""
    ) -> tuple[str, str]:
        """POST /emails with bounded retries on 429, 5xx and network errors.

        The Idempotency-Key makes every retry safe, even after a timeout: Resend returns the
        first response instead of sending the email again.
        """
        api_key = require(self.conf.get("api_key"), "email api_key")
        ua = self.ctx.http.user_agent if self.ctx else DEFAULT_USER_AGENT
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Idempotency-Key": idempotency_key(payload, nonce),
            "User-Agent": ua,  # Resend rejects requests without one
        }
        err = "not sent"
        for attempt in range(1, MAX_ATTEMPTS + 1):
            delay = float(2 ** (attempt - 1))
            try:
                resp = await client.post(
                    RESEND_API, json=payload, headers=headers, follow_redirects=False
                )
            except httpx.HTTPError as e:
                err = redact(f"{type(e).__name__}: {e}")
            else:
                if resp.status_code == 200:
                    return OK, ""
                name, err = describe_resend(resp)
                err = err.replace(api_key, "***")
                if invalid_recipient(resp, name):
                    return BOUNCED, err
                if resp.status_code in (401, 403) or name in RESEND_FATAL:
                    return FATAL, err
                transient = (
                    resp.status_code == 429
                    or resp.status_code >= 500
                    or name == "concurrent_idempotent_requests"
                )
                if not transient:
                    return FAILED, err  # 3xx and other 4xx: retrying will not help
                retry_after = resp.headers.get("retry-after", "")
                if retry_after.isdigit():
                    delay = min(float(retry_after), RETRY_AFTER_CAP_S)
            if attempt < MAX_ATTEMPTS:
                await self.sleep(delay)
        return FAILED, f"{err} (gave up after {MAX_ATTEMPTS} attempts)"

    # double opt-in -----------------------------------------------------------
    def send_confirmation(self, email: str, token: str, lang: str) -> None:
        subject, body = pick(EMAIL_CONFIRM, lang)
        sender = require(self.conf.get("from"), "email from")
        url = link(self.conf.get("unsubscribe_base_url"), "confirm", token, parseaddr(sender)[1])
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = subject, sender, email
        msg.set_content(body.format(link=url))
        if self.transport == "resend":
            outcome, detail = asyncio.run(self._confirm_resend(msg))
            if outcome != OK:
                raise RuntimeError(f"confirmation email not sent: {detail}")
            return
        server = self.connect(self.conf)
        try:
            server.send_message(msg)
        finally:
            server.quit()

    async def _confirm_resend(self, msg: EmailMessage) -> tuple[str, str]:
        async with self.http_client(DEFAULT_USER_AGENT) as client:
            # a re-sent confirmation is a new email, not a retry: never deduplicate it
            return await self._resend_post(client, resend_payload(msg), secrets.token_hex(8))
