"""ntfy and Pushover notifiers against contract-checked fakes (no live network)."""

from datetime import date

import pytest

from herald.models import Brief, BriefText, SourceRef
from herald.notify import Briefing, alert_all
from herald.notify.push import NtfyNotifier, PushoverNotifier, summary
from tests.conftest import FAKE_SECRETS, make_ctx
from tests.fakes.ntfy import VALIDATOR as NTFY_CONTRACT
from tests.fakes.ntfy import FakeNtfy
from tests.fakes.pushover import VALIDATOR as PUSHOVER_CONTRACT
from tests.fakes.pushover import FakePushover

DAY = date(2026, 11, 30)
NTFY = {"type": "ntfy", "enabled": True, "topic": "herald-test-7f3a"}
APP_TOKEN = FAKE_SECRETS.alnum(30)  # Pushover format: 30 letters and digits
USER_KEY = FAKE_SECRETS.alnum(30)
PUSHOVER = {"type": "pushover", "enabled": True, "token": APP_TOKEN, "user": USER_KEY}
ALERT = "**Herald: the 2026-11-30 briefing failed** (run x).\n\nRuntimeError: boom"


def brief(i: int, headline: str, score: float) -> Brief:
    return Brief(
        story_id=f"s{i}",
        profile="markets",
        score=score,
        text={
            "pt-BR": BriefText(headline=headline, summary="s"),
            "en": BriefText(headline=f"EN {headline}", summary="s"),
        },
        sources=[SourceRef(name="G1", url="https://g1.globo.com")],
    )


BRIEFS = [
    brief(1, "Terceira", 6),
    brief(2, "Copom mantém\n\tSelic      em 15%", 9),
    brief(3, "Segunda", 8),
    brief(4, "Quarta", 5),
]


def briefing(lang="pt-BR", briefs=BRIEFS) -> Briefing:
    return Briefing(DAY, lang, "# Herald", briefs, "Herald")


def make(cls, tmp_path, fake, conf, base_url=None):
    ctx = make_ctx(tmp_path, fake.transport())
    ctx.cfg.site.base_url = base_url
    n = cls(conf, ctx)
    n.sleeps = []

    async def sleep(s: float) -> None:
        n.sleeps.append(s)

    n.sleep = sleep
    return n


def test_Should_SummarizeDateCountAndTop3ByScore_When_BuildingThePush():
    title, message, url = summary(briefing(), "https://me.github.io/herald/briefings/")
    assert title == "Seu Herald de segunda-feira, 30 de novembro de 2026 está pronto"
    assert message.splitlines() == [
        "4 notícias. Destaques:",
        "• Copom mantém Selic em 15%",
        "• Segunda",
        "• Terceira",
    ]
    assert url == "https://me.github.io/herald/briefings/2026-11-30.pt-BR.html"
    title, message, url = summary(briefing("en", BRIEFS[:1]), None)
    assert title == "Your Herald for Monday, November 30, 2026 is ready"
    assert message == "1 story:\n• EN Terceira" and url is None


# --- ntfy ---


async def test_Should_PublishJsonToServerRootWithClickUrl_When_SiteBaseUrlIsSet(tmp_path):
    fake = FakeNtfy()
    n = make(NtfyNotifier, tmp_path, fake, NTFY, "https://me.github.io/herald/briefings")
    res = await n.send(briefing())
    assert res.ok, res.detail
    (body,) = fake.requests
    assert body["topic"] == "herald-test-7f3a" and body["priority"] == 3
    assert body["title"].startswith("Seu Herald de segunda-feira")
    assert body["message"].startswith("4 notícias. Destaques:\n• Copom mantém Selic em 15%")
    assert body["click"] == "https://me.github.io/herald/briefings/2026-11-30.pt-BR.html"
    assert body["tags"] == ["newspaper"]


async def test_Should_OmitClick_When_SiteBaseUrlIsNotSet(tmp_path):
    fake = FakeNtfy()
    assert (await make(NtfyNotifier, tmp_path, fake, NTFY).send(briefing())).ok
    assert "click" not in fake.requests[0]


async def test_Should_UseSelfHostedServerAndBearerToken_When_Configured(tmp_path):
    fake = FakeNtfy(host="ntfy.example.org", token="tk_" + FAKE_SECRETS.alnum(29))
    conf = {**NTFY, "server": "https://ntfy.example.org/", "token": fake.token, "priority": 2}
    res = await make(NtfyNotifier, tmp_path, fake, conf).send(briefing())
    assert res.ok, res.detail
    assert fake.requests[0]["priority"] == 2


async def test_Should_SendNoAuthorization_When_TokenVariableDefaultsToEmpty(tmp_path):
    fake = FakeNtfy()  # asserts there is no Authorization header
    assert (await make(NtfyNotifier, tmp_path, fake, {**NTFY, "token": ""}).send(briefing())).ok


async def test_Should_RaiseMissingConfig_When_TokenVariableIsUnset(tmp_path):
    fake = FakeNtfy()
    n = make(NtfyNotifier, tmp_path, fake, {**NTFY, "token": "${NTFY_TOKEN}"})
    with pytest.raises(ValueError, match="ntfy token"):
        await n.send(briefing())


async def test_Should_RejectWithoutSending_When_TopicIsInvalid(tmp_path):
    fake = FakeNtfy()
    res = await make(NtfyNotifier, tmp_path, fake, {**NTFY, "topic": "my topic/x"}).send(briefing())
    assert not res.ok and "topic" in res.detail and fake.requests == []


async def test_Should_AlertByDefaultWithHighPriority_When_RunFails(tmp_path):
    fake = FakeNtfy()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[NTFY])
    (res,) = await alert_all(ctx, DAY, ALERT)
    assert res.ok, res.detail
    body = fake.requests[0]
    assert body["priority"] == 4 and body["tags"] == ["warning"]
    assert body["title"] == "Herald: a execução falhou"
    assert body["message"].startswith("Herald: the 2026-11-30 briefing failed (run x).")


async def test_Should_RetryHonoringRetryAfter_When_NtfyRateLimits(tmp_path):
    fake = FakeNtfy(script=["rate_limited", "unavailable"])
    n = make(NtfyNotifier, tmp_path, fake, NTFY)
    assert (await n.send(briefing())).ok
    assert len(fake.requests) == 3 and n.sleeps == [7.0, 2.0]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("unauthorized", "HTTP 401 (40101): unauthorized"),
        ("forbidden", "HTTP 403 (40301): forbidden"),
        ("redirect", "HTTP 302"),
    ],
)
async def test_Should_ReportNtfyErrorWithoutRetry_When_Rejected(tmp_path, reply, expected):
    token = "tk_" + FAKE_SECRETS.alnum(29)
    fake = FakeNtfy(token=token)
    n = make(NtfyNotifier, tmp_path, fake, {**NTFY, "token": token})
    fake.script = [reply]
    res = await n.send(briefing())
    assert not res.ok and expected in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []
    assert token not in res.detail and "herald-test-7f3a" not in res.detail


async def test_Should_NotRetry_When_TimeoutAfterPushWasSent(tmp_path):
    fake = FakeNtfy(script=["read_timeout"])
    n = make(NtfyNotifier, tmp_path, fake, NTFY)
    res = await n.send(briefing())
    assert not res.ok and "may have been delivered" in res.detail and len(fake.requests) == 1


async def test_Should_GiveUpAfterBoundedRetries_When_NtfyStaysUnavailable(tmp_path):
    fake = FakeNtfy(script=["unavailable"] * 5)
    n = make(NtfyNotifier, tmp_path, fake, NTFY)
    res = await n.send(briefing())
    assert not res.ok and "HTTP 503 (50301)" in res.detail
    assert "gave up after 3" in res.detail and n.sleeps == [1.0, 2.0]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [("server_error", "HTTP 500 (50001)"), ("html_body", "HTTP 502: <html>Bad Gateway")],
)
async def test_Should_NotRetry_When_NtfyFailsAfterMaybeDelivering(tmp_path, reply, expected):
    fake = FakeNtfy(script=[reply])
    n = make(NtfyNotifier, tmp_path, fake, NTFY)
    res = await n.send(briefing())
    assert not res.ok and expected in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []


@pytest.mark.parametrize(
    "server",
    ["http://ntfy.example.org", "http://8.8.8.8", "ftp://ntfy.example.org", "ntfy.example.org"],
)
async def test_Should_FailWithoutSending_When_NtfyServerWouldGetCleartextFromInternet(
    tmp_path, server
):
    fake = FakeNtfy()
    res = await make(NtfyNotifier, tmp_path, fake, {**NTFY, "server": server}).send(briefing())
    assert not res.ok and "https URL" in res.detail and fake.requests == []


@pytest.mark.parametrize(
    "server", ["http://localhost:8090", "http://192.168.1.20", "http://ntfy:80", "http://[::1]"]
)
async def test_Should_AllowPlainHttp_When_NtfyServerIsLocalOrPrivate(tmp_path, server):
    from urllib.parse import urlsplit

    fake = FakeNtfy(host=urlsplit(server).hostname)
    res = await make(NtfyNotifier, tmp_path, fake, {**NTFY, "server": server}).send(briefing())
    assert res.ok, res.detail


async def test_Should_CutMessageUnder4096Bytes_When_AlertIsHuge(tmp_path):
    fake = FakeNtfy()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[NTFY])
    (res,) = await alert_all(ctx, DAY, "falha çãõ " * 1000)
    assert res.ok, res.detail  # the fake checks the byte limits
    assert fake.requests[0]["message"].endswith("…")


def test_Should_RejectNtfyPayloadsBreakingLimits_When_CheckingTheContract():
    ok = {"topic": "herald", "title": "t", "message": "m", "priority": 3}
    assert NTFY_CONTRACT.is_valid(ok)
    assert not NTFY_CONTRACT.is_valid({**ok, "priority": 6})
    assert not NTFY_CONTRACT.is_valid({**ok, "topic": "a" * 65})
    assert not NTFY_CONTRACT.is_valid({**ok, "click": "javascript:alert(1)"})
    assert not NTFY_CONTRACT.is_valid({k: v for k, v in ok.items() if k != "topic"})


# --- Pushover ---


async def test_Should_PostFormWithTitleMessageAndUrl_When_SiteBaseUrlIsSet(tmp_path):
    fake = FakePushover()
    n = make(PushoverNotifier, tmp_path, fake, PUSHOVER, "https://me.github.io/herald/briefings")
    res = await n.send(briefing("en"))
    assert res.ok, res.detail
    (form,) = fake.requests
    assert form["token"] == APP_TOKEN and form["user"] == USER_KEY and form["priority"] == "0"
    assert form["title"] == "Your Herald for Monday, November 30, 2026 is ready"
    assert form["message"].startswith("4 stories. Top:\n• EN Copom mantém Selic em 15%")
    assert form["url"] == "https://me.github.io/herald/briefings/2026-11-30.en.html"
    assert form["url_title"] == "Open the briefing"


async def test_Should_OmitUrl_When_SiteBaseUrlIsNotSet(tmp_path):
    fake = FakePushover()
    assert (await make(PushoverNotifier, tmp_path, fake, PUSHOVER).send(briefing())).ok
    assert "url" not in fake.requests[0] and "url_title" not in fake.requests[0]


async def test_Should_TruncateToPushoverLimits_When_HeadlinesAreLong(tmp_path):
    fake = FakePushover()
    many = [brief(i, "Manchete " + "x" * 600, 9 - i) for i in range(3)]
    res = await make(PushoverNotifier, tmp_path, fake, PUSHOVER).send(briefing(briefs=many))
    assert res.ok, res.detail
    msg = fake.requests[0]["message"]
    assert len(msg) <= 1024 and all(len(line) <= 202 for line in msg.splitlines())


async def test_Should_AlertByDefaultWithHighPriority_When_PushoverRunFails(tmp_path):
    fake = FakePushover()
    conf = {**PUSHOVER, "device": "phone", "sound": "siren"}
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[conf])
    (res,) = await alert_all(ctx, DAY, ALERT)
    assert res.ok, res.detail
    form = fake.requests[0]
    assert form["priority"] == "1" and form["title"] == "Herald: a execução falhou"
    assert form["device"] == "phone" and form["sound"] == "siren"
    assert "**" not in form["message"]


async def test_Should_CapPriorityBelowEmergency_When_ConfiguredAs2(tmp_path):
    fake = FakePushover()
    n = make(PushoverNotifier, tmp_path, fake, {**PUSHOVER, "priority": 2})
    assert (await n.send(briefing())).ok
    assert fake.requests[0]["priority"] == "1"  # 2 would need retry/expire receipts


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("bad_user", "HTTP 400: user identifier is invalid"),
        ("bad_token", "HTTP 400: application token is invalid"),
        ("quota", "HTTP 429: application has exceeded its monthly message limit"),
    ],
)
async def test_Should_ReportPushoverErrorWithoutRetry_When_Rejected(tmp_path, reply, expected):
    fake = FakePushover(script=[reply])
    n = make(PushoverNotifier, tmp_path, fake, PUSHOVER)
    res = await n.send(briefing())
    assert not res.ok and expected in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []
    assert APP_TOKEN not in res.detail and USER_KEY not in res.detail


async def test_Should_WaitAtLeast5Seconds_When_PushoverReturns5xx(tmp_path):
    fake = FakePushover(script=["server_error", "server_error"])
    n = make(PushoverNotifier, tmp_path, fake, PUSHOVER)
    assert (await n.send(briefing())).ok
    assert len(fake.requests) == 3 and n.sleeps == [5.0, 5.0]


async def test_Should_RejectWithoutSending_When_KeysAreMalformed(tmp_path):
    fake = FakePushover()
    n = make(PushoverNotifier, tmp_path, fake, {**PUSHOVER, "user": "not-a-key"})
    res = await n.send(briefing())
    assert not res.ok and "30 of [A-Za-z0-9]" in res.detail and fake.requests == []


async def test_Should_NotAlert_When_PushAlertsDisabled(tmp_path):
    fake = FakePushover()
    confs = [{**PUSHOVER, "alerts": False}, {**NTFY, "alerts": False}]
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=confs)
    assert await alert_all(ctx, DAY, "boom") == []


def test_Should_RejectPushoverPayloadsBreakingLimits_When_CheckingTheContract():
    ok = {"token": APP_TOKEN, "user": USER_KEY, "message": "x" * 1024, "title": "t" * 250}
    assert PUSHOVER_CONTRACT.is_valid(ok)
    assert not PUSHOVER_CONTRACT.is_valid({**ok, "message": "x" * 1025})
    assert not PUSHOVER_CONTRACT.is_valid({**ok, "title": "t" * 251})
    assert not PUSHOVER_CONTRACT.is_valid({**ok, "url": "https://x/" + "a" * 510})
    assert not PUSHOVER_CONTRACT.is_valid({**ok, "url_title": "Open"})  # needs url
    assert not PUSHOVER_CONTRACT.is_valid({**ok, "priority": "2"})
