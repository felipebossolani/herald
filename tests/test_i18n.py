"""Output languages: config validation, the translation tables, enrichment in six languages,
rendering per language and per-channel `languages`."""

import json
import string
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from herald import i18n
from herald.bot.commands import Commands
from herald.config import Config
from herald.models import Story
from herald.notify import NOTIFIERS, Briefing, DeliveryResult, Notifier, deliver_all
from herald.notify.email import EmailNotifier
from herald.notify.push import summary
from herald.onboarding import all_categories, render_list
from herald.pipeline.enrich import enrich, language_groups
from herald.pipeline.render import long_date, render, short_date
from herald.pipeline.report import format_report
from herald.pipeline.run import RunResult
from herald.store import Store
from tests.conftest import FIXTURES, FakeLLM, make_config, make_ctx, make_item

SIX = ["pt-BR", "en", "es", "fr", "it", "de"]
REPLY = json.loads((FIXTURES / "ai" / "enrichment_six_languages.json").read_text())
ROOT = Path(__file__).resolve().parents[1]


def fields(text: str) -> set[str]:
    return {f for _, f, _, _ in string.Formatter().parse(text) if f}


# ---- config -------------------------------------------------------------------------------


def test_Should_KeepPortugueseAndEnglish_When_OutputLanguagesAreNotSet():
    out = Config().output
    assert out.languages == ["pt-BR", "en"] and out.primary == "pt-BR"


def test_Should_RejectUnknownCode_When_ConfiguringOutputLanguages():
    with pytest.raises(ValidationError, match="unknown language 'pt'"):
        Config.model_validate({"output": {"languages": ["pt", "en"]}})
    with pytest.raises(ValidationError, match="duplicate"):
        Config.model_validate({"output": {"languages": ["es", "es"]}})
    with pytest.raises(ValidationError, match="not in output.languages"):
        Config.model_validate({"output": {"languages": ["es"], "primary": "pt-BR"}})


def test_Should_UseFirstLanguageAsPrimary_When_PrimaryIsNotSet():
    cfg = Config.model_validate({"output": {"languages": ["de", "fr"]}})
    assert cfg.output.primary == "de"


def test_Should_RejectUnknownCode_When_ANotifierPicksItsLanguages():
    with pytest.raises(ValidationError, match=r"notifiers\[0\].languages: unknown language 'ES'"):
        Config.model_validate({"notifiers": [{"type": "slack", "languages": ["ES"]}]})


# ---- tables -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "table",
    ["RENDER", "SITE", "PUSH", "ALERT", "BOT", "EMAIL_FOOTER", "EMAIL_CONFIRM", "PROMPT_NAMES"],
)
def test_Should_TranslateEveryString_When_ALanguageIsSupported(table):
    t = getattr(i18n, table)
    assert set(t) == set(i18n.LANGUAGES)
    for lang in i18n.LANGUAGES:
        if isinstance(t["en"], dict):
            assert set(t[lang]) == set(t["en"]), lang
            for key, text in t["en"].items():
                assert t[lang][key].strip(), (lang, key)
                assert fields(t[lang][key]) == fields(text), (lang, key)
        elif isinstance(t["en"], tuple):
            assert [fields(x) for x in t[lang]] == [fields(x) for x in t["en"]], lang
        else:
            assert t[lang].strip()


def test_Should_NameEveryRegionAndCategory_When_ALanguageIsSupported(tmp_path):
    for region, names in i18n.REGIONS.items():
        assert set(names) == set(i18n.LANGUAGES), region
    cfg = make_config(tmp_path)
    cfg.profiles.dir = str(ROOT / "profiles")
    for pid, prof in all_categories(cfg).items():
        missing = set(i18n.LANGUAGES) - set(prof.names)
        assert not missing, f"{pid} has no name in {sorted(missing)}"


def test_Should_WriteNativeDates_When_RenderingEachLanguage():
    d = date(2026, 11, 30)
    assert [long_date(d, lang) for lang in SIX] == [
        "segunda-feira, 30 de novembro de 2026",
        "Monday, November 30, 2026",
        "lunes, 30 de noviembre de 2026",
        "lundi 30 novembre 2026",
        "lunedì 30 novembre 2026",
        "Montag, 30. November 2026",
    ]
    assert long_date(date(2026, 12, 1), "fr") == "mardi 1er décembre 2026"
    assert [short_date(d, lang) for lang in SIX] == [
        "seg 30/11",
        "Mon Nov 30",
        "lun 30/11",
        "lun 30/11",
        "lun 30/11",
        "Mo 30.11.",
    ]


# ---- enrichment ---------------------------------------------------------------------------


class SixLanguageLLM(FakeLLM):
    """Replies with the recorded six-language entry, limited to the keys the prompt asks for."""

    async def complete(self, system: str, user: str, **kw):
        c = await super().complete(system, user, **kw)
        keys = json.loads("[" + system.split("Keys: ")[1].split(". Each")[0] + "]")
        c.text = json.dumps({k: REPLY[k] for k in keys}, ensure_ascii=False)
        return c


def story(title="Copom mantém Selic em 15%"):
    it = make_item(title)
    s = Story(id="s1", primary=it, members=[it])
    s.profile, s.score = "markets", 9
    return s


async def test_Should_WriteSixLanguagesInOneCall_When_OutputBudgetFits(tmp_path):
    ctx = make_ctx(tmp_path, output={"languages": SIX})
    ctx.writer = SixLanguageLLM()
    briefs = await enrich(ctx, [story()])
    assert len(ctx.writer.calls) == 1
    system = ctx.writer.calls[0][0]
    assert "Spanish (es), French (fr), Italian (it), German (de)" in system
    assert list(briefs[0].text) == SIX
    assert briefs[0].text["de"].headline == REPLY["de"]["headline"]
    report = format_report(ctx.stats)
    assert "output  pt-BR, en, es, fr, it, de  (1 enrichment call per story)" in report


async def test_Should_SplitLanguagesAcrossCalls_When_OutputBudgetIsSmall(tmp_path):
    ctx = make_ctx(tmp_path, output={"languages": SIX})
    ctx.cfg.ai.enrichment.max_tokens = 2400  # two languages per call
    ctx.writer = SixLanguageLLM()
    briefs = await enrich(ctx, [story()])
    assert len(ctx.writer.calls) == 3
    assert set(briefs[0].text) == set(SIX)
    assert ctx.stats.ai["enrichment"].calls == 3  # every call is metered and priced
    assert "(3 enrichment calls per story)" in format_report(ctx.stats)


def test_Should_KeepOneCall_When_ConfiguredWithTheDefaultBudget():
    assert language_groups(["pt-BR", "en"], 8000) == [["pt-BR", "en"]]
    assert language_groups(SIX, 8000) == [SIX]
    assert language_groups(SIX, 1000) == [[x] for x in SIX]


# ---- rendering ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lang", "expected"),
    [
        ("pt-BR", ["## Mercados", "**Por que importa:**", "*Fontes:*", "segunda-feira"]),
        ("en", ["## Markets", "**Why it matters:**", "*Sources:*", "Monday"]),
        ("es", ["## Mercados", "**Por qué importa:**", "*Fuentes:*", "lunes, 30 de noviembre"]),
        ("fr", ["## Marchés", "**Pourquoi c'est important:**", "*Sources:*", "lundi 30"]),
        ("it", ["## Mercati", "**Perché conta:**", "*Fonti:*", "lunedì 30 novembre"]),
        ("de", ["## Märkte", "**Warum das wichtig ist:**", "*Quellen:*", "Montag, 30."]),
    ],
)
async def test_Should_RenderLabelsAndText_When_RenderingEachLanguage(tmp_path, lang, expected):
    ctx = make_ctx(tmp_path, output={"languages": SIX})
    ctx.writer = SixLanguageLLM()
    briefs = await enrich(ctx, [story()])
    md = render(date(2026, 11, 30), lang, briefs, ctx.profiles, [], ctx.stats)
    for text in expected + [REPLY[lang]["headline"], i18n.RENDER[lang]["footer"]]:
        assert text in md, (lang, text)


def test_Should_ListRegionsInTheChosenLanguage_When_ListingCategories(tmp_path):
    cfg = make_config(tmp_path)
    cfg.profiles.dir = str(ROOT / "profiles")
    cats = all_categories(cfg)
    listing = render_list(cats, list(cats), "de")
    assert "Brasilien" in listing and "Brasilianische Märkte" in listing


# ---- channels -----------------------------------------------------------------------------


class Recorder(Notifier):
    type = "i18n_recorder"
    sent: list[Briefing] = []

    async def send(self, briefing: Briefing) -> DeliveryResult:
        Recorder.sent.append(briefing)
        return DeliveryResult(self.type, True)


async def test_Should_DeliverEachChannelItsOwnLanguages_When_SeveralAreConfigured(
    tmp_path, monkeypatch
):
    monkeypatch.setitem(NOTIFIERS, Recorder.type, Recorder)
    ctx = make_ctx(
        tmp_path,
        output={"languages": SIX, "primary": "es"},
        notifiers=[
            {"type": "i18n_recorder", "enabled": True, "languages": ["fr", "de"]},
            {"type": "i18n_recorder", "enabled": True},  # no languages: the primary one
        ],
    )
    Recorder.sent = []
    md = {lang: f"# {lang}" for lang in SIX}
    await deliver_all(ctx, date(2026, 11, 30), RunResult(ctx.stats, markdown=md))
    assert [(b.lang, b.title) for b in Recorder.sent] == [
        ("fr", "Herald — lundi 30 novembre 2026"),
        ("de", "Herald — Montag, 30. November 2026"),
        ("es", "Herald — lunes, 30 de noviembre de 2026"),
    ]


def test_Should_LocalizePushAndEmail_When_TheTargetLanguageIsItalian(tmp_path):
    from herald.models import Brief, BriefText, SourceRef

    b = Brief(
        story_id="s1",
        profile="markets",
        score=9,
        text={"it": BriefText(**REPLY["it"])},
        sources=[SourceRef(name="BCB", url="https://www.bcb.gov.br/")],
    )
    title, message, _ = summary(Briefing(date(2026, 11, 30), "it", "# x", [b], "x"), None)
    assert title == "Il tuo Herald di lunedì 30 novembre 2026 è pronto"
    assert message.startswith("1 notizia:\n• La banca centrale brasiliana")
    conf = {"from": "Herald <herald@example.com>", "smtp_host": "smtp.example.com"}
    msg = EmailNotifier(conf, make_ctx(tmp_path)).build(
        Briefing(date(2026, 11, 30), "it", "# Herald", [b], "Herald"), "a@example.com", "tok"
    )
    assert "Annulla l'iscrizione" in msg.get_body(("html",)).get_content()


def test_Should_ReplyInSubscriberLanguage_When_BotOffersSixLanguages(tmp_path):
    cfg = make_config(tmp_path, output={"languages": SIX})
    store = Store(":memory:")
    bot = Commands(cfg, store, "telegram")
    assert "/lang pt|en|es|fr|it|de" in bot.handle("1", "/help", "fr").markdown
    start = bot.handle("1", "/start", "fr-FR").markdown
    assert start.startswith("**Herald** envoie chaque jour")
    assert "Abonnement confirmé" in bot.handle("1", "/start confirm", "fr-FR").markdown
    assert bot.handle("1", "/lang it").markdown == "Lingua impostata: it."
    assert store.chat_subscriber("telegram", "1")["language"] == "it"
    assert bot.handle("1", "/today").markdown == "Non è ancora stato pubblicato nessun briefing."
    store.close()
