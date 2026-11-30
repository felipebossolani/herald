"""Matrix notifier against a contract-checked fake homeserver (no live network)."""

from datetime import date

import pytest

from herald.notify import Briefing, alert_all
from herald.notify.matrix import MatrixNotifier, txn_id
from tests.conftest import make_ctx
from tests.fakes.matrix import VALIDATOR, FakeHomeserver

CONF = {
    "type": "matrix",
    "enabled": True,
    "homeserver": "https://matrix.example.org/",
    "access_token": "fake-matrix-token-for-tests",
    "room_id": "!cURbafjkfsMDVwdRDQ:example.org",
}
DAY = date(2026, 11, 30)
MD = (
    "# Herald\n\n## Mercados\n\n### Copom mantém Selic\n\nResumo com **negrito** e <script>x</script>."
    "\n\n*Fontes:* [G1](https://g1.globo.com/b)"
)


def briefing(md=MD, lang="pt-BR") -> Briefing:
    return Briefing(DAY, lang, md, [], "Herald — 30/11")


def notifier(tmp_path, fake: FakeHomeserver, **conf) -> MatrixNotifier:
    n = MatrixNotifier({**CONF, **conf}, make_ctx(tmp_path, fake.transport()))
    n.sleeps = []

    async def sleep(s: float) -> None:
        n.sleeps.append(s)

    n.sleep = sleep
    return n


async def test_Should_SendHtmlAndPlainTextMessage_When_BriefingIsShort(tmp_path):
    fake = FakeHomeserver()
    res = await notifier(tmp_path, fake).send(briefing())
    assert res.ok, res.detail
    (event,) = fake.requests
    assert event["msgtype"] == "m.text" and event["format"] == "org.matrix.custom.html"
    assert "<h3>Copom mantém Selic</h3>" in event["formatted_body"]
    assert "<strong>negrito</strong>" in event["formatted_body"]
    assert '<a href="https://g1.globo.com/b">G1</a>' in event["formatted_body"]
    assert "&lt;script&gt;" in event["formatted_body"]  # feed text never becomes markup
    assert event["body"].startswith("Herald\n\nMercados")
    assert "G1 (https://g1.globo.com/b)" in event["body"] and "**" not in event["body"]


async def test_Should_ChunkUnderSizeLimitWithStableTxnIds_When_BriefingIsLong(tmp_path):
    fake = FakeHomeserver()
    long_md = MD + "".join(f"\n\n### Notícia {i}\n\n" + "ação " * 400 for i in range(20))
    n = notifier(tmp_path, fake)
    res = await n.send(briefing(long_md))
    assert res.ok, res.detail
    assert len(fake.requests) > 2  # the fake asserts every body is <= 32 KiB
    assert len(set(fake.txn_ids)) == len(fake.txn_ids)
    first = list(fake.txn_ids)
    assert all(t.startswith("herald.2026-11-30.pt-BR.") for t in first)
    await n.send(briefing(long_md))  # a rerun with the same text reuses the same ids
    assert fake.txn_ids[len(first) :] == first
    assert len(fake.events) == len(first)  # and the homeserver stored nothing twice


async def test_Should_ShrinkChunks_When_MultibyteTextWouldExceedTheByteBudget(tmp_path):
    fake = FakeHomeserver()
    heavy = "".join(f"\n\n### Notícia {i}\n\n" + "çãõé " * 600 for i in range(12))
    assert (await notifier(tmp_path, fake).send(briefing(heavy))).ok
    assert len(fake.requests) > 3  # every one passed the fake's 32 KiB check


def test_Should_ChangeTxnId_When_DayLanguagePartOrTextDiffers():
    base = txn_id(DAY, "pt-BR", 1, "texto")
    assert base == txn_id(DAY, "pt-BR", 1, "texto")
    others = [
        txn_id(date(2026, 12, 1), "pt-BR", 1, "texto"),
        txn_id(DAY, "en", 1, "texto"),
        txn_id(DAY, "pt-BR", 2, "texto"),
        txn_id(DAY, "pt-BR", 1, "outro texto"),
    ]
    assert base not in others and len(set(others)) == 4


async def test_Should_RetryWithSameTxnId_When_TimeoutAfterRequestWasSent(tmp_path):
    fake = FakeHomeserver(script=["read_timeout"])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert res.ok, res.detail
    assert len(fake.requests) == 2 and fake.txn_ids[0] == fake.txn_ids[1]
    assert len(fake.events) == 1 and n.sleeps == [1.0]  # delivered once


async def test_Should_HonorRetryAfterMs_When_RateLimited(tmp_path):
    fake = FakeHomeserver(script=["rate_limited", "server_error"])
    n = notifier(tmp_path, fake)
    assert (await n.send(briefing())).ok
    assert len(fake.requests) == 3 and n.sleeps == [2.0, 2.0]


async def test_Should_PreferRetryAfterHeader_When_RateLimitedWithBoth(tmp_path):
    fake = FakeHomeserver(script=["rate_limited_header"])
    n = notifier(tmp_path, fake)
    assert (await n.send(briefing())).ok
    assert n.sleeps == [5.0]


async def test_Should_GiveUpAfterBoundedRetries_When_ServerKeepsFailing(tmp_path):
    fake = FakeHomeserver(script=["server_error"] * 5)
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and "HTTP 500 M_UNKNOWN" in res.detail and "gave up after 3" in res.detail
    assert len(fake.requests) == 3 and n.sleeps == [1.0, 2.0]


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("forbidden", "HTTP 403 M_FORBIDDEN not allowed to post"),
        ("unknown_token", "HTTP 401 M_UNKNOWN_TOKEN access token not recognised"),
        ("missing_token", "HTTP 401 M_MISSING_TOKEN"),
        ("too_large", "HTTP 413 M_TOO_LARGE"),
        ("redirect", "HTTP 302"),
    ],
)
async def test_Should_ReportClearErrorWithoutRetry_When_RequestIsRejected(
    tmp_path, reply, expected
):
    fake = FakeHomeserver(script=[reply])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and expected in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []
    assert "fake-matrix-token-for-tests" not in res.detail


async def test_Should_ReportRawBody_When_ErrorIsNotAMatrixError(tmp_path):
    fake = FakeHomeserver(script=["html_body"] * 3)
    res = await notifier(tmp_path, fake).send(briefing())
    assert not res.ok and "HTTP 502: <html>Bad Gateway" in res.detail


@pytest.mark.parametrize(
    ("conf", "expected"),
    [
        ({"room_id": "#herald:example.org"}, "room ID"),
        ({"homeserver": "matrix.example.org"}, "https URL"),
        ({"homeserver": "http://matrix.example.org"}, "https URL"),  # token in cleartext
        ({"homeserver": "http://8.8.8.8:8008"}, "https URL"),
    ],
)
async def test_Should_FailWithoutSending_When_ConfigIsInvalid(tmp_path, conf, expected):
    fake = FakeHomeserver()
    res = await notifier(tmp_path, fake, **conf).send(briefing())
    assert not res.ok and expected in res.detail and fake.requests == []


@pytest.mark.parametrize(
    "homeserver",
    [
        "http://localhost:6167",
        "http://127.0.0.1:6167",
        "http://[::1]:6167",
        "http://192.168.1.20:8008",
        "http://10.0.0.5",
        "http://herald-conduit:6167",
        "http://matrix.home.internal",
    ],
)
async def test_Should_AllowPlainHttp_When_HomeserverIsLocalOrPrivate(tmp_path, homeserver):
    from urllib.parse import urlsplit

    fake = FakeHomeserver(host=urlsplit(homeserver).hostname)
    res = await notifier(tmp_path, fake, homeserver=homeserver).send(briefing())
    assert res.ok, res.detail


async def test_Should_AcceptRoomIdWithoutServerPart_When_RoomVersionIs12(tmp_path):
    room = "!w6cZJoMxsbWl3wcx5YR5gAb6Q1NPr6Q5PvcbbskQKQk"
    fake = FakeHomeserver(room_id=room)
    assert (await notifier(tmp_path, fake, room_id=room).send(briefing())).ok


async def test_Should_RaiseMissingConfig_When_TokenVariableIsUnset(tmp_path):
    fake = FakeHomeserver()
    with pytest.raises(ValueError, match="matrix access_token"):
        await notifier(tmp_path, fake, access_token="${MATRIX_TOKEN}").send(briefing())


async def test_Should_AlertByDefault_When_RunFails(tmp_path):
    fake = FakeHomeserver()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[CONF])
    results = await alert_all(ctx, DAY, "**Herald: the 2026-11-30 briefing failed**\n\nboom")
    assert [r.ok for r in results] == [True]
    assert (
        "<strong>Herald: the 2026-11-30 briefing failed</strong>"
        in (fake.requests[0]["formatted_body"])
    )


async def test_Should_NotAlert_When_AlertsDisabled(tmp_path):
    fake = FakeHomeserver()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[{**CONF, "alerts": False}])
    assert await alert_all(ctx, DAY, "boom") == []


def test_Should_RejectEventsBreakingTheContract():
    ok = {
        "msgtype": "m.text",
        "body": "x",
        "format": "org.matrix.custom.html",
        "formatted_body": "<p>x</p>",
    }
    assert VALIDATOR.is_valid(ok)
    assert not VALIDATOR.is_valid({**ok, "msgtype": "m.notice"})
    assert not VALIDATOR.is_valid({**ok, "body": ""})
    assert not VALIDATOR.is_valid({**ok, "formatted_body": "<SCRIPT>x</script>"})
    assert not VALIDATOR.is_valid({k: v for k, v in ok.items() if k != "format"})
