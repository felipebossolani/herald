"""Microsoft Teams notifier against a contract-checked fake Workflows webhook (no live network)."""

from datetime import date

import pytest

from herald.notify import Briefing, alert_all
from herald.notify.markup import to_teams_markdown
from herald.notify.teams import TeamsNotifier
from tests.conftest import make_ctx
from tests.fakes.teams import SIG, URL, VALIDATOR, FakeWorkflow

CONF = {"type": "teams", "enabled": True, "webhook_url": URL}
MD = (
    "# Herald — 30 de novembro\n\n12 notícias de 300 itens.\n\n"
    "## Mercados\n\n### Copom mantém Selic\n\nResumo com **negrito**.\n\n"
    "*Fontes:* [G1 \\[vídeo\\]](https://g1.globo.com/b) · [x](javascript:alert)\n\n"
    "## Tecnologia\n\n### Chip novo\n\nTexto {{DATE(2026-11-30T00:00:00Z)}}.\n\n"
    "---\n*Feito pelo Herald*\n"
)


def briefing(md=MD) -> Briefing:
    return Briefing(date(2026, 11, 30), "pt-BR", md, [], "Herald — 30/11")


def notifier(tmp_path, fake: FakeWorkflow, **conf) -> TeamsNotifier:
    n = TeamsNotifier({**CONF, **conf}, make_ctx(tmp_path, fake.transport()))
    n.sleeps = []

    async def sleep(s: float) -> None:
        n.sleeps.append(s)

    n.sleep = sleep
    return n


def blocks(fake: FakeWorkflow) -> list[dict]:
    return [b for r in fake.requests for b in r["attachments"][0]["content"]["body"]]


async def test_Should_PostOneAdaptiveCard_When_BriefingFitsTheSizeLimit(tmp_path):
    fake = FakeWorkflow()
    res = await notifier(tmp_path, fake).send(briefing())
    assert res.ok and res.detail == "1 card(s)"
    (msg,) = fake.requests
    card = msg["attachments"][0]["content"]
    assert card["type"] == "AdaptiveCard" and card["version"] == "1.4"
    assert card["msteams"] == {"width": "Full"}
    title, *_ = card["body"]
    assert title["text"] == "Herald — 30 de novembro" and title["size"] == "Large"
    sections = [b["text"] for b in card["body"] if b.get("separator")]
    assert sections == ["Mercados", "Tecnologia"]
    assert all(b["wrap"] for b in card["body"])


async def test_Should_RenderTeamsMarkdownSafely_When_TextHasLinksAndCardFunctions(tmp_path):
    fake = FakeWorkflow()
    assert (await notifier(tmp_path, fake).send(briefing())).ok
    texts = [b["text"] for b in blocks(fake)]
    assert "Resumo com **negrito**." in texts
    assert "_Fontes:_ [G1 (vídeo)](https://g1.globo.com/b) · x" in texts
    assert not any("javascript:" in t or "{{" in t or t.startswith("#") for t in texts)
    assert "---" not in "".join(texts) and "_Feito pelo Herald_" in texts


def test_Should_ConvertHeraldMarkdown_When_FormattingForTeams():
    assert to_teams_markdown("**a** *b* [c](https://x.y)") == "**a** _b_ [c](https://x.y)"
    assert to_teams_markdown("[d](ftp://x.y)") == "d"


async def test_Should_SplitIntoCardsUnder28KB_When_BriefingIsLong(tmp_path):
    fake = FakeWorkflow()
    long_md = "# Herald\n\n" + "".join(
        f"## Seção {s}\n\n"
        + "".join(f"### Notícia {s}.{i}\n\n" + "texto " * 300 + "\n\n" for i in range(4))
        for s in range(10)
    )
    n = notifier(tmp_path, fake)
    res = await n.send(briefing(long_md))
    assert res.ok, res.detail
    assert len(fake.requests) > 1 and max(fake.sizes) <= 28 * 1024
    assert n.sleeps == [1.0] * (len(fake.requests) - 1)  # paced so flows post in order
    # whole sections stay together while they fit: every card after the first opens a section
    for msg in fake.requests[1:]:
        assert msg["attachments"][0]["content"]["body"][0].get("separator") is True
    headings = [b["text"] for b in blocks(fake) if b.get("separator")]
    assert headings == [f"Seção {s}" for s in range(10)]


async def test_Should_SplitASection_When_ItAloneExceedsTheLimit(tmp_path):
    fake = FakeWorkflow()
    huge = "# Herald\n\n## Única\n\n" + "".join(
        f"### N{i}\n\n" + "palavra " * 800 + "\n\n" for i in range(12)
    )
    huge += "linha longa\n" * 4000
    res = await notifier(tmp_path, fake, interval_s=0).send(briefing(huge))
    assert res.ok, res.detail
    assert len(fake.requests) > 2 and max(fake.sizes) <= 28 * 1024


async def test_Should_RetryHonoringRetryAfter_When_Throttled(tmp_path):
    fake = FakeWorkflow(script=["throttled"])
    n = notifier(tmp_path, fake)
    assert (await n.send(briefing())).ok
    assert len(fake.requests) == 2 and n.sleeps == [5.0]


async def test_Should_RetryConnectErrors_When_RequestNeverLeft(tmp_path):
    fake = FakeWorkflow(script=["connect_error"])
    n = notifier(tmp_path, fake)
    assert (await n.send(briefing())).ok
    assert len(fake.requests) == 2 and n.sleeps == [1.0]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("bad_gateway", "HTTP 502 BadGateway"),
        ("html_body", "HTTP 503: <html>Service Unavailable"),
        ("read_timeout", "may have been posted"),
    ],
)
async def test_Should_NotRetry_When_TheFlowMayAlreadyHavePosted(tmp_path, reply, expected):
    fake = FakeWorkflow(script=[reply])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and expected in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("bad_schema", "HTTP 400 TriggerInputSchemaMismatch"),
        ("bad_sig", "HTTP 401 DirectApiAuthorizationRequired"),
        ("flow_deleted", "HTTP 404 WorkflowNotFound"),
        ("too_large", "HTTP 413 RequestEntityTooLarge"),
        ("redirect", "HTTP 302"),
    ],
)
async def test_Should_ReportClearErrorWithoutSecret_When_WebhookRejects(tmp_path, reply, expected):
    fake = FakeWorkflow(script=[reply])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and expected in res.detail
    assert SIG not in res.detail and len(fake.requests) == 1 and n.sleeps == []


async def test_Should_GiveUpAfterBoundedRetries_When_AlwaysThrottled(tmp_path):
    fake = FakeWorkflow(script=["throttled"] * 5)
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert (
        not res.ok and "WorkflowRequestsThrottled" in res.detail and "gave up after 3" in res.detail
    )
    assert len(fake.requests) == 3


@pytest.mark.parametrize(
    "url",
    [
        "https://contoso.webhook.office.com/webhookb2/abc@def/IncomingWebhook/123/456",
        "https://outlook.office.com/webhook/abc/IncomingWebhook/123/456",
    ],
)
async def test_Should_RefuseWithHint_When_UrlIsARetiredOffice365Connector(tmp_path, url):
    fake = FakeWorkflow()
    res = await notifier(tmp_path, fake, webhook_url=url).send(briefing())
    assert not res.ok and "Workflows" in res.detail and fake.requests == []


async def test_Should_RefuseWithoutSending_When_UrlIsNotHttps(tmp_path):
    fake = FakeWorkflow()
    res = await notifier(tmp_path, fake, webhook_url="http://example.com/hook").send(briefing())
    assert not res.ok and "https" in res.detail and fake.requests == []


async def test_Should_PostAlertByDefault_When_RunFails(tmp_path):
    fake = FakeWorkflow()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[CONF])
    (res,) = await alert_all(ctx, date(2026, 11, 30), "Herald run failed: boom")
    assert res.ok
    assert [b["text"] for b in blocks(fake)] == ["Herald run failed: boom"]


async def test_Should_NotAlert_When_AlertsDisabled(tmp_path):
    fake = FakeWorkflow()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[{**CONF, "alerts": False}])
    assert await alert_all(ctx, date(2026, 11, 30), "boom") == []


def test_Should_RejectPayloadsTeamsWouldNotRender_When_CheckingTheContract():
    def msg(**block):
        card = {"type": "AdaptiveCard", "version": "1.4", "body": [block]}
        attachment = {
            "contentType": "application/vnd.microsoft.card.adaptive",
            "contentUrl": None,
            "content": card,
        }
        return {"type": "message", "attachments": [attachment]}

    assert VALIDATOR.is_valid(msg(type="TextBlock", text="ok", wrap=True))
    assert not VALIDATOR.is_valid(msg(type="TextBlock", text="## heading", wrap=True))
    assert not VALIDATOR.is_valid(msg(type="TextBlock", text="{{DATE(x)}}", wrap=True))
    assert not VALIDATOR.is_valid(msg(type="TextBlock", text="", wrap=True))
    legacy = {"@type": "MessageCard", "@context": "http://schema.org/extensions", "text": "x"}
    assert not VALIDATOR.is_valid(legacy)
