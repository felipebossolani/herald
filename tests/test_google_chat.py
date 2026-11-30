"""Google Chat notifier against a contract-checked fake space webhook (no live network)."""

from datetime import date

import pytest

from herald.notify import Briefing, alert_all
from herald.notify.google_chat import GoogleChatNotifier
from herald.notify.markup import to_card_html
from tests.conftest import make_ctx
from tests.fakes.google_chat import KEY, TOKEN, URL, VALIDATOR, FakeChat

CONF = {"type": "google_chat", "enabled": True, "webhook_url": URL}
MD = (
    "# Herald — 30 de novembro\n\n12 notícias de 300 itens.\n\n"
    "## Mercados\n\n### Copom mantém Selic\n\nResumo com **negrito** e <script>x</script> & cia.\n\n"
    "*Fontes:* [G1 \\[vídeo\\]](https://g1.globo.com/b?a=1&b=2) · [x](javascript:alert)\n\n"
    "## Agenda\n\n- 01/12 · BR · [PIB](https://ibge.gov.br)\n- 02/12 · US · Payroll\n\n"
    "---\n*Feito pelo Herald*\n"
)


def briefing(md=MD, lang="pt-BR") -> Briefing:
    return Briefing(date(2026, 11, 30), lang, md, [], "Herald — 30/11")


def notifier(tmp_path, fake: FakeChat, **conf) -> GoogleChatNotifier:
    n = GoogleChatNotifier({**CONF, **conf}, make_ctx(tmp_path, fake.transport()))
    n.sleeps = []

    async def sleep(s: float) -> None:
        n.sleeps.append(s)

    n.sleep = sleep
    return n


def cards(fake: FakeChat) -> list[dict]:
    return [c["card"] for r in fake.requests for c in r["cardsV2"]]


async def test_Should_PostOneCardPerSectionInTheDaysThread_When_BriefingFits(tmp_path):
    fake = FakeChat()
    res = await notifier(tmp_path, fake).send(briefing())
    assert res.ok and res.detail == "1 message(s), 3 card(s)"
    (msg,) = fake.requests
    assert msg["thread"] == {"threadKey": "herald-2026-11-30"}
    assert msg["fallbackText"] == "Herald — 30/11"
    titles = [c["header"]["title"] for c in cards(fake)]
    assert titles == ["Herald — 30 de novembro", "Mercados", "Agenda"]
    assert fake.params[0]["messageReplyOption"] == "REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD"


async def test_Should_RenderSafeCardHtml_When_TextHasMarkupAndLinks(tmp_path):
    fake = FakeChat()
    assert (await notifier(tmp_path, fake).send(briefing())).ok
    texts = [w["textParagraph"]["text"] for c in cards(fake) for w in c["sections"][0]["widgets"]]
    assert "<b>Copom mantém Selic</b>" in texts
    assert "Resumo com <b>negrito</b> e &lt;script&gt;x&lt;/script&gt; &amp; cia." in texts
    assert '<i>Fontes:</i> <a href="https://g1.globo.com/b?a=1&amp;b=2">G1 [vídeo]</a> · x' in texts
    assert '• 01/12 · BR · <a href="https://ibge.gov.br">PIB</a><br>• 02/12 · US · Payroll' in texts
    assert "<i>Feito pelo Herald</i>" in texts
    assert not any("javascript" in t or "---" in t for t in texts)


def test_Should_KeepOnlyHttpLinks_When_ConvertingToCardHtml():
    assert to_card_html("[a](https://x.y) [b](data:text/html,x)") == '<a href="https://x.y">a</a> b'


async def test_Should_SplitUnder32000Bytes_When_BriefingIsLong(tmp_path):
    fake = FakeChat()
    long_md = "# Herald\n\n" + "".join(
        f"## Seção {s}\n\n"
        + "".join(f"### Notícia {s}.{i}\n\n" + "texto " * 300 + "\n\n" for i in range(4))
        for s in range(12)
    )
    n = notifier(tmp_path, fake)
    res = await n.send(briefing(long_md))
    assert res.ok, res.detail
    assert len(fake.requests) > 1 and max(fake.sizes) <= 32_000
    assert n.sleeps == [1.1] * (len(fake.requests) - 1)  # 1 request per second per space
    assert {r["thread"]["threadKey"] for r in fake.requests} == {"herald-2026-11-30"}
    assert fake.requests[0]["fallbackText"].endswith(f"(1/{len(fake.requests)})")
    assert len({p["requestId"] for p in fake.params}) == len(fake.requests)
    titles = [c["header"]["title"] for c in cards(fake)]
    assert titles == [f"Seção {s}" for s in range(12)]  # an empty title card is skipped


async def test_Should_SplitACard_When_ItExceeds100WidgetsOrTheByteBudget(tmp_path):
    fake = FakeChat()
    many = "# Herald\n\n## Única\n\n" + "".join(f"Parágrafo {i}.\n\n" for i in range(150))
    many += "palavra " * 9000
    res = await notifier(tmp_path, fake, interval_s=0).send(briefing(many))
    assert res.ok, res.detail
    assert all(len(c["sections"][0]["widgets"]) <= 100 for c in cards(fake))
    assert max(fake.sizes) <= 32_000 and len(cards(fake)) >= 3


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("read_timeout", "ReadTimeout"),
        ("unavailable", "HTTP 503 UNAVAILABLE"),
        ("html_body", "HTTP 502: <html>Bad Gateway"),
    ],
)
async def test_Should_NotRetry_When_TheMessageMayAlreadyBePosted(tmp_path, reply, expected):
    fake = FakeChat(script=[reply])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and expected in res.detail and "may have been delivered" in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []


@pytest.mark.parametrize(
    ("script", "sleeps"),
    [
        (["rate_limited"], [3.0]),
        (["connect_error"], [1.0]),
    ],
)
async def test_Should_RetryWithTheSameRequestId_When_RateLimitedOrNotConnected(
    tmp_path, script, sleeps
):
    fake = FakeChat(script=list(script))
    n = notifier(tmp_path, fake)
    assert (await n.send(briefing())).ok
    assert n.sleeps == sleeps and len({p["requestId"] for p in fake.params}) == 1
    assert len(fake.created) == 1


async def test_Should_GiveUpAfterBoundedRetries_When_AlwaysRateLimited(tmp_path):
    fake = FakeChat(script=["rate_limited"] * 5)
    res = await notifier(tmp_path, fake).send(briefing())
    assert not res.ok and "HTTP 429 RESOURCE_EXHAUSTED" in res.detail
    assert "gave up after 3" in res.detail and len(fake.requests) == 3


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        ("invalid", "HTTP 400 INVALID_ARGUMENT (Chat rejected the message)"),
        ("bad_token", "HTTP 401 UNAUTHENTICATED (check the webhook key and token)"),
        ("forbidden", "HTTP 403 PERMISSION_DENIED"),
        ("redirect", "HTTP 302"),
    ],
)
async def test_Should_ReportClearErrorWithoutSecrets_When_ChatRejects(tmp_path, reply, expected):
    fake = FakeChat(script=[reply])
    n = notifier(tmp_path, fake)
    res = await n.send(briefing())
    assert not res.ok and expected in res.detail
    assert KEY not in res.detail and TOKEN not in res.detail
    assert len(fake.requests) == 1 and n.sleeps == []


async def test_Should_RefuseWithoutSending_When_UrlIsNotHttps(tmp_path):
    fake = FakeChat()
    url = "http://chat.googleapis.com/v1/spaces/A/messages?key=k&token=t"
    res = await notifier(tmp_path, fake, webhook_url=url).send(briefing())
    assert not res.ok and "https" in res.detail and fake.requests == []


async def test_Should_KeepBothLanguagesInOneThread_When_SentTheSameDay(tmp_path):
    fake = FakeChat()
    n = notifier(tmp_path, fake)
    assert (await n.send(briefing(lang="pt-BR"))).ok
    assert (await n.send(briefing(lang="en"))).ok
    assert fake.requests[0]["thread"] == fake.requests[1]["thread"]
    assert fake.params[0]["requestId"] != fake.params[1]["requestId"]


async def test_Should_PostAlertInTheDaysThreadByDefault_When_RunFails(tmp_path):
    fake = FakeChat()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[CONF])
    (res,) = await alert_all(ctx, date(2026, 11, 30), "Herald run failed: <boom>")
    assert res.ok
    (card,) = cards(fake)
    assert card["header"]["title"] == "Herald"
    assert card["sections"][0]["widgets"][0]["textParagraph"]["text"] == (
        "Herald run failed: &lt;boom&gt;"
    )
    assert fake.requests[0]["thread"] == {"threadKey": "herald-2026-11-30"}


async def test_Should_NotAlert_When_AlertsDisabled(tmp_path):
    fake = FakeChat()
    ctx = make_ctx(tmp_path, fake.transport(), notifiers=[{**CONF, "alerts": False}])
    assert await alert_all(ctx, date(2026, 11, 30), "boom") == []


def test_Should_RejectPayloadsChatWouldDrop_When_CheckingTheContract():
    def msg(text: str, widgets: int = 1) -> dict:
        ws = [{"textParagraph": {"text": text}}] * widgets
        card = {"header": {"title": "t"}, "sections": [{"widgets": ws}]}
        return {"cardsV2": [{"cardId": "c", "card": card}]}

    assert VALIDATOR.is_valid(msg('<b>ok</b> <a href="https://x.y">l</a><br><i>i</i>'))
    assert not VALIDATOR.is_valid(msg("<script>x</script>"))
    assert not VALIDATOR.is_valid(msg('<a href="javascript:x">l</a>'))
    assert not VALIDATOR.is_valid(msg("ok", widgets=101))
    assert not VALIDATOR.is_valid({"cardsV2": []})
    assert not VALIDATOR.is_valid({})
