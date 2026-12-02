"""Email: branded HTML template, Resend transport, bounce handling (no live network)."""

import re
import smtplib
import sqlite3
from datetime import date

import httpx

from herald.notify import Briefing
from herald.notify.email import EmailNotifier, idempotency_key, resend_payload
from herald.notify.email_html import preheader, to_email_html
from herald.store import Store
from tests.conftest import make_ctx
from tests.fakes.resend import FakeResend
from tests.test_notify import EMAIL_CONF, MD, FakeSMTP, briefing

GMAIL_CLIP_BYTES = 102 * 1024
RESEND_CONF = {**EMAIL_CONF, "transport": "resend", "api_key": "fake-resend-api-key-for-tests"}

STORY = """### Copom mantém Selic em 15% pela quarta vez

O Comitê de Política Monetária manteve a taxa básica em 15% ao ano, em decisão unânime, e
retirou do comunicado a menção a novos ajustes.

**Por que importa:** juros altos por mais tempo encarecem o crédito.

*Fontes:* [Valor](https://valor.globo.com/a) (paywall) · também em: [G1](https://g1.globo.com/b), [Folha](https://folha.uol.com.br/c)
"""


def big_markdown(stories: int = 40) -> str:
    out = ["# Herald — segunda-feira, 30 de novembro de 2026", "", "40 destaques.", ""]
    for section in range(4):
        out += [f"## Seção {section}", ""]
        out += [STORY] * (stories // 4)
    out += ["## Agenda", "", "- ter 01/12 09:00 · BR · [IPCA-15](https://ibge.gov.br)", ""]
    out += ["---", "*Gerado pelo Herald.*", ""]
    return "\n".join(out)


def resend_notifier(ctx, conf=RESEND_CONF):
    n = EmailNotifier(conf, ctx)
    n.slept = []

    async def sleep(s):
        n.slept.append(s)

    n.sleep = sleep
    return n


def subscribe(ctx, *emails, lang="pt-BR"):
    for e in emails:
        ctx.store.add_subscriber(e, lang, "test", confirmed=True)


# template ------------------------------------------------------------------------------------
def test_Should_RenderSelfContainedInlineStyledHtml_When_BuildingTheBriefingEmail(tmp_path):
    ctx = make_ctx(tmp_path)
    msg = EmailNotifier(EMAIL_CONF, ctx).build(briefing(md=big_markdown()), "a@example.com", "T")
    html = msg.get_body(("html",)).get_content()
    assert len(html.encode()) < GMAIL_CLIP_BYTES
    assert "<script" not in html.lower() and "<link" not in html.lower()
    assert "@font-face" not in html and "@import" not in html and "<svg" not in html
    assert '<meta name="color-scheme" content="light dark">' in html
    assert 'lang="pt-BR"' in html and "<!--[if mso]>" in html
    # every block the Markdown produced carries its own inline style (Gmail drops <style>)
    for tag in ("h2", "h3", "p", "li", "ul", "a"):
        bare = re.findall(rf"<{tag}(?:\s[^>]*)?>", html)
        assert bare and all('style="' in t for t in bare), tag
    assert all('alt="' in t for t in re.findall(r"<img\b[^>]*>", html))
    # layout is tables, the title lives in the masthead, not in an <h1>
    assert html.count('role="presentation"') >= 3 and "<h1" not in html
    assert "segunda-feira, 30 de novembro de 2026" in html  # kicker
    # unsubscribe and privacy links in the footer
    assert "https://herald.example.com/s?action=unsubscribe&amp;token=T" in html or (
        "https://herald.example.com/s?action=unsubscribe&token=T" in html
    )
    assert "Cancelar inscrição" in html and "https://herald.example.com/privacy" in html


def test_Should_CutHtmlToWholeSections_When_OverGmailsClipLimit(tmp_path):
    from herald.notify.email import HTML_BUDGET_BYTES
    from tests.long_briefing import LANGUAGES, STORIES, long_briefing

    long = long_briefing()
    base = "https://you.github.io/herald/briefings/"
    ctx = make_ctx(tmp_path, site={"enabled": True, "base_url": base})
    for lang in LANGUAGES:
        b = Briefing(long.day, lang, long.markdown[lang], long.briefs, "Herald")
        msg = EmailNotifier(EMAIL_CONF, ctx).build(b, "a@example.com", "T")
        html = msg.get_body(("html",)).get_content()
        assert len(html.encode()) <= HTML_BUDGET_BYTES < GMAIL_CLIP_BYTES, lang
        shown = len(re.findall(r"<h2\b", html))
        assert 0 < shown < long.markdown[lang].count("\n## "), lang
        assert f'href="{base}2026-11-30.{lang}.html"' in html, lang  # the full briefing
        assert "action=unsubscribe" in html, lang  # the footer survives the cut
        # the plain-text part keeps every story
        text = msg.get_body(("plain",)).get_content()
        assert all(f"(#{i:02d})" in text for i in range(1, STORIES + 1)), lang


def test_Should_UsePaletteColorsAndSerifStack_When_Styling():
    html = to_email_html(MD, "", lang="pt-BR", kicker="hoje")
    for color in ("#1a1a1a", "#f6f1e7", "#e2572b", "#b8431c", "#5c574f"):
        assert color in html
    assert "#0b57d0" not in html and "Georgia" in html
    assert "prefers-color-scheme: dark" in html and "[data-ogsc]" in html


def test_Should_PutFirstHeadlinesInPreheader_When_RenderingEmail():
    md = big_markdown(4)
    assert preheader(md).startswith("Copom mantém Selic em 15% pela quarta vez")
    assert len(preheader(md)) <= 140
    assert preheader("# T\n\n5 destaques [hoje](https://x.y).\n") == "5 destaques hoje."
    html = to_email_html(md)
    hidden = re.search(r'<div style="display:none;[^"]*">([^<]*)', html).group(1)
    assert hidden.startswith("Copom mantém Selic")


def test_Should_FallBackToTextWordmark_When_NoHostedLogo(tmp_path):
    ctx = make_ctx(tmp_path)
    html = EmailNotifier(EMAIL_CONF, ctx).build(briefing(), "a@example.com", "T")
    html = html.get_body(("html",)).get_content()
    assert "<img" not in html and ">Herald</span>" in html


def test_Should_UseLogoFromPagesSite_When_SiteBaseUrlIsSet(tmp_path):
    ctx = make_ctx(
        tmp_path, site={"enabled": True, "base_url": "https://you.github.io/herald/briefings/"}
    )
    msg = EmailNotifier(EMAIL_CONF, ctx).build(briefing(), "a@example.com", "T")
    html = msg.get_body(("html",)).get_content()
    assert 'src="https://you.github.io/herald/briefings/email-logo.png"' in html
    assert 'src="https://you.github.io/herald/briefings/email-logo-dark.png"' in html
    assert 'alt="Herald"' in html
    own = EmailNotifier({**EMAIL_CONF, "logo_url": "https://cdn.example/l.png"}, ctx)
    html = own.build(briefing(), "a@example.com", "T").get_body(("html",)).get_content()
    assert 'src="https://cdn.example/l.png"' in html and "email-logo-dark" not in html


def test_Should_PublishEmailLogos_When_SiteRebuilds(tmp_path):
    from herald.site import EMAIL_LOGOS, publish_site
    from tests.conftest import make_config

    cfg = make_config(tmp_path, site={"enabled": True, "dir": "out"})
    publish_site(cfg, date(2026, 11, 30), {"en": "# Herald — Monday\n\nText.\n"})
    for name in EMAIL_LOGOS:
        assert (tmp_path / "out" / name).read_bytes().startswith(b"\x89PNG")


def test_Should_KeepReadablePlainTextAlternative_When_BuildingEmail(tmp_path):
    msg = EmailNotifier(EMAIL_CONF, make_ctx(tmp_path)).build(briefing(), "a@example.com", "T")
    text = msg.get_body(("plain",)).get_content()
    assert "G1 (https://g1.globo.com/b)" in text and "**" not in text
    assert "https://herald.example.com/s?action=unsubscribe&token=T" in text


def test_Should_OfferOneClickOnlyOverHttps_When_SettingListUnsubscribe(tmp_path):
    ctx = make_ctx(tmp_path)
    https = EmailNotifier(EMAIL_CONF, ctx).build(briefing(), "a@example.com", "T")
    assert https["List-Unsubscribe"] == (
        "<https://herald.example.com/s?action=unsubscribe&token=T>, "
        "<mailto:herald@example.com?subject=unsubscribe%20T>"
    )
    assert https["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    plain = {**EMAIL_CONF, "unsubscribe_base_url": "http://herald.example.com/s"}
    msg = EmailNotifier(plain, ctx).build(briefing(), "a@example.com", "T")
    assert "List-Unsubscribe-Post" not in msg and "mailto:" in msg["List-Unsubscribe"]


def test_Should_KeepListUnsubscribeUrisLiteral_When_SerializingForSmtp(tmp_path):
    long_base = "https://herald.example.com/email/preferences/unsubscribe"
    conf = {**EMAIL_CONF, "unsubscribe_base_url": long_base}
    token = "unsubscribe-token-for-tests-0001"
    msg = EmailNotifier(conf, make_ctx(tmp_path)).build(briefing(), "a@example.com", token)
    raw = msg.as_bytes(policy=msg.policy.clone(linesep="\r\n"))  # what smtplib sends
    head = raw.split(b"\r\n\r\n", 1)[0].decode("ascii")
    assert (
        f"\r\nList-Unsubscribe: <{long_base}?action=unsubscribe&token={token}>, "
        f"<mailto:herald@example.com?subject=unsubscribe%20{token}>\r\n"
    ) in head
    assert "\r\nList-Unsubscribe-Post: List-Unsubscribe=One-Click\r\n" in head
    # the bodies keep short transfer-encoded lines
    assert max(len(line) for line in raw.split(b"\r\n\r\n", 1)[1].split(b"\r\n")) <= 78


# Resend --------------------------------------------------------------------------------------
async def test_Should_PostContractValidRequests_When_SendingThroughResend(tmp_path):
    fake = FakeResend()
    ctx = make_ctx(tmp_path, fake.transport())
    subscribe(ctx, "a@example.com", "b@example.com")
    res = await resend_notifier(ctx).send(briefing())
    assert res.ok and res.detail == "2 emails"
    assert sorted(r["to"][0] for r in fake.requests) == ["a@example.com", "b@example.com"]
    body = fake.requests[0]
    assert body["from"] == "Herald <herald@example.com>" and body["subject"] == "Herald — 30/11"
    assert "<table" in body["html"] and "action=unsubscribe&token=" in body["text"]
    assert body["headers"]["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    assert fake.headers[0]["user-agent"] == "Herald-test"
    keys = {h["idempotency-key"] for h in fake.headers}
    assert len(keys) == 2  # one per recipient


async def test_Should_RetryWithSameIdempotencyKey_When_RateLimitedOrServerFails(tmp_path):
    fake = FakeResend(script=["rate_limited", "read_timeout", "ok"])
    ctx = make_ctx(tmp_path, fake.transport())
    subscribe(ctx, "a@example.com")
    n = resend_notifier(ctx)
    res = await n.send(briefing())
    assert res.ok and len(fake.requests) == 3
    assert n.slept == [2.0, 2.0]  # Retry-After, then exponential backoff
    assert len({h["idempotency-key"] for h in fake.headers}) == 1


async def test_Should_GiveUpAfterThreeAttempts_When_ResendKeepsFailing(tmp_path):
    fake = FakeResend(script=["server_error", "unavailable", "html_body"])
    ctx = make_ctx(tmp_path, fake.transport())
    subscribe(ctx, "a@example.com")
    res = await resend_notifier(ctx).send(briefing())
    assert not res.ok and len(fake.requests) == 3
    assert "gave up after 3 attempts" in res.detail


async def test_Should_RetryConcurrentIdempotentRequest_When_Resend409(tmp_path):
    fake = FakeResend(script=["concurrent", "ok"])
    ctx = make_ctx(tmp_path, fake.transport())
    subscribe(ctx, "a@example.com")
    assert (await resend_notifier(ctx).send(briefing())).ok and len(fake.requests) == 2


async def test_Should_NotFollowRedirect_When_ResendAnswers3xx(tmp_path):
    fake = FakeResend(script=["redirect"])
    ctx = make_ctx(tmp_path, fake.transport())
    subscribe(ctx, "a@example.com")
    res = await resend_notifier(ctx).send(briefing())
    assert not res.ok and len(fake.requests) == 1 and "HTTP 302" in res.detail


async def test_Should_MarkSubscriberInactive_When_ResendRejectsRecipient(tmp_path):
    fake = FakeResend(script=["ok", "invalid_to"])
    ctx = make_ctx(tmp_path, fake.transport())
    subscribe(ctx, "a@example.com", "typo@example.com")
    res = await resend_notifier(ctx).send(briefing())
    assert res.ok and "1 bounced (marked inactive)" in res.detail
    bounced = fake.requests[1]["to"][0]
    record = ctx.store.export_subscriber(bounced)
    assert record["status"] == "bounced" and record["bounced_at"]
    assert [e for e, _ in ctx.store.active_subscribers("pt-BR")] == [fake.requests[0]["to"][0]]


async def test_Should_FailWithoutBounce_When_OtherValidationErrors(tmp_path):
    fake = FakeResend(script=["missing_field"])
    ctx = make_ctx(tmp_path, fake.transport())
    subscribe(ctx, "a@example.com")
    res = await resend_notifier(ctx).send(briefing())
    assert not res.ok and "missing_required_field" in res.detail
    assert ctx.store.export_subscriber("a@example.com")["status"] == "active"


async def test_Should_StopTheRun_When_ResendRejectsKeyDomainOrQuota(tmp_path):
    for reply in ("domain_not_verified", "bad_key", "daily_quota"):
        fake = FakeResend(script=[reply])
        ctx = make_ctx(tmp_path, fake.transport())
        subscribe(ctx, "a@example.com", "b@example.com", "c@example.com")
        res = await resend_notifier(ctx).send(briefing())
        assert not res.ok and len(fake.requests) == 1, reply
        assert "3 failed" in res.detail and "fake-resend-api-key-for-tests" not in res.detail
        assert len(ctx.store.active_subscribers("pt-BR")) == 3


def test_Should_KeepIdempotencyKeyStable_When_SameMessageIsRebuilt(tmp_path):
    n = EmailNotifier(RESEND_CONF, make_ctx(tmp_path))
    a = resend_payload(n.build(briefing(), "a@example.com", "T"))
    b = resend_payload(n.build(briefing(), "a@example.com", "T"))
    c = resend_payload(n.build(briefing(), "b@example.com", "U"))
    assert idempotency_key(a) == idempotency_key(b) != idempotency_key(c)
    assert len(idempotency_key(a)) <= 256


def test_Should_SendConfirmationThroughResend_When_TransportIsResend(tmp_path):
    fake = FakeResend()
    n = EmailNotifier(RESEND_CONF, None)  # type: ignore[arg-type]
    n.http_client = lambda ua: httpx.AsyncClient(
        transport=fake.transport(), headers={"User-Agent": ua}
    )
    n.send_confirmation("new@example.com", "TOK", "en")
    body = fake.requests[0]
    assert body["subject"] == "Confirm your Herald subscription" and "html" not in body
    assert "action=confirm&token=TOK" in body["text"]
    assert fake.headers[0]["user-agent"].startswith("Herald/")
    n.send_confirmation("new@example.com", "TOK", "en")  # a legit re-send is a new email
    assert fake.headers[0]["idempotency-key"] != fake.headers[1]["idempotency-key"]


async def test_Should_RejectUnknownTransport(tmp_path):
    ctx = make_ctx(tmp_path)
    subscribe(ctx, "a@example.com")
    res = await EmailNotifier({**EMAIL_CONF, "transport": "carrier-pigeon"}, ctx).send(briefing())
    assert not res.ok and "unknown transport" in res.detail


# SMTP bounces ----------------------------------------------------------------------------------
class RefusingSMTP(FakeSMTP):
    """`refuse`: address -> SMTP code, or (code, reply); "drop" disconnects instead."""

    def __init__(self, refuse: dict):
        super().__init__()
        self.refuse = refuse

    def send_message(self, msg):
        rule = self.refuse.get(msg["To"])
        if rule == "drop":
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")
        if rule:
            code, reply = rule if isinstance(rule, tuple) else (rule, b"5.1.1 user unknown")
            raise smtplib.SMTPRecipientsRefused({msg["To"]: (code, reply)})
        super().send_message(msg)


def smtp_notifier(ctx, refuse):
    n = EmailNotifier(EMAIL_CONF, ctx)
    n.connect = lambda conf: RefusingSMTP(refuse)
    return n


async def test_Should_ReportOnlyStatusCodes_When_SmtpReplyContainsTheAddress(tmp_path):
    ctx = make_ctx(tmp_path)
    subscribe(ctx, "a@example.com", "gone@example.com", "busy@example.com")
    refuse = {
        "gone@example.com": (550, b"5.1.1 <gone@example.com>: Recipient address rejected"),
        "busy@example.com": (452, b"4.2.2 <busy@example.com> mailbox full, try later"),
    }
    res = await smtp_notifier(ctx, refuse).send(briefing())
    assert "SMTP 452 4.2.2" in res.detail
    assert "@" not in res.detail and "mailbox" not in res.detail and "rejected" not in res.detail


async def test_Should_FailWithoutBounce_When_SmtpBlamesTheSender(tmp_path):
    ctx = make_ctx(tmp_path)
    subscribe(ctx, "a@example.com", "policy@example.com", "auth@example.com")
    refuse = {
        "policy@example.com": (554, b"5.7.1 Relay access denied"),
        "auth@example.com": (535, b"5.7.8 Authentication credentials invalid"),
    }
    res = await smtp_notifier(ctx, refuse).send(briefing())
    assert not res.ok and "2 failed" in res.detail and "bounced" not in res.detail
    assert len(ctx.store.active_subscribers("pt-BR")) == 3


async def test_Should_MarkNobody_When_TheOnlySubscriberIsRefused(tmp_path):
    ctx = make_ctx(tmp_path)
    subscribe(ctx, "only@example.com")
    res = await smtp_notifier(ctx, {"only@example.com": 550}).send(briefing())
    assert not res.ok and "nobody marked inactive" in res.detail
    assert ctx.store.export_subscriber("only@example.com")["status"] == "active"


async def test_Should_ReportAndKeepBounces_When_ReconnectFails(tmp_path):
    ctx = make_ctx(tmp_path)
    subscribe(ctx, "a@example.com", "gone@example.com", "z@example.com")
    servers = []

    def connect(conf):
        if servers:
            raise ConnectionRefusedError(111, "Connection refused")
        servers.append(RefusingSMTP({"gone@example.com": 550, "z@example.com": "drop"}))
        return servers[0]

    n = EmailNotifier(EMAIL_CONF, ctx)
    n.connect = connect
    res = await n.send(briefing())
    assert not res.ok and "reconnect failed: ConnectionRefusedError" in res.detail
    assert "1 emails" in res.detail and "1 bounced" in res.detail
    assert ctx.store.export_subscriber("gone@example.com")["status"] == "bounced"


async def test_Should_MarkBounced_When_SmtpRefusesRecipientPermanently(tmp_path):
    ctx = make_ctx(tmp_path)
    subscribe(ctx, "a@example.com", "gone@example.com", "busy@example.com")
    refuse = {"gone@example.com": 550, "busy@example.com": 451}
    res = await smtp_notifier(ctx, refuse).send(briefing())
    assert ctx.store.export_subscriber("gone@example.com")["status"] == "bounced"
    assert ctx.store.export_subscriber("busy@example.com")["status"] == "active"  # 4xx: transient
    assert not res.ok and "1 emails" in res.detail and "1 bounced" in res.detail
    assert "1 failed" in res.detail


async def test_Should_MarkNobody_When_EveryRecipientIsRefused(tmp_path):
    ctx = make_ctx(tmp_path)
    subscribe(ctx, "a@example.com", "b@example.com")
    refuse = {"a@example.com": 550, "b@example.com": 550}  # e.g. relay denied for the sender
    res = await smtp_notifier(ctx, refuse).send(briefing())
    assert not res.ok and "nobody marked inactive" in res.detail
    assert len(ctx.store.active_subscribers("pt-BR")) == 2


# store -----------------------------------------------------------------------------------------
def test_Should_AddBouncedColumn_When_OpeningOlderSubscribersDb(tmp_path):
    old = sqlite3.connect(tmp_path / "subscribers.db")
    old.execute(
        "CREATE TABLE subscribers (email TEXT PRIMARY KEY, status TEXT NOT NULL, language TEXT, "
        "created_at TEXT, consent_at TEXT, consent_source TEXT, token TEXT NOT NULL, "
        "unsubscribed_at TEXT)"
    )
    old.execute("INSERT INTO subscribers VALUES ('a@example.com','active','en','','','','T',NULL)")
    old.commit()
    old.close()
    store = Store(tmp_path / "herald.db")
    assert store.mark_bounced("A@example.com")
    assert store.export_subscriber("a@example.com")["status"] == "bounced"
    assert not store.mark_bounced("a@example.com")  # only active addresses


def test_Should_PruneOldBounces_And_AllowResubscribe(tmp_path):
    store = make_ctx(tmp_path).store
    store.add_subscriber("b@example.com", "en", "t", confirmed=True)
    store.mark_bounced("b@example.com")
    assert store.prune_subscribers() == 0
    store.add_subscriber("b@example.com", "en", "fixed", confirmed=True)
    record = store.export_subscriber("b@example.com")
    assert record["status"] == "active" and record["bounced_at"] is None
    store.mark_bounced("b@example.com")
    store.subs.execute("UPDATE subscribers SET bounced_at='2000-01-01'")
    assert store.prune_subscribers() == 1


def test_Should_RenderBriefingDateInEnglish_When_LanguageIsEnglish(tmp_path):
    b = Briefing(date(2026, 11, 30), "en", "# Herald\n\nText.\n", [], "Herald — Nov 30")
    html = EmailNotifier(EMAIL_CONF, make_ctx(tmp_path)).build(b, "a@example.com", "T")
    html = html.get_body(("html",)).get_content()
    assert "Monday, November 30, 2026" in html and "Unsubscribe" in html


def test_Should_SkipTheSmtpLogin_When_UserAndPasswordAreUnset(monkeypatch):
    import json
    from pathlib import Path

    from herald.config import interpolate
    from herald.notify.email import smtp_settings

    example = json.loads((Path(__file__).parents[1] / "config.example.json").read_text())
    block = next(c for c in example["notifiers"] if c["type"] == "email")
    monkeypatch.setenv("SMTP_HOST", "mail.internal")
    monkeypatch.delenv("SMTP_USER", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    assert smtp_settings(interpolate(block)) == ("mail.internal", 587, None)

    monkeypatch.setenv("SMTP_USER", "herald")
    monkeypatch.setenv("SMTP_PASSWORD", "password-for-tests")
    login = ("herald", "password-for-tests")
    assert smtp_settings(interpolate(block)) == ("mail.internal", 587, login)
