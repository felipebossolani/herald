"""Email delivery over SMTP to opted-in subscribers, with per-recipient unsubscribe links.

LGPD: only subscribers with status 'active' (confirmed opt-in) receive the briefing; every
message carries an unsubscribe link and List-Unsubscribe headers. See docs/privacy.md.
"""

from __future__ import annotations

import asyncio
import smtplib
import ssl
from collections.abc import Callable
from email.message import EmailMessage
from email.utils import make_msgid, parseaddr

from ..config import require
from . import Briefing, DeliveryResult, Notifier, register
from .markup import to_email_html

FOOTER = {
    "pt-BR": (
        "Você recebe o Herald porque confirmou sua inscrição. "
        '<a href="{unsub}">Cancelar inscrição</a> · <a href="{privacy}">Privacidade</a>'
    ),
    "en": (
        "You receive Herald because you confirmed your subscription. "
        '<a href="{unsub}">Unsubscribe</a> · <a href="{privacy}">Privacy</a>'
    ),
}
CONFIRM = {
    "pt-BR": (
        "Confirme sua inscrição no Herald",
        "Para receber o briefing diário do Herald, confirme sua inscrição:\n\n{link}\n\n"
        "Se você não pediu isso, ignore esta mensagem; nenhum dado será usado.",
    ),
    "en": (
        "Confirm your Herald subscription",
        "To receive the Herald daily briefing, confirm your subscription:\n\n{link}\n\n"
        "If you did not ask for this, ignore this message; your address will not be used.",
    ),
}


def smtp_factory(conf: dict) -> smtplib.SMTP:
    host = require(conf.get("smtp_host"), "email smtp_host")
    port = int(conf.get("smtp_port", 587))
    if conf.get("ssl") or port == 465:
        server: smtplib.SMTP = smtplib.SMTP_SSL(
            host, port, context=ssl.create_default_context(), timeout=30
        )
    else:
        server = smtplib.SMTP(host, port, timeout=30)
        if conf.get("starttls", True):
            server.starttls(context=ssl.create_default_context())
    if conf.get("username"):
        server.login(
            require(conf["username"], "email username"),
            require(conf.get("password"), "email password"),
        )
    return server


def link(base: str | None, action: str, token: str, fallback_mailto: str) -> str:
    if base and "${" not in base:
        sep = "&" if "?" in base else "?"
        return f"{base}{sep}action={action}&token={token}"
    return f"mailto:{fallback_mailto}?subject={action}%20{token}"


@register
class EmailNotifier(Notifier):
    """conf: smtp_host, smtp_port, starttls|ssl, username, password, from,
    unsubscribe_base_url, privacy_url, languages."""

    type = "email"
    connect: Callable[[dict], smtplib.SMTP] = staticmethod(smtp_factory)

    def build(self, briefing: Briefing, to: str, token: str) -> EmailMessage:
        sender = require(self.conf.get("from"), "email from")
        sender_addr = parseaddr(sender)[1]
        unsub = link(self.conf.get("unsubscribe_base_url"), "unsubscribe", token, sender_addr)
        privacy = self.conf.get("privacy_url")
        if not privacy or "${" in privacy:
            privacy = unsub
        footer = FOOTER.get(briefing.lang, FOOTER["en"]).format(unsub=unsub, privacy=privacy)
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
        if unsub.startswith("http"):
            msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        plain_footer = footer.split("<a")[0].strip() + f"\n{unsub}"
        msg.set_content(f"{briefing.markdown}\n\n--\n{plain_footer}\n")
        msg.add_alternative(to_email_html(briefing.markdown, footer), subtype="html")
        return msg

    async def send(self, briefing: Briefing) -> DeliveryResult:
        recipients = self.ctx.store.active_subscribers(briefing.lang)
        if not recipients:
            return DeliveryResult(self.type, True, "no active subscribers for this language")
        messages = [self.build(briefing, email, token) for email, token in recipients]

        def deliver() -> tuple[int, list[str]]:
            server = self.connect(self.conf)
            sent, failed = 0, []
            try:
                for m in messages:
                    try:
                        server.send_message(m)
                        sent += 1
                    except smtplib.SMTPRecipientsRefused:
                        failed.append(m["To"])
                    except smtplib.SMTPServerDisconnected:
                        server = self.connect(self.conf)  # reconnect once and retry
                        server.send_message(m)
                        sent += 1
            finally:
                try:
                    server.quit()
                except smtplib.SMTPException:
                    pass
            return sent, failed

        sent, failed = await asyncio.to_thread(deliver)
        detail = f"{sent} emails" + (f", {len(failed)} refused" if failed else "")
        return DeliveryResult(self.type, not failed, detail)

    def send_confirmation(self, email: str, token: str, lang: str) -> None:
        subject, body = CONFIRM.get(lang, CONFIRM["en"])
        sender = require(self.conf.get("from"), "email from")
        url = link(self.conf.get("unsubscribe_base_url"), "confirm", token, parseaddr(sender)[1])
        msg = EmailMessage()
        msg["Subject"], msg["From"], msg["To"] = subject, sender, email
        msg.set_content(body.format(link=url))
        server = self.connect(self.conf)
        try:
            server.send_message(msg)
        finally:
            server.quit()
