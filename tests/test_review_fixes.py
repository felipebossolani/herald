"""Regression tests for issues found in code review."""

import smtplib
from datetime import UTC, date, datetime, timedelta

from herald.http import redact
from herald.models import CalendarEvent
from herald.notify.email import EmailNotifier
from herald.notify.email_html import to_email_html
from herald.notify.markup import to_slack_mrkdwn
from herald.pipeline.normalize import drop_seen
from herald.pipeline.render import localize
from herald.sources.base import clean_text
from herald.store import Store
from tests.conftest import make_ctx, make_item
from tests.test_notify import EMAIL_CONF, briefing


def test_Should_NeverEmitRawHtml_When_FeedOrModelTextContainsMarkup():
    assert "<img" not in clean_text("&lt;img src=&quot;https://evil/p.gif&quot;&gt;Título")
    html = to_email_html("### Título <img src='https://evil/p.gif'>\n\nTexto & mais")
    assert "<img" not in html and "&lt;img" in html
    assert "<b>" not in to_slack_mrkdwn("Selic <b>alta</b> & dólar")


def test_Should_RedactKeysAndBotTokens_When_ErrorsContainUrls():
    msg = "Client error '403' for url 'https://api.stlouisfed.org/fred/series?series_id=X&api_key=SECRET123'"
    assert "SECRET123" not in redact(msg) and "api_key=***" in redact(msg)
    assert redact("https://api.telegram.org/bot123:ABC/sendMessage") == (
        "https://api.telegram.org/bot***/sendMessage"
    )


def test_Should_KeepConsent_When_ActiveSubscriberIsReAdded(tmp_path):
    store = Store(tmp_path / "herald.db")
    token = store.add_subscriber("a@example.com", "pt-BR", "form", confirmed=True)
    assert store.add_subscriber("a@example.com", "en", "cli") == token
    rec = store.export_subscriber("a@example.com")
    assert rec["status"] == "active" and rec["language"] == "en" and rec["consent_at"]
    assert (tmp_path / "subscribers.db").exists()


def test_Should_IssueNewToken_When_UnsubscribedAddressSignsUpAgain(tmp_path):
    store = Store(tmp_path / "herald.db")
    old = store.add_subscriber("a@example.com", "pt-BR", "form", confirmed=True)
    store.unsubscribe(old)
    new = store.add_subscriber("a@example.com", "pt-BR", "form")
    assert new != old and not store.confirm_subscriber(old) and store.confirm_subscriber(new)


def test_Should_KeepFtsIndexInSync_When_StoryIsRepublishedSameDay(tmp_path):
    store = Store(tmp_path / "herald.db")
    row = {"story_id": "s1", "profile": "p", "url": "u", "canonical_url": "u", "sources": []}
    old = {"pt-BR": {"headline": "Antigo título", "summary": ""}}
    new = {"pt-BR": {"headline": "Novo título", "summary": ""}}
    store.record_published("r1", "2026-11-29", [{**row, "texts": old}])
    store.record_published("r2", "2026-11-29", [{**row, "texts": new}])
    assert store.search_history("Antigo", days=3650) == []
    assert len(store.search_history("Novo", days=3650)) == 1
    assert store.db.execute("INSERT INTO published_fts(published_fts) VALUES('integrity-check')")


def test_Should_NotRepeatSyntheticDatedItems_When_PublishedBeyondRepeatWindow(ctx):
    it = make_item("IPCA de outubro: 0,09%", url="https://bcb.example/sgs?s=433&obs=01/10/2026")
    it.meta["synthetic_date"] = True
    old_day = (datetime.now(UTC) - timedelta(days=30)).date().isoformat()
    ctx.store.record_published(
        "r",
        old_day,
        [
            {
                "story_id": it.id,
                "profile": "p",
                "url": it.url,
                "canonical_url": it.canonical_url,
                "sources": [],
            }
        ],
    )
    assert drop_seen(ctx, [it]) == []
    new = make_item("IPCA de novembro", url="https://bcb.example/sgs?s=433&obs=01/11/2026")
    new.meta["synthetic_date"] = True
    assert drop_seen(ctx, [new]) == [new]


def test_Should_ConvertEventTimeToBriefingTimezone():
    ev = CalendarEvent(
        date=date(2026, 12, 9),
        time="14:00",
        tz="America/New_York",
        country="US",
        kind="fomc",
        title="FOMC",
    )
    assert localize(ev, "America/Sao_Paulo").time == "16:00"


async def test_Should_ContinueAndMarkBounced_When_OneRecipientIsRefused(tmp_path):
    ctx = make_ctx(tmp_path)
    for e in ("a@example.com", "bad@example.com", "c@example.com"):
        ctx.store.add_subscriber(e, "pt-BR", "t", confirmed=True)

    class Picky:
        sent = []

        def send_message(self, m):
            if m["To"] == "bad@example.com":
                raise smtplib.SMTPRecipientsRefused({"bad@example.com": (550, b"no")})
            Picky.sent.append(m["To"])

        def quit(self):
            pass

    n = EmailNotifier(EMAIL_CONF, ctx)
    n.connect = lambda conf: Picky()
    res = await n.send(briefing())
    assert sorted(Picky.sent) == ["a@example.com", "c@example.com"]
    # a permanent (5xx) refusal is a bounce: handled, reported, not a failed delivery
    assert res.ok and "1 bounced" in res.detail
    assert ctx.store.export_subscriber("bad@example.com")["status"] == "bounced"


async def test_Should_RefuseUnsignedDelivery_When_WebhookSecretUnresolved(tmp_path):
    from herald.notify.webhook import WebhookNotifier

    ctx = make_ctx(tmp_path)
    res = await WebhookNotifier({"url": "https://x.test", "secret": "${MISSING}"}, ctx).send(
        briefing()
    )
    assert not res.ok and "not resolved" in res.detail
