"""Dutch, Polish, Turkish, Indonesian, Japanese and Korean: dates, plurals, the output
budget, bot codes, and the email and site templates."""

import re
from datetime import date
from email.header import decode_header, make_header
from pathlib import Path

import pytest

from herald import i18n
from herald.bot.commands import Commands
from herald.i18n import long_date, short_date
from herald.notify import Briefing
from herald.notify.email import EmailNotifier
from herald.notify.email_html import to_email_html
from herald.notify.push import summary
from herald.notify.whatsapp import TEMPLATE_LANGUAGES
from herald.onboarding import all_categories
from herald.pipeline.enrich import language_groups
from herald.preview import sample_data
from herald.site import publish_site
from herald.store import Store
from tests.conftest import make_config, make_ctx

BETA = ["nl", "pl", "tr", "id", "ja", "ko"]
ROOT = Path(__file__).resolve().parents[1]
SAMPLE = sample_data()
CONF = {"from": "Herald <herald@example.com>", "smtp_host": "smtp.example.com"}


# ---- words --------------------------------------------------------------------------------


def test_Should_WriteNativeDates_When_TheLanguageIsInBeta():
    d = date(2026, 11, 30)
    assert [long_date(d, lang) for lang in BETA] == [
        "maandag 30 november 2026",
        "poniedziałek, 30 listopada 2026",  # the month in the genitive
        "30 Kasım 2026 Pazartesi",
        "Senin, 30 November 2026",
        "2026年11月30日（月）",
        "2026년 11월 30일 월요일",
    ]
    assert [short_date(date(2026, 1, 5), lang) for lang in BETA] == [
        "ma 05-01", "pon. 05.01", "05.01 Pzt", "Sen 05/01", "1/5（月）", "1/5(월)",
    ]  # fmt: skip


def test_Should_AvoidCountedNouns_When_WritingPolish():
    """1 źródło, 2 źródła, 5 źródeł: the counts line puts the numbers after the labels, and the
    push title keeps the weekday in the nominative."""
    line = i18n.RENDER["pl"]["counts"]
    for n in (1, 2, 5, 22):
        assert line.format(stories=n, items=n, sources=n) == (
            f"Wybrane wiadomości: {n}. Przejrzane publikacje: {n}, źródła: {n}."
        )
    b = Briefing(date(2026, 12, 2), "pl", "# x", SAMPLE.briefs, "x")
    title, message, _ = summary(b, None)
    assert title == "Twój Herald jest gotowy: środa, 2 grudnia 2026"
    assert message.startswith("3 wiadomości. Najważniejsze:\n• Bank centralny Brazylii")


def test_Should_KeepNamesApart_When_CategoriesAreTranslated(tmp_path):
    """The bot tells a subscriber's sections apart by their translated title."""
    cfg = make_config(tmp_path)
    cfg.profiles.dir = str(ROOT / "profiles")
    cats = all_categories(cfg)
    for lang in i18n.LANGUAGES:
        names = [p.name(lang) for p in cats.values()] + [i18n.RENDER[lang]["upcoming"]]
        assert len(set(names)) == len(names), lang


# ---- bot ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("typed", "lang"),
    [("nl", "nl"), ("PL", "pl"), ("tr", "tr"), ("id", "id"), ("ja", "ja"), ("jp", "ja"),
     ("ko", "ko"), ("kr", "ko")],
)  # fmt: skip
def test_Should_SwitchLanguage_When_TheUserTypesAShortCode(tmp_path, typed, lang):
    cfg = make_config(tmp_path, output={"languages": ["en", *BETA]})
    store = Store(":memory:")
    bot = Commands(cfg, store, "telegram")
    bot.handle("1", "/start", "en")
    bot.handle("1", "/start confirm", "en")
    reply = bot.handle("1", f"/lang {typed}").markdown
    assert reply == i18n.BOT[lang]["lang_set"].format(lang=lang)
    assert "/lang en|nl|pl|tr|id|ja|ko" in bot.handle("1", "/help").markdown
    store.close()


def test_Should_GreetInTheClientLanguage_When_TelegramSendsARegionalCode(tmp_path):
    bot = Commands(make_config(tmp_path, output={"languages": BETA}), Store(":memory:"), "telegram")
    assert bot.handle("1", "/start", "ja-JP").markdown.startswith("**Herald**は、")
    assert bot.handle("2", "/start", "tr-TR").markdown.startswith("**Herald** her gün")


@pytest.mark.parametrize("lang", ["ja", "ko"])
def test_Should_KeepCommandsTappable_When_TheScriptHasNoSpaces(lang):
    """Telegram links `/stop` only when no letter touches it: `/stopで` would be plain text."""
    for key, text in i18n.BOT[lang].items():
        for m in re.finditer(r"/[a-z]+", text):
            around = text[m.start() - 1 : m.start()] + text[m.end() : m.end() + 1]
            assert not re.search(r"\w", around), (key, m[0], around)


# ---- enrichment budget --------------------------------------------------------------------


def test_Should_LeaveMoreRoom_When_AScriptNeedsMoreTokens():
    assert language_groups(["ja", "ko", "en"], 8000) == [["ja", "ko", "en"]]
    assert language_groups(["en", "ja", "ko"], 4000) == [["en", "ja"], ["ko"]]
    assert language_groups(list(i18n.LANGUAGES), 8000) == [
        ["pt-BR", "en", "es", "fr", "it", "de"],
        ["nl", "pl", "tr", "id"],
        ["ja", "ko"],
    ]
    assert language_groups(["ja", "ko"], 1000) == [["ja"], ["ko"]]


# ---- email and site -----------------------------------------------------------------------


def email(tmp_path, lang: str):
    b = Briefing(
        SAMPLE.day, lang, SAMPLE.markdown[lang], SAMPLE.briefs, f"Herald — {long_date(SAMPLE.day, lang)}"
    )  # fmt: skip
    return EmailNotifier(CONF, make_ctx(tmp_path)).build(b, "a@example.com", "T")


@pytest.mark.parametrize(
    ("lang", "font"), [("ja", "'Hiragino Mincho ProN'"), ("ko", "'Nanum Myeongjo'")]
)
def test_Should_UseNativeFontsWithoutItalics_When_EmailingJapaneseOrKorean(tmp_path, lang, font):
    html = email(tmp_path, lang).get_body(("html",)).get_content()
    assert f'<html lang="{lang}"' in html
    assert f'<table role="presentation" class="hb" lang="{lang}"' in html  # Gmail drops <html>
    assert font in html and "font-style:italic" not in html and "<em>" not in html
    assert SAMPLE.briefs[0].text[lang].headline in html
    assert ("word-break:keep-all" in html) == (lang == "ko")


def test_Should_LeaveCaseAlone_When_EmailingInTurkish(tmp_path):
    html = email(tmp_path, "tr").get_body(("html",)).get_content()
    assert "text-transform" not in html  # clients without `lang` would print PIYASALARI
    assert "text-transform:uppercase" in to_email_html("## Markets", lang="en")


@pytest.mark.parametrize("lang", BETA)
def test_Should_SendAReadableSubject_When_ItIsNotAscii(tmp_path, lang):
    msg = email(tmp_path, lang)
    head = msg.as_bytes().split(b"\n\n", 1)[0].decode("ascii")  # nothing raw in the headers
    raw = re.search(r"(?m)^Subject: (.*(?:\n[ \t].*)*)", head).group(1)
    assert str(make_header(decode_header(raw))) == f"Herald — {long_date(SAMPLE.day, lang)}"
    assert all(len(word) <= 75 for word in raw.split()), raw  # RFC 2047 limit


@pytest.mark.parametrize("lang", ["ja", "ko", "tr"])
def test_Should_MarkLanguageAndFonts_When_PublishingTheSite(tmp_path, lang):
    cfg = make_config(tmp_path, site={"enabled": True, "base_url": "https://example.com/b"})
    publish_site(cfg, SAMPLE.day, {lang: SAMPLE.markdown[lang], "en": SAMPLE.markdown["en"]})
    root = cfg.path(cfg.site.dir)
    page = (root / f"2026-11-30.{lang}.html").read_text(encoding="utf-8")
    assert f'<html lang="{lang}">' in page and i18n.SITE[lang]["archive"] in page
    assert ":lang(ja) { --serif: \"Source Serif 4\", Georgia, 'Hiragino Mincho ProN'" in page
    index = (root / "index.html").read_text(encoding="utf-8")
    assert f'<p class="meta" lang="{lang}">{i18n.SITE[lang]["feeds"]}' in index
    feed = (root / lang / "feed.xml").read_text(encoding="utf-8")
    assert f"<language>{lang}</language>" in feed
    assert SAMPLE.briefs[0].text[lang].headline in feed


def test_Should_NameAMetaTemplateLanguage_When_ALanguageIsSupported():
    assert set(TEMPLATE_LANGUAGES) == set(i18n.LANGUAGES)
