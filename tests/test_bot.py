"""Interactive chat bot: the platform-neutral command core, the Telegram long-polling adapter
against a fake Bot API, and personalized daily delivery to bot subscribers."""

import asyncio
import json
import sqlite3
from datetime import UTC, date, datetime, timedelta

import httpx
import pytest

from herald.bot import telegram as bot_tg
from herald.bot.commands import Commands, enabled_categories, parse, personalize
from herald.cli import main as cli_main
from herald.notify import Briefing
from herald.notify import telegram as tg
from herald.notify.telegram import TelegramNotifier
from herald.store import Store
from tests.conftest import make_config, make_ctx
from tests.fakes.telegram import FakeBotAPI, body, recorded_updates, validator

PT = """# Herald — segunda-feira, 30 de novembro de 2026

2 destaques selecionados de 40 notícias em 10 fontes.

## Mercados

### Copom mantém Selic

Resumo.

## Tecnologia

### Novo modelo de IA

Resumo.

## Agenda

- seg 30/11 · BR · Focus

---
*Gerado pelo Herald.*
"""
EN = PT.replace("Mercados", "Markets").replace("Tecnologia", "Technology")
MARKETS = PT.replace("## Tecnologia\n\n### Novo modelo de IA\n\nResumo.\n\n", "")  # an edition


@pytest.fixture
def cfg(tmp_path):
    cfg = make_config(tmp_path)
    out = tmp_path / "data" / "briefings"
    out.mkdir(parents=True)
    (out / "2026-11-29.pt-BR.md").write_text("# old")
    (out / "2026-11-30.pt-BR.md").write_text(PT)
    (out / "2026-11-30.en.md").write_text(EN)
    return cfg


@pytest.fixture
def store():
    s = Store(":memory:")
    yield s
    s.close()


@pytest.fixture
def bot(cfg, store):
    return Commands(cfg, store, "telegram", privacy_url="https://example.org/privacy")


def subscribe(bot, chat="1", hint="pt-br"):
    bot.handle(chat, "/start", hint)
    return bot.handle(chat, "/start confirm", hint)


def confirmed(store, chat_id, lang):
    store.request_chat("telegram", chat_id, lang)
    assert store.subscribe_chat("telegram", chat_id, "telegram /start")


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    waits = []

    async def fake_sleep(seconds):
        waits.append(seconds)

    monkeypatch.setattr(tg, "_sleep", fake_sleep)
    monkeypatch.setattr(bot_tg, "BACKOFF_S", 0)
    return waits


# ---- command core ----------------------------------------------------------------------


def test_Should_ParseCommandAndArgs_When_TextHasBotMention():
    assert parse("/Follow@HeraldBot br-markets us") == ("follow", ["br-markets", "us"])
    assert parse("hello /start") is None
    assert parse("/") is None


def test_Should_IgnoreMessage_When_TextIsNotACommand(bot, store):
    assert bot.handle("1", "bom dia") is None
    assert store.chat_subscribers() == []


def test_Should_ExplainAndOfferConfirmButton_When_StartWithoutConfirm(bot, store):
    reply = bot.handle("1", "/start", "pt-br")
    assert "Para se inscrever" in reply.markdown and reply.buttons == ["/start confirm"]
    row = store.chat_subscriber("telegram", "1")
    assert row["status"] == "pending" and row["consent_at"] is None
    assert store.active_chat_subscribers("telegram", "pt-BR") == []


def test_Should_ShowConsentText_When_DeepLinkConfirmsWithoutStart(bot, store):
    reply = bot.handle("1", "/start confirm", "pt-br")  # t.me/<bot>?start=confirm
    assert "Para se inscrever" in reply.markdown and reply.buttons == ["/start confirm"]
    assert store.chat_subscriber("telegram", "1")["status"] == "pending"
    assert "Inscrição confirmada" in bot.handle("1", "/start confirm", "pt-br").markdown


def test_Should_RequireNewStart_When_PendingExpired(bot, store):
    bot.handle("1", "/start", "pt-br")
    old = (datetime.now(UTC) - timedelta(hours=25)).isoformat()
    store.subs.execute("UPDATE chat_subscribers SET created_at=?", (old,))
    assert "Para se inscrever" in bot.handle("1", "/start confirm").markdown
    assert store.chat_subscriber("telegram", "1")["status"] == "pending"
    store.subs.execute("UPDATE chat_subscribers SET created_at=?", (old,))
    assert store.prune_subscribers() == 1 and store.chat_subscribers() == []


def test_Should_StripMarkup_When_EchoingUserText(bot):
    subscribe(bot, hint="en")
    text = bot.handle("1", "/follow [x](https://evil.example) **b** <i>").markdown
    assert "Unknown category: xhttpsevilexample b i." in text
    assert all(c not in text.split(":", 1)[1] for c in "[]()*<>")


def test_Should_StoreConsent_When_StartConfirm(bot, store):
    reply = subscribe(bot)
    row = store.chat_subscriber("telegram", "1")
    assert "Inscrição confirmada" in reply.markdown
    assert row["status"] == "active" and row["language"] == "pt-BR" and row["categories"] == []
    assert row["consent_at"] and row["consent_source"] == "telegram /start"
    assert "já está inscrito" in bot.handle("1", "/start").markdown


def test_Should_ReplyInEnglish_When_TelegramLanguageIsEnglish(bot):
    assert "To subscribe" in bot.handle("2", "/start", "en").markdown
    assert "To subscribe" in bot.handle("3", "/start", "en-GB").markdown


def test_Should_FallBackToPrimaryLanguage_When_LanguageUnknown(bot):
    assert "Para se inscrever" in bot.handle("2", "/start", "de").markdown


def test_Should_ShowHelp_When_CommandUnknown(bot):
    reply = bot.handle("1", "/frobnicate", "en")
    assert reply.markdown.startswith("Unknown command.") and "/follow" in reply.markdown
    assert not bot.handle("1", "/help", "en").markdown.startswith("Unknown")


def test_Should_RequireSubscription_When_FollowBeforeStart(bot, store):
    assert "/start" in bot.handle("1", "/follow markets", "en").markdown
    assert "/start" in bot.handle("1", "/lang en", "en").markdown
    assert store.chat_subscriber("telegram", "1") is None


def test_Should_NarrowToCategory_When_FirstFollowWhileFollowingAll(bot, store):
    subscribe(bot)
    reply = bot.handle("1", "/follow markets")
    assert store.chat_subscriber("telegram", "1")["categories"] == ["markets"]
    assert "Mercados (markets)" in reply.markdown and "tech" not in reply.markdown


def test_Should_GoBackToEverything_When_FollowAll(bot, store):
    subscribe(bot)
    bot.handle("1", "/follow markets")
    bot.handle("1", "/follow all")
    assert store.chat_subscriber("telegram", "1")["categories"] == []


def test_Should_RemoveCategory_When_Unfollow(bot, store):
    subscribe(bot)
    bot.handle("1", "/unfollow tech")
    assert store.chat_subscriber("telegram", "1")["categories"] == ["markets"]


def test_Should_RefuseToUnfollow_When_LastCategory(bot, store):
    subscribe(bot)
    bot.handle("1", "/follow markets")
    assert "/stop" in bot.handle("1", "/unfollow markets").markdown
    assert store.chat_subscriber("telegram", "1")["categories"] == ["markets"]


def test_Should_RejectCategory_When_Unknown(bot, store):
    subscribe(bot)
    assert "desconhecida: crypto" in bot.handle("1", "/follow crypto").markdown
    assert "Uso: /follow" in bot.handle("1", "/follow").markdown


def test_Should_MarkFollowedCategories_When_ListingCategories(bot):
    assert "[" not in bot.handle("1", "/categories").markdown  # public list, no marks
    subscribe(bot)
    bot.handle("1", "/follow tech")
    text = bot.handle("1", "/categories").markdown
    assert "[ ] Mercados — markets" in text and "[x] Tecnologia — tech" in text
    assert "1 de 2" in text


def test_Should_SendLatestBriefingFilteredByCategories_When_Today(bot):
    subscribe(bot)
    bot.handle("1", "/follow markets")
    text = bot.handle("1", "/today").markdown
    assert "Copom" in text and "Novo modelo" not in text
    assert "## Agenda" in text and text.rstrip().endswith("*Gerado pelo Herald.*")


def test_Should_SendEveryEditionWithTheFollowedCategories_When_TheDayHasSeveral(bot, cfg):
    """With per-category times, /today brings every edition of the day in time order. One
    with none of the followed categories is left out, unless it carries the calendar."""
    out = cfg.path(cfg.data_dir) / "briefings"
    tech = "## Tecnologia\n\n### Novo modelo de IA\n\nResumo.\n\n"
    evening = (
        "# Herald — segunda-feira, 30 de novembro de 2026 · 20:00\n\n1 destaque.\n\n"
        f"{tech}---\n*Gerado pelo Herald.*\n"
    )
    (out / "2026-11-30.pt-BR.md").write_text(MARKETS)  # markets and the Agenda
    (out / "2026-11-30.2000.pt-BR.md").write_text(evening)
    (out / "2026-11-30.0700.pt-BR.md").write_text("# Herald · 07:00\n\n## Outra\n\n### Gol\n")

    whole = bot.handle("9", "/today").markdown
    assert whole.index("Copom") < whole.index("### Gol") < whole.index("Novo modelo")

    subscribe(bot)
    bot.handle("1", "/follow tech")
    text = bot.handle("1", "/today").markdown
    assert text.index("## Agenda") < text.index("Novo modelo")
    assert "Copom" not in text and "Gol" not in text
    assert "Nada nas suas categorias" not in text  # tech is there, in the 20:00 edition

    (out / "2026-11-30.2000.pt-BR.md").unlink()
    text = bot.handle("1", "/today").markdown
    assert "## Agenda" in text and "Nada nas suas categorias hoje" in text


def test_Should_SendWholeBriefing_When_NotSubscribed(bot):
    text = bot.handle("9", "/today", "en").markdown
    assert "## Markets" in text and "## Technology" in text


def test_Should_SayNoBriefing_When_NoneForLanguage(bot, cfg):
    for f in (cfg.path(cfg.data_dir) / "briefings").glob("*.en.md"):
        f.unlink()
    assert "No briefing" in bot.handle("9", "/today", "en").markdown


def test_Should_SwitchLanguage_When_LangEn(bot, store):
    subscribe(bot)
    assert bot.handle("1", "/lang en").markdown == "Language set: en."
    assert store.chat_subscriber("telegram", "1")["language"] == "en"
    assert "## Markets" in bot.handle("1", "/today").markdown
    assert "Usage: /lang pt|en" in bot.handle("1", "/lang fr").markdown


def test_Should_DescribeStoredData_When_Privacy(bot):
    text = bot.handle("1", "/privacy", "en").markdown
    assert "chat's id" in text and "https://example.org/privacy" in text


def test_Should_ExportEverythingStored_When_Export(bot):
    assert "Nothing is stored" in bot.handle("1", "/export", "en").markdown
    subscribe(bot, hint="en")
    text = bot.handle("1", "/export").markdown
    data = json.loads(text.split("\n\n", 1)[1])
    assert data["chat_id"] == "1" and data["channel"] == "telegram" and data["consent_at"]


def test_Should_KeepOptOutRecordThenPrune_When_Stop(bot, store):
    subscribe(bot)
    assert "cancelada" in bot.handle("1", "/stop").markdown
    row = store.chat_subscriber("telegram", "1")
    assert row["status"] == "unsubscribed" and row["unsubscribed_at"]
    assert store.active_chat_subscribers("telegram", "pt-BR") == []
    old = (datetime.now(UTC) - timedelta(days=31)).isoformat()
    store.subs.execute("UPDATE chat_subscribers SET unsubscribed_at=?", (old,))
    assert store.prune_subscribers() == 1 and store.chat_subscribers() == []


def test_Should_EraseEverything_When_Delete(bot, store):
    subscribe(bot)
    bot.handle("1", "/follow markets")
    assert "apagados" in bot.handle("1", "/delete").markdown
    assert store.chat_subscriber("telegram", "1") is None
    assert store.chat_subscribers() == []
    rows = store.subs.execute("SELECT * FROM chat_subscribers").fetchall()
    assert rows == []
    assert "Nada está guardado" in bot.handle("1", "/delete", "pt-br").markdown


def test_Should_KeepAgendaAndAddNote_When_NoSectionMatchesFollowedCategories(cfg):
    cats = enabled_categories(cfg)
    md = PT.replace("## Mercados\n\n### Copom mantém Selic\n\nResumo.\n\n", "")
    out = personalize(md, "pt-BR", ["markets"], cats, "*Nada hoje.*")
    assert "*Nada hoje.*" in out and "Novo modelo" not in out and "## Agenda" in out
    assert personalize(PT, "pt-BR", [], cats) == PT


# ---- contract --------------------------------------------------------------------------


def test_Should_MatchContract_When_ReadingRecordedResponses():
    assert not list(
        validator("getUpdatesResponse").iter_errors(json.loads(body("getUpdates.json")))
    )
    assert not list(
        validator("sendMessageResponse").iter_errors(json.loads(body("sendMessage.json")))
    )
    for name in ("400.json", "401.json", "403.json", "409.json", "429.json"):
        assert not list(validator("Response").iter_errors(json.loads(body(name)))), name


def test_Should_RejectDeprecatedField_When_ValidatingSendMessage():
    bad = {"chat_id": 1, "text": "x", "disable_web_page_preview": True}
    assert list(validator("sendMessageRequest").iter_errors(bad))
    assert list(validator("sendMessageRequest").iter_errors({"chat_id": 1, "text": "x" * 4097}))


# ---- Telegram adapter ------------------------------------------------------------------


async def run_poller(cfg, store, fake: FakeBotAPI, stop: asyncio.Event):
    fake.on_idle = stop.set
    commands = Commands(cfg, store, "telegram")
    async with httpx.AsyncClient(transport=fake.transport) as client:
        api = tg.TelegramAPI(client, "fake-telegram-token-for-tests", interval=0)
        await asyncio.wait_for(bot_tg.poll(api, commands, store, stop), 5)


async def test_Should_AnswerOnlyPrivateCommands_When_Polling(cfg, store):
    fake = FakeBotAPI(updates=[recorded_updates()])
    await run_poller(cfg, store, fake, asyncio.Event())
    sent = fake.sent
    assert [m["chat_id"] for m in sent] == ["5550001", "5550001"]  # group and note skipped
    assert sent[0]["reply_markup"]["keyboard"] == [[{"text": "/start confirm"}]]
    assert "Inscrição confirmada" in sent[1]["text"] and "reply_markup" not in sent[1]
    assert store.chat_subscriber("telegram", "5550001")["status"] == "active"
    assert store.chat_subscriber("telegram", "-1001234567890") is None
    first = fake.calls[0][1]
    assert first["allowed_updates"] == ["message"] and "offset" not in first


async def test_Should_PersistOffset_When_UpdatesProcessed(cfg, store):
    await run_poller(cfg, store, FakeBotAPI(updates=[recorded_updates()]), asyncio.Event())
    assert store.get_state("telegram.offset") == "870005"
    fake = FakeBotAPI()
    await run_poller(cfg, store, fake, asyncio.Event())  # a restart resumes from it
    assert fake.calls[0][1]["offset"] == 870005


async def test_Should_RetryAfterBackoff_When_GetUpdatesFails(cfg, store, no_sleep):
    update = recorded_updates()[:1]
    fake = FakeBotAPI(updates=[429, 502, update])
    await run_poller(cfg, store, fake, asyncio.Event())
    assert 3 in no_sleep  # retry_after from the 429 body
    assert len(fake.sent) == 1


async def test_Should_Stop_When_TokenRejected(cfg, store):
    with pytest.raises(ValueError, match="bot token"):
        await run_poller(cfg, store, FakeBotAPI(updates=[401]), asyncio.Event())


async def test_Should_Stop_When_AnotherPollerConflicts(cfg, store):
    with pytest.raises(ValueError, match="conflict"):
        await run_poller(cfg, store, FakeBotAPI(updates=[409]), asyncio.Event())


async def test_Should_KeepPolling_When_ReplyIsBlocked(cfg, store):
    fake = FakeBotAPI(updates=[recorded_updates()], send_script=[403])
    await run_poller(cfg, store, fake, asyncio.Event())
    assert len(fake.sent) == 2 and store.get_state("telegram.offset") == "870005"


async def test_Should_ExitCleanly_When_StopRequestedDuringLongPoll(cfg, store):
    stop = asyncio.Event()
    started = asyncio.Event()

    async def hanging(request):
        started.set()
        await asyncio.sleep(30)

    class Hang(httpx.AsyncBaseTransport):
        async def handle_async_request(self, request):
            return await hanging(request)

    commands = Commands(cfg, store, "telegram")
    async with httpx.AsyncClient(transport=Hang()) as client:
        task = asyncio.create_task(bot_tg.poll(tg.TelegramAPI(client, "T"), commands, store, stop))
        await started.wait()
        stop.set()
        await asyncio.wait_for(task, 2)
    assert store.get_state("telegram.offset") is None


def test_Should_RequireSubscribersMode_When_StartingBot(cfg):
    cfg.notifiers = [{"type": "telegram", "bot_token": "T", "chat_id": "1"}]
    with pytest.raises(ValueError, match="subscribers"):
        bot_tg.bot_conf(cfg)


def test_Should_ExportAndDeleteChatSubscriber_When_OperatorUsesCli(tmp_path, capsys):
    (tmp_path / "config.json").write_text(json.dumps({"data_dir": str(tmp_path / "data")}))
    s = Store(tmp_path / "data" / "herald.db")
    confirmed(s, "42", "en")
    s.close()
    args = ["--config", str(tmp_path / "config.json"), "subscribers"]
    assert cli_main([*args, "export", "telegram:42"]) == 0
    assert json.loads(capsys.readouterr().out)["chat_id"] == "42"
    assert cli_main([*args, "delete", "telegram:42"]) == 0
    assert capsys.readouterr().out.strip() == "deleted"
    assert cli_main([*args, "export", "telegram:42"]) == 0
    assert capsys.readouterr().out.strip() == "null"


# ---- daily delivery to subscribers -----------------------------------------------------


def briefing(lang="pt-BR"):
    md = PT if lang == "pt-BR" else EN
    return Briefing(date(2026, 11, 30), lang, md, [], "Herald")


def notifier_ctx(tmp_path, fake):
    ctx = make_ctx(tmp_path, fake.transport)
    store = ctx.store
    confirmed(store, "10", "pt-BR")
    confirmed(store, "20", "pt-BR")
    store.update_chat("telegram", "20", categories=["tech"])
    confirmed(store, "30", "en")
    confirmed(store, "40", "pt-BR")
    store.unsubscribe_chat("telegram", "40")
    return ctx


async def test_Should_SendPersonalizedBriefing_When_SubscribersMode(tmp_path):
    fake = FakeBotAPI()
    ctx = notifier_ctx(tmp_path, fake)
    n = TelegramNotifier({"bot_token": "fake-telegram-token-for-tests", "subscribers": True}, ctx)
    assert n.languages == ["pt-BR", "en"]
    res = await n.send(briefing())
    assert res.ok and res.detail == "2 subscribers"
    by_chat = {m["chat_id"]: m["text"] for m in fake.sent}
    assert set(by_chat) == {"10", "20"}  # en and unsubscribed chats skipped
    assert "Copom" in by_chat["10"] and "Novo modelo" in by_chat["10"]
    assert "Copom" not in by_chat["20"] and "Novo modelo" in by_chat["20"]
    assert all(m["link_preview_options"] == {"is_disabled": True} for m in fake.sent)


async def test_Should_SendNothing_When_AnEditionHasNoneOfTheSubscribersCategories(tmp_path):
    """An edition of `run --scheduled` covers some categories: a subscriber who follows none of
    them gets no message, instead of an empty one."""
    fake = FakeBotAPI()
    ctx = notifier_ctx(tmp_path, fake)
    ctx.profiles = {"markets": ctx.profiles["markets"]}
    ctx.stats.profiles = ["markets"]
    n = TelegramNotifier({"bot_token": "fake-telegram-token-for-tests", "subscribers": True}, ctx)
    no_calendar = briefing()
    no_calendar.markdown = MARKETS.replace("## Agenda\n\n- seg 30/11 · BR · Focus\n\n", "")

    res = await n.send(no_calendar)

    assert res.ok and res.detail == "1 subscribers"
    assert {m["chat_id"] for m in fake.sent} == {"10"}  # "20" follows only tech


async def test_Should_SendTheCalendarAlone_When_TheEditionCarryingItHasNoneOfTheirs(tmp_path):
    """The default edition carries the calendar: a subscriber who follows only a category of a
    later edition still gets it, without the "nothing in your categories" note."""
    fake = FakeBotAPI()
    ctx = notifier_ctx(tmp_path, fake)
    ctx.profiles = {"markets": ctx.profiles["markets"]}
    ctx.stats.profiles = ["markets"]
    n = TelegramNotifier({"bot_token": "fake-telegram-token-for-tests", "subscribers": True}, ctx)
    edition = briefing()
    edition.markdown = MARKETS

    res = await n.send(edition)

    assert res.ok and res.detail == "2 subscribers"
    tech_only = next(m["text"] for m in fake.sent if m["chat_id"] == "20")
    assert "Agenda" in tech_only and "Focus" in tech_only
    assert "Copom" not in tech_only and "Nada nas suas categorias" not in tech_only


async def test_Should_AlsoSendFullBriefingToChatId_When_ConfiguredWithSubscribers(tmp_path):
    fake = FakeBotAPI()
    ctx = notifier_ctx(tmp_path, fake)
    conf = {
        "bot_token": "fake-telegram-token-for-tests",
        "chat_id": "999",
        "languages": ["en"],
        "subscribers": True,
    }
    n = TelegramNotifier(conf, ctx)
    assert n.languages == ["pt-BR", "en"]  # every language a subscriber can pick
    res = await n.send(briefing("en"))
    assert res.ok and res.detail == "1 messages, 1 subscribers"
    assert [m["chat_id"] for m in fake.sent] == ["999", "30"]
    res = await n.send(briefing("pt-BR"))  # `languages` limits chat_id, not subscribers
    assert res.detail == "2 subscribers" and "999" not in [m["chat_id"] for m in fake.sent[2:]]


async def test_Should_UnsubscribeChat_When_UserBlockedTheBot(tmp_path):
    fake = FakeBotAPI(send_script=[403])
    ctx = notifier_ctx(tmp_path, fake)
    res = await TelegramNotifier(
        {"bot_token": "fake-telegram-token-for-tests", "subscribers": True}, ctx
    ).send(briefing())
    assert res.ok and res.detail == "1 subscribers"
    assert ctx.store.chat_subscriber("telegram", "10")["status"] == "unsubscribed"


async def test_Should_RetryAfter_When_RateLimitedDuringDelivery(tmp_path, no_sleep):
    fake = FakeBotAPI(send_script=[429, 400])
    ctx = notifier_ctx(tmp_path, fake)
    res = await TelegramNotifier(
        {"bot_token": "fake-telegram-token-for-tests", "subscribers": True}, ctx
    ).send(briefing())
    assert 3 in no_sleep
    assert not res.ok and res.detail == "1 subscribers, 1 failed"


async def test_Should_NeverAlertSubscribers_When_RunFails(tmp_path):
    fake = FakeBotAPI()
    ctx = notifier_ctx(tmp_path, fake)
    n = TelegramNotifier({"bot_token": "fake-telegram-token-for-tests", "subscribers": True}, ctx)
    res = await n.alert(date(2026, 11, 30), "run failed")
    assert res.ok and "skipped" in res.detail and fake.sent == []
    n.conf["chat_id"] = "999"
    await n.alert(date(2026, 11, 30), "run failed")
    assert [m["chat_id"] for m in fake.sent] == ["999"]


async def test_Should_StillDeliverToSubscribers_When_OperatorChatFails(tmp_path):
    fake = FakeBotAPI(send_script=[400])
    ctx = notifier_ctx(tmp_path, fake)
    conf = {"bot_token": "fake-telegram-token-for-tests", "chat_id": "999", "subscribers": True}
    res = await TelegramNotifier(conf, ctx).send(briefing())
    assert not res.ok and "chat not found" in res.detail and "2 subscribers" in res.detail
    assert [m["chat_id"] for m in fake.sent] == ["999", "10", "20"]


async def test_Should_SkipPerChatWait_When_NextMessageGoesToAnotherChat(no_sleep):
    fake = FakeBotAPI()
    long_md = "\n\n".join(f"### Story {i}\n\n" + "texto " * 150 for i in range(10))
    async with httpx.AsyncClient(transport=fake.transport) as client:
        api = tg.TelegramAPI(client, "fake-telegram-token-for-tests")
        parts = await api.send("1", long_md)
        no_sleep.clear()
        await api.send("2", "oi")  # another chat only waits for the global interval
    assert parts > 1 and all(w <= tg.SEND_INTERVAL for w in no_sleep)


async def test_Should_PaceMultiPartBriefing_When_SendingToOneChat(no_sleep):
    fake = FakeBotAPI()
    long_md = "\n\n".join(f"### Story {i}\n\n" + "texto " * 150 for i in range(10))
    async with httpx.AsyncClient(transport=fake.transport) as client:
        parts = await tg.TelegramAPI(client, "fake-telegram-token-for-tests").send("1", long_md)
    assert len(no_sleep) == parts - 1
    assert all(w > tg.CHAT_INTERVAL - 0.1 for w in no_sleep)


@pytest.mark.parametrize("status", [502, 500])
async def test_Should_NotResendMessage_When_ServerErrorAfterRequest(status):
    fake = FakeBotAPI(send_script=[status])
    async with httpx.AsyncClient(transport=fake.transport) as client:
        with pytest.raises(tg.TelegramError):
            await tg.TelegramAPI(client, "fake-telegram-token-for-tests").send("1", "oi")
    assert len(fake.sent) == 1


async def test_Should_NotResendMessage_When_ReadTimesOut():
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("timed out", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(tg.TelegramError):
            await tg.TelegramAPI(client, "fake-telegram-token-for-tests").send("1", "oi")
    assert len(calls) == 1


async def test_Should_ResendMessage_When_ConnectionFailedBeforeSending():
    fake = FakeBotAPI()
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("refused", request=request)
        return fake.handler(request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        assert await tg.TelegramAPI(client, "fake-telegram-token-for-tests").send("1", "oi") == 1
    assert len(calls) == 2


async def test_Should_BackOffAndContinue_When_ResponseIsNotJson(cfg, store, no_sleep):
    update = recorded_updates()[:1]
    fake = FakeBotAPI(updates=["badjson", update])
    await run_poller(cfg, store, fake, asyncio.Event())
    assert len(fake.sent) == 1 and store.get_state("telegram.offset") == "870002"


async def test_Should_RetryUpdate_When_StoreIsLocked(cfg, store, monkeypatch):
    real = store.set_state
    failures = [sqlite3.OperationalError("database is locked")]

    def flaky(key, value):
        if failures:
            raise failures.pop()
        real(key, value)

    monkeypatch.setattr(store, "set_state", flaky)
    update = recorded_updates()[:1]
    fake = FakeBotAPI(updates=[update, update])  # Telegram resends the unacknowledged update
    await run_poller(cfg, store, fake, asyncio.Event())
    assert store.get_state("telegram.offset") == "870002"
    assert fake.calls[-1][1]["offset"] == 870002
