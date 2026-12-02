"""Notifiers: Telegram, email (with LGPD subscriber lifecycle), markup conversion."""

import json
from datetime import date

import httpx
import pytest

from herald.models import Brief, BriefText, SourceRef
from herald.notify import Briefing
from herald.notify import telegram as tg
from herald.notify.email import EmailNotifier
from herald.notify.markup import chunk, to_html_fragment, to_slack_mrkdwn, to_telegram_html
from herald.notify.telegram import TelegramNotifier
from tests.conftest import make_ctx

MD = """# Herald — segunda-feira, 30 de novembro de 2026

## Mercados Brasil

### Copom mantém Selic em 15% <alerta>

Resumo com **negrito** e *itálico* & símbolos.

*Fontes:* [Valor \\[pw\\]](https://valor.globo.com/a?x=1&y=2) · também em: [G1](https://g1.globo.com/b)

---
*Gerado pelo Herald.*
"""


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(seconds):
        return None

    monkeypatch.setattr(tg, "_sleep", instant)  # Telegram pacing (1 s per chat)


def briefing(lang="pt-BR", md=MD):
    b = Brief(
        story_id="s1",
        profile="markets",
        text={lang: BriefText(headline="h", summary="s")},
        sources=[SourceRef(name="G1", url="https://g1.globo.com")],
    )
    return Briefing(date(2026, 11, 30), lang, md, [b], "Herald — 30/11")


def test_Should_EscapeHtmlAndConvertLinks_When_FormattingForTelegram():
    out = to_telegram_html(MD)
    assert "<b>Copom mantém Selic em 15% &lt;alerta&gt;</b>" in out
    assert "<b>negrito</b>" in out and "<i>itálico</i>" in out and "&amp; símbolos" in out
    assert '<a href="https://valor.globo.com/a?x=1&amp;y=2">Valor [pw]</a>' in out
    assert "#" not in out


def test_Should_SplitOnStoryBoundaries_When_TextExceedsLimit():
    text = "\n\n".join(f"story {i} " + "x" * 50 for i in range(20))
    parts = chunk(text, 200)
    assert all(len(p) <= 200 for p in parts)
    assert "\n\n".join(parts) == text


def test_Should_ConvertLinksAndBold_When_FormattingForSlack():
    out = to_slack_mrkdwn("### Title\n**bold** [G1](https://g1.globo.com)")
    assert out == "*Title*\n*bold* <https://g1.globo.com|G1>"


async def test_Should_PostChunkedHtmlMessages_When_SendingTelegram(tmp_path):
    sent = []

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        assert request.url.path == "/botfake-telegram-token-for-tests/sendMessage"
        return httpx.Response(200, json={"ok": True, "result": {}})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    long_md = MD + "\n\n".join(f"### Story {i}\n\n" + "texto " * 150 for i in range(10))
    n = TelegramNotifier({"bot_token": "fake-telegram-token-for-tests", "chat_id": "123"}, ctx)
    res = await n.send(briefing(md=long_md))
    assert res.ok and len(sent) > 1
    assert all(m["parse_mode"] == "HTML" and len(m["text"]) <= 4096 for m in sent)
    assert sent[0]["disable_notification"] is False and sent[1]["disable_notification"] is True


async def test_Should_ReportApiError_When_TelegramRejects(tmp_path):
    transport = httpx.MockTransport(
        lambda r: httpx.Response(400, json={"ok": False, "description": "chat not found"})
    )
    ctx = make_ctx(tmp_path, transport)
    res = await TelegramNotifier({"bot_token": "T", "chat_id": "1"}, ctx).send(briefing())
    assert not res.ok and "chat not found" in res.detail


class FakeSMTP:
    instances: list["FakeSMTP"] = []

    def __init__(self):
        self.sent = []
        self.closed = False
        FakeSMTP.instances.append(self)

    def send_message(self, msg):
        self.sent.append(msg)

    def quit(self):
        self.closed = True


EMAIL_CONF = {
    "smtp_host": "smtp.example.com",
    "from": "Herald <herald@example.com>",
    "unsubscribe_base_url": "https://herald.example.com/s",
    "privacy_url": "https://herald.example.com/privacy",
}


def notifier(ctx):
    n = EmailNotifier(EMAIL_CONF, ctx)
    n.connect = lambda conf: FakeSMTP()
    return n


async def test_Should_EmailOnlyConfirmedSubscribersOfThatLanguage(tmp_path):
    ctx = make_ctx(tmp_path)
    ctx.store.add_subscriber("a@example.com", "pt-BR", "test", confirmed=True)
    ctx.store.add_subscriber("pending@example.com", "pt-BR", "test")
    ctx.store.add_subscriber("en@example.com", "en", "test", confirmed=True)
    gone = ctx.store.add_subscriber("gone@example.com", "pt-BR", "test", confirmed=True)
    ctx.store.unsubscribe(gone)
    FakeSMTP.instances.clear()
    res = await notifier(ctx).send(briefing())
    assert res.ok and res.detail == "1 emails"
    msg = FakeSMTP.instances[0].sent[0]
    assert msg["To"] == "a@example.com" and FakeSMTP.instances[0].closed
    token = ctx.store.active_subscribers("pt-BR")[0][1]
    assert f"token={token}" in msg["List-Unsubscribe"]
    assert msg["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"
    html = msg.get_body(("html",)).get_content()
    assert "Cancelar inscrição" in html and "https://herald.example.com/privacy" in html


async def test_Should_WarnInTheRunReport_When_EmailReachesNoSubscriber(tmp_path):
    from herald.notify import deliver_all
    from herald.pipeline.report import format_report
    from herald.pipeline.run import RunResult

    ctx = make_ctx(tmp_path, notifiers=[{**EMAIL_CONF, "type": "email", "enabled": True}])

    results = await deliver_all(
        ctx, date(2026, 11, 30), RunResult(ctx.stats, markdown={"pt-BR": MD})
    )

    assert [r.ok for r in results] == [True] and not ctx.stats.failures
    report = format_report(ctx.stats)
    assert "warnings:\n  - deliver email: reached nobody: no active pt-BR subscribers" in report


async def test_Should_OnlyNoteTheLanguage_When_EmailReachesSomeoneInAnother(
    tmp_path, monkeypatch, caplog
):
    """An address gets one language, so an owner reading pt-BR leaves `en` with nobody on
    purpose: that is an info line, not a warning on every run (#185)."""
    from herald.notify import deliver_all
    from herald.pipeline.report import format_report
    from herald.pipeline.run import RunResult

    monkeypatch.setenv("HERALD_COMMAND", "./herald")
    conf = {**EMAIL_CONF, "type": "email", "enabled": True, "languages": ["pt-BR", "en"]}
    ctx = make_ctx(tmp_path, notifiers=[conf])
    ctx.store.add_subscriber("a@example.com", "pt-BR", "test", confirmed=True)
    monkeypatch.setattr(EmailNotifier, "connect", staticmethod(lambda conf: FakeSMTP()))
    caplog.set_level("INFO", logger="herald.notify")

    results = await deliver_all(
        ctx, date(2026, 11, 30), RunResult(ctx.stats, markdown={"pt-BR": MD, "en": MD})
    )

    assert [(r.ok, r.count) for r in results] == [(True, 1), (True, 0)]
    assert not ctx.stats.warnings and "warnings:" not in format_report(ctx.stats)
    notes = [r for r in caplog.records if "reached nobody" in r.getMessage()]
    assert [r.levelname for r in notes] == ["INFO"]
    assert "./herald subscribers add <address> --lang en" in notes[0].getMessage()


async def test_Should_NameTheEditionInTitleAndLink_When_AnEditionIsDelivered(tmp_path, monkeypatch):
    """Each edition of `run --scheduled` is its own message; one other than the default says
    which in its title (the email subject) and links its own page."""
    from herald.notify import NOTIFIERS, DeliveryResult, Notifier, deliver_all
    from herald.notify.push import summary
    from herald.pipeline.run import RunResult

    got: list[Briefing] = []

    class Pager(Notifier):
        type = "pager"

        async def send(self, briefing):
            got.append(briefing)
            return DeliveryResult(self.type, True, "paged")

    monkeypatch.setitem(NOTIFIERS, "pager", Pager)
    ctx = make_ctx(tmp_path, notifiers=[{"type": "pager", "enabled": True}])
    ctx.stats.edition = "20:00"

    await deliver_all(ctx, date(2026, 11, 30), RunResult(ctx.stats, markdown={"pt-BR": MD}))

    (sent,) = got
    assert sent.title == "Herald — segunda-feira, 30 de novembro de 2026 · 20:00"
    assert sent.edition == "20:00" and sent.page == "2026-11-30.2000.pt-BR"
    title, _, url = summary(sent, "https://news.example")
    assert title.endswith(" · 20:00") and url == "https://news.example/2026-11-30.2000.pt-BR.html"
    msg = EmailNotifier(EMAIL_CONF, ctx).build(sent, "a@example.com", "token")
    assert msg["Subject"] == sent.title


async def test_Should_SummarizeDeliveriesPerChannel_When_ARunDelivers(tmp_path, monkeypatch):
    from herald.notify import NOTIFIERS, DeliveryResult, Notifier, deliver_all
    from herald.pipeline.report import format_report
    from herald.pipeline.run import RunResult

    class Pager(Notifier):
        type = "pager"

        async def send(self, briefing):
            return DeliveryResult(self.type, True, "paged")

    monkeypatch.setitem(NOTIFIERS, "pager", Pager)
    monkeypatch.setattr(EmailNotifier, "connect", staticmethod(lambda conf: FakeSMTP()))
    ctx = make_ctx(
        tmp_path,
        output={"languages": ["pt-BR", "en"], "primary": "pt-BR"},
        notifiers=[
            {**EMAIL_CONF, "type": "email", "enabled": True},
            {"type": "pager", "enabled": True, "languages": ["pt-BR", "en"]},
        ],
    )
    ctx.store.add_subscriber("a@example.com", "pt-BR", "test", confirmed=True)

    md = {"pt-BR": MD, "en": MD}
    await deliver_all(ctx, date(2026, 11, 30), RunResult(ctx.stats, markdown=md))

    assert "\ndelivered email 1, pager 2" in format_report(ctx.stats)
    ctx.stats.deliveries, ctx.stats.dry_run = None, True
    assert "\ndelivered nothing (dry run)" in format_report(ctx.stats)


def test_Should_UseMailtoUnsubscribe_When_NoEndpointConfigured(tmp_path):
    ctx = make_ctx(tmp_path)
    n = EmailNotifier({"from": "herald@example.com"}, ctx)
    msg = n.build(briefing("en"), "x@example.com", "TOK")
    assert msg["List-Unsubscribe"] == "<mailto:herald@example.com?subject=unsubscribe%20TOK>"
    assert "List-Unsubscribe-Post" not in msg


def test_Should_SupportOptInExportAndErasure_When_ManagingSubscribers(tmp_path):
    store = make_ctx(tmp_path).store
    token = store.add_subscriber(" Ana@Example.com ", "pt-BR", "landing page")
    assert store.active_subscribers("pt-BR") == []
    assert store.confirm_subscriber(token)
    record = store.export_subscriber("ana@example.com")
    assert record["status"] == "active" and record["consent_source"] == "landing page"
    assert record["consent_at"]
    assert store.unsubscribe("ana@example.com")
    assert store.active_subscribers("pt-BR") == []
    assert store.delete_subscriber("ana@example.com")
    assert store.export_subscriber("ana@example.com") is None


def test_Should_PruneStalePendingAndOldUnsubscribed(tmp_path):
    store = make_ctx(tmp_path).store
    store.add_subscriber("p@example.com", "en", "t")
    store.add_subscriber("u@example.com", "en", "t", confirmed=True)
    store.unsubscribe("u@example.com")
    store.add_subscriber("a@example.com", "en", "t", confirmed=True)
    store.subs.execute(
        "UPDATE subscribers SET created_at='2000-01-01', unsubscribed_at='2000-01-01' "
        "WHERE email IN ('p@example.com','u@example.com')"
    )
    assert store.prune_subscribers() == 2
    assert [s["email"] for s in store.subscribers()] == ["a@example.com"]


async def test_Should_PostBlocksAndSuppressEmbeds_When_SendingSlackAndDiscord(tmp_path):
    from herald.notify.chat import DiscordNotifier, SlackNotifier

    posts = []

    def handler(request: httpx.Request) -> httpx.Response:
        posts.append((request.url.host, json.loads(request.content)))
        return httpx.Response(204)

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    assert (
        await SlackNotifier({"webhook_url": "https://hooks.slack.test/x"}, ctx).send(briefing())
    ).ok
    assert (
        await DiscordNotifier({"webhook_url": "https://discord.test/x"}, ctx).send(briefing())
    ).ok
    slack = posts[0][1]
    assert slack["blocks"][0]["type"] == "section" and "<https://g1.globo.com/b|G1>" in json.dumps(
        slack
    )
    discord = posts[1][1]
    assert discord["flags"] == 4 and "(<https://g1.globo.com/b>)" in discord["content"]


async def test_Should_SignPayloadWithHmac_When_SecretConfigured(tmp_path):
    import hashlib
    import hmac

    from herald.notify.webhook import WebhookNotifier

    got = {}

    def handler(request: httpx.Request) -> httpx.Response:
        got["sig"] = request.headers["X-Herald-Signature"]
        got["body"] = request.content
        return httpx.Response(200)

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    n = WebhookNotifier({"url": "https://hook.test/in", "secret": "s3cret"}, ctx)
    assert (await n.send(briefing())).ok
    ts, sig = (part.split("=", 1)[1] for part in got["sig"].split(","))
    expected = hmac.new(b"s3cret", ts.encode() + b"." + got["body"], hashlib.sha256).hexdigest()
    assert sig == expected
    data = json.loads(got["body"])["data"]
    assert data["language"] == "pt-BR" and data["sections"][0]["stories"][0]["headline"] == "h"


def test_Should_NeutralizeUnsafeUrlsOnlyInTags_When_RenderingHtmlFragment():
    out = to_html_fragment(
        "[ok](https://a.test/x) [bad](javascript:alert(1)) [ent](&#106;avascript:x)\n\n"
        "![chart](https://img.test/c.png) ![plain](http://img.test/p.png) "
        "![data](data:image/png;base64,AAAA)\n\n"
        'Literal text: use href="javascript:x" or src="data:x" in your HTML.'
    )
    assert '<a href="https://a.test/x">ok</a>' in out
    assert '<a href="#">bad</a>' in out and '<a href="#">ent</a>' in out
    assert 'src="https://img.test/c.png"' in out
    assert "img.test/p.png" not in out and "base64" not in out  # non-https images dropped
    assert 'use href="javascript:x" or src="data:x" in your HTML.' in out  # text untouched
