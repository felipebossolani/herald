"""WhatsApp Cloud API notifier against a contract-checked fake Graph API (no live network)."""

from datetime import date

import pytest

from herald.models import Brief, BriefText, SourceRef
from herald.notify import Briefing, alert_all
from herald.notify.markup import to_whatsapp
from herald.notify.whatsapp import WhatsAppNotifier
from tests.conftest import make_ctx
from tests.fakes.whatsapp import FakeGraph

CONF = {
    "type": "whatsapp",
    "enabled": True,
    "phone_number_id": "106540352242922",
    "access_token": "fake-whatsapp-token-for-tests",
    "recipients": ["+5511999990000"],
    "template": "herald_daily",
}
MD = "# Herald\n\n## Mercados\n\n### Copom mantém Selic\n\nResumo com **negrito**.\n\n*Fontes:* [G1](https://g1.globo.com/b)"


def brief(i: int, headline: str, score: float) -> Brief:
    return Brief(
        story_id=f"s{i}",
        profile="markets",
        score=score,
        text={"pt-BR": BriefText(headline=headline, summary="s")},
        sources=[SourceRef(name="G1", url="https://g1.globo.com")],
    )


def briefing(briefs=None, md=MD) -> Briefing:
    if briefs is None:
        briefs = [
            brief(1, "Terceira", 6),
            brief(2, "Copom mantém\n\tSelic      em 15%", 9),
            brief(3, "Segunda", 8),
            brief(4, "Quarta", 5),
        ]
    return Briefing(date(2026, 11, 30), "pt-BR", md, briefs, "Herald — 30/11")


def notifier(tmp_path, fake: FakeGraph, **conf) -> WhatsAppNotifier:
    ctx = make_ctx(tmp_path, fake.transport())
    n = WhatsAppNotifier({**CONF, **conf}, ctx)
    n.sleeps = []

    async def sleep(s: float) -> None:
        n.sleeps.append(s)

    n.sleep = sleep
    return n


async def test_Should_SendApprovedTemplateWithDateCountAndTop3_When_ModeTemplate(tmp_path):
    fake = FakeGraph()
    res = await notifier(tmp_path, fake).send(briefing())
    assert res.ok, res.detail
    (msg,) = fake.requests
    assert msg["to"] == "+5511999990000" and msg["type"] == "template"
    tpl = msg["template"]
    assert tpl["name"] == "herald_daily" and tpl["language"] == {"code": "pt_BR"}
    params = [p["text"] for p in tpl["components"][0]["parameters"]]
    assert params == [
        "segunda-feira, 30 de novembro de 2026",
        "4",
        "Copom mantém Selic em 15%",
        "Segunda",
        "Terceira",
    ]
    assert len(tpl["components"]) == 1  # no site.base_url: no URL button
    assert sum(len(p) for p in params) < 1024


async def test_Should_OmitUrlButton_When_NotOptedInEvenWithSiteBaseUrl(tmp_path):
    fake = FakeGraph()
    n = notifier(tmp_path, fake)
    n.ctx.cfg.site.base_url = "https://me.github.io/herald/"
    assert (await n.send(briefing())).ok
    assert len(fake.requests[0]["template"]["components"]) == 1


async def test_Should_FailWithoutSending_When_UrlButtonHasNoSiteBaseUrl(tmp_path):
    fake = FakeGraph()
    res = await notifier(tmp_path, fake, url_button=True).send(briefing())
    assert not res.ok and "site.base_url" in res.detail and fake.requests == []


async def test_Should_SendOnlyThePageSuffix_When_UrlButtonOptedIn(tmp_path):
    fake = FakeGraph()
    n = notifier(tmp_path, fake, url_button=True)
    n.ctx.cfg.site.base_url = "https://me.github.io/herald/"
    assert (await n.send(briefing())).ok
    button = fake.requests[0]["template"]["components"][1]
    assert button == {
        "type": "button",
        "sub_type": "url",
        "index": "0",
        "parameters": [{"type": "text", "text": "2026-11-30.pt-BR.html"}],
    }


async def test_Should_TruncateAndPadParams_When_TitlesAreLongOrFew(tmp_path):
    fake = FakeGraph()
    long = "Manchete " + "x" * 400
    res = await notifier(tmp_path, fake).send(briefing([brief(1, long, 9)]))
    assert res.ok
    params = [p["text"] for p in fake.requests[0]["template"]["components"][0]["parameters"]]
    assert len(params[2]) == 180 and params[2].endswith("…")
    assert params[1] == "1" and params[3:] == ["—", "—"]


async def test_Should_UseConfiguredLanguageCodeAndApiVersion(tmp_path):
    fake = FakeGraph(version="v25.0")
    n = notifier(tmp_path, fake, api_version="v25.0", template_languages={"pt-BR": "pt_PT"})
    assert (await n.send(briefing())).ok
    assert fake.requests[0]["template"]["language"]["code"] == "pt_PT"


async def test_Should_SendFullBriefingChunkedUnder4096_When_ModeText(tmp_path):
    fake = FakeGraph()
    long_md = MD + "".join(f"\n\n### Story {i}\n\n" + "texto " * 200 for i in range(12))
    n = notifier(tmp_path, fake, mode="text", recipients=["+5511999990000", "+14155550100"])
    res = await n.send(briefing(md=long_md))
    assert res.ok, res.detail
    per_recipient = len(fake.requests) // 2
    assert per_recipient > 1
    assert all(m["type"] == "text" and len(m["text"]["body"]) <= 4096 for m in fake.requests)
    assert all(m["text"]["preview_url"] is False for m in fake.requests)
    assert fake.requests[0]["text"]["body"].startswith("*Herald*")


def test_Should_UseWhatsAppFormatting_When_ConvertingMarkdown():
    out = to_whatsapp(MD)
    assert "*Copom mantém Selic*" in out and "*negrito*" in out
    assert "_Fontes:_ G1 (https://g1.globo.com/b)" in out and "#" not in out


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("reengage", "#131047) re-engagement required"),
        ("undeliverable", "#131026) undeliverable"),
        ("token_expired", "#190) access token expired"),
        ("not_allowed", "#131030) recipient not in the allowed list"),
        ("no_template", "#132001) template does not exist"),
        ("bad_params", "#132018) template parameter validation error"),
    ],
)
async def test_Should_ReportClearMetaError_When_RequestIsRejected(tmp_path, reply, expected):
    fake = FakeGraph(script=[reply])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and expected in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []  # no retry on client errors
    assert "5511999990000" not in res.detail and "fake-whatsapp-token-for-tests" not in res.detail


async def test_Should_RetryHonoringRetryAfter_When_RateLimited(tmp_path):
    fake = FakeGraph(script=["rate_limited", "unavailable"])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert res.ok, res.detail
    assert len(fake.requests) == 3 and n.sleeps == [7.0, 2.0]


async def test_Should_GiveUpAfterBoundedRetries_When_ThroughputKeepsFailing(tmp_path):
    fake = FakeGraph(script=["throughput"] * 5)
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and "#130429) rate limit" in res.detail and "gave up after 3" in res.detail
    assert len(fake.requests) == 3 and n.sleeps == [1.0, 2.0]


async def test_Should_KeepSendingToOthers_When_OneRecipientFails(tmp_path):
    fake = FakeGraph(script=["undeliverable"])
    n = notifier(tmp_path, fake, recipients=["+5511999990000", "+14155550100"])
    res = await n.send(briefing())
    assert not res.ok and res.detail.startswith("1/2 delivered") and len(fake.requests) == 2


async def test_Should_RejectWithoutSending_When_RecipientIsNotE164(tmp_path):
    fake = FakeGraph()
    res = await notifier(tmp_path, fake, recipients=["11 99999-0000"]).send(briefing())
    assert not res.ok and "E.164" in res.detail and fake.requests == []


async def test_Should_SendAlertAsText_When_AlertsEnabledWithoutAlertTemplate(tmp_path):
    fake = FakeGraph()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[{**CONF, "alerts": True}])
    results = await alert_all(ctx, date(2026, 11, 30), "Herald run failed: boom")
    assert [r.ok for r in results] == [True]
    assert fake.requests[0]["text"]["body"] == "Herald run failed: boom"


async def test_Should_SendAlertTemplate_When_AlertTemplateConfigured(tmp_path):
    fake = FakeGraph()
    conf = {**CONF, "alerts": True, "alert_template": "herald_alert"}
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[conf])
    text = "Herald run failed:\n\tboom\nreport: data/runs/x.json"
    results = await alert_all(ctx, date(2026, 11, 30), text, "boom")
    assert [r.ok for r in results] == [True], results
    (msg,) = fake.requests
    assert msg["type"] == "template" and msg["template"]["name"] == "herald_alert"
    params = [p["text"] for p in msg["template"]["components"][0]["parameters"]]
    assert params == [
        "segunda-feira, 30 de novembro de 2026",
        "Herald run failed: boom report: data/runs/x.json",
    ]


async def test_Should_ReportReengagement_When_TextAlertOutside24hWindow(tmp_path):
    fake = FakeGraph(script=["reengage"])
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[{**CONF, "alerts": True}])
    (res,) = await alert_all(ctx, date(2026, 11, 30), "boom")
    assert not res.ok and "#131047" in res.detail


async def test_Should_FailWithoutFollowing_When_GraphApiRedirects(tmp_path):
    fake = FakeGraph(script=["redirect"])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and "HTTP 302" in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []


async def test_Should_RetryConnectErrors_When_RequestNeverLeft(tmp_path):
    fake = FakeGraph(script=["connect_error"])
    n = notifier(tmp_path, fake)
    assert (await n.send(briefing())).ok
    assert len(fake.requests) == 2 and n.sleeps == [1.0]


async def test_Should_NotRetry_When_TimeoutAfterRequestWasSent(tmp_path):
    fake = FakeGraph(script=["read_timeout"])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and "ReadTimeout" in res.detail and "may have been delivered" in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []


@pytest.mark.parametrize("code", [2, 4, 80007, 131000, 131056, 133004])
async def test_Should_RetryWithBackoff_When_MetaCodeIsTransientEvenAsHttp400(tmp_path, code):
    fake = FakeGraph(script=[f"code_{code}", f"code_{code}"])
    n = notifier(tmp_path, fake)
    assert (await n.send(briefing())).ok
    assert len(fake.requests) == 3 and n.sleeps == [1.0, 2.0]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("list_body", "HTTP 400: "),
        ("string_error", "HTTP 500: "),
        ("html_body", "HTTP 502: <html>Bad Gateway"),
    ],
)
async def test_Should_ReportRawBody_When_ErrorBodyIsNotAGraphErrorObject(tmp_path, reply, expected):
    fake = FakeGraph(script=[reply] * 3)
    res = await notifier(tmp_path, fake).send(briefing())
    assert not res.ok and expected in res.detail


async def test_Should_NotAlert_When_AlertsNotOptedIn(tmp_path):
    fake = FakeGraph()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[CONF])
    assert await alert_all(ctx, date(2026, 11, 30), "boom") == []


def test_Should_RejectPayloadsBreakingMetaLimits_When_CheckingTheContract():
    from tests.fakes.whatsapp import VALIDATOR

    base = {"messaging_product": "whatsapp", "recipient_type": "individual", "to": "+5511999990000"}
    ok_text = {**base, "type": "text", "text": {"body": "x" * 4096}}
    assert VALIDATOR.is_valid(ok_text)
    assert not VALIDATOR.is_valid({**ok_text, "text": {"body": "x" * 4097}})
    assert not VALIDATOR.is_valid({**ok_text, "to": "5511999990000"})
    for bad in ("linha\nnova", "tab\there", "cinco     espaços", ""):
        tpl = {
            "name": "herald_daily",
            "language": {"code": "pt_BR"},
            "components": [{"type": "body", "parameters": [{"type": "text", "text": bad}]}],
        }
        assert not VALIDATOR.is_valid({**base, "type": "template", "template": tpl}), bad
