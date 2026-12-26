"""Arabic, Hebrew and Turkish text from the feed to the cluster.

The feeds in tests/fixtures/rtl were recorded on 2026-12-26 (first entries only). All three are
UTF-8; the tests re-encode them in the code pages older sites of the region still use."""

from datetime import UTC, datetime

import httpx
import pytest

from herald.extract import extract_text
from herald.http import Fetcher
from herald.pipeline.cluster import cluster
from herald.pipeline.prefilter import prefilter
from herald.sources.base import clean_text, parse_date
from herald.sources.rss import RSSSource
from herald.text.match import anchors, find_terms, fold, jaccard, shared_names, shingles
from herald.text.wire import detect_wire
from herald.validate import check_feed
from tests.conftest import fixture_bytes, make_ctx, make_item, spec

LONG_AGO = datetime(2000, 1, 1, tzinfo=UTC)
CODE_PAGES = [
    ("hespress-ar", "ar", "windows-1256"),
    ("srugim", "he", "windows-1255"),
    ("sozcu", "tr", "windows-1254"),
    ("sozcu", "tr", "iso-8859-9"),
]


def recorded(name: str) -> str:
    """The feed without its XML declaration, which each test writes itself."""
    text = fixture_bytes(f"rtl/{name}.xml").decode("utf-8-sig").lstrip()
    return text.split("?>", 1)[1] if text.startswith("<?xml") else text


async def titles(tmp_path, body: bytes, content_type: str) -> list[str]:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=body, headers={"content-type": content_type})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    src = RSSSource(spec("x", feed_url="https://feed.test/rss"), ctx.fetcher)
    return [it.title for it in await src.fetch(LONG_AGO)]


@pytest.mark.parametrize(("feed", "lang", "charset"), CODE_PAGES)
@pytest.mark.parametrize(
    ("declared", "header"),
    [
        ("{cs}", "text/xml"),  # the declaration is right
        ("", "text/xml; charset={cs}"),  # only the header has it
        ("utf-8", "text/xml; charset={cs}"),  # the declaration is wrong, the header right
    ],
)
async def test_Should_ReadTheTitles_When_FeedIsInARegionalCodePage(
    tmp_path, feed, lang, charset, declared, header
):
    body = recorded(feed)
    expected = await titles(tmp_path, body.encode(), "text/xml; charset=utf-8")
    assert len(expected) == 3
    decl = f'<?xml version="1.0" encoding="{declared.format(cs=charset)}"?>' if declared else ""
    raw = (decl + body).encode(charset, "xmlcharrefreplace")
    assert await titles(tmp_path, raw, header.format(cs=charset)) == expected


@pytest.mark.parametrize(("feed", "lang", "charset"), CODE_PAGES)
async def test_Should_ReadUtf8_When_TheFeedStillDeclaresItsOldCodePage(
    tmp_path, feed, lang, charset
):
    body = recorded(feed)
    expected = await titles(tmp_path, body.encode(), "text/xml; charset=utf-8")
    raw = (f'<?xml version="1.0" encoding="{charset}"?>' + body).encode()
    assert await titles(tmp_path, raw, f"text/xml; charset={charset}") == expected


async def test_Should_ExtractTheArticle_When_OnlyTheMetaTagNamesTheCharset():
    text = "البنك المركزي المصري يخفض أسعار الفائدة بمقدار مئة نقطة أساس. " * 12
    page = (
        '<html><head><meta http-equiv="Content-Type" content="text/html; charset=windows-1256">'
        f"</head><body><article><p>{text}</p></article></body></html>"
    ).encode("windows-1256")

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=page, headers={"content-type": "text/html"})

    fetcher = Fetcher("test", respect_robots=False)  # its own client: it sets the page charset
    fetcher.client._transport = httpx.MockTransport(handler)
    out = await extract_text(fetcher, "https://news.test/1")
    assert out and out.startswith("البنك المركزي المصري يخفض")


async def test_Should_CallTheFeedUndated_When_ItsDatesAreHijri(tmp_path):
    """24.ae dates its items `17 رجب 1448`: skipped, never read as the year 1448."""
    body = fixture_bytes("rtl/24-ae.xml")
    ctx = make_ctx(tmp_path, httpx.MockTransport(lambda _: httpx.Response(200, content=body)))
    check = await check_feed(ctx.fetcher, "https://24.ae/rss.aspx", datetime.now(UTC), {})
    assert (check.status, check.note) == ("no_feed", "feed has no readable dates")


@pytest.mark.parametrize("raw", ["1448-07-17T10:00:00", "17 Jul 1448 10:00:00 +0300"])
def test_Should_ReturnNone_When_TheYearIsHijri(raw):
    assert parse_date(raw) is None


@pytest.mark.parametrize(
    "raw",
    [
        "٢٠٢٦-١٢-٢٤T١٠:٠٠:٠٠+٠٣:٠٠",
        "Thu, ٢٤ Dec ٢٠٢٦ ١٠:٠٠:٠٠ +0300",
        "۲۰۲۶-۱۲-۲۴T۱۰:۰۰:۰۰+۰۳:۰۰",
    ],
)
def test_Should_ReadTheDate_When_DigitsAreArabicIndic(raw):
    assert parse_date(raw) == datetime(2026, 12, 24, 7, tzinfo=UTC)


@pytest.mark.parametrize(
    ("a", "b"),
    [
        ("FAİZ KARARI AÇIKLANDI", "Faiz kararı açıklandı"),  # dotted and dotless i
        ("إيران", "ايران"),  # hamza
        ("القاهرة", "القاهره"),  # teh marbuta
        ("المصرى", "المصري"),  # alef maksura
        ("مـصـر", "مصر"),  # tatweel
        ("شَرِكة", "شركة"),  # vowel marks
        ("٢٥ مليار", "25 مليار"),
        ("\u200fمصر\u200e", "مصر"),  # direction marks
        ("ایران", "ايران"),  # Persian yeh
        ("שָׁלוֹם", "שלום"),  # niqqud
        ("צה״ל", 'צה"ל'),  # gershayim
    ],
)
def test_Should_FoldToTheSameText_When_OnlyTheSpellingDiffers(a, b):
    assert fold(a) == fold(b)


@pytest.mark.parametrize(
    ("text", "term", "found"),
    [
        ("ارتفاع أسهم وأرامكو", "أرامكو", True),
        ("زيارة للسعودية", "السعودية", True),
        ("وبالسعودية أيضا", "السعودية", True),
        ("سلطنة عمان", "مان", False),  # the letter before is not a prefix
        ("הריבית בישראל", "ישראל", True),
        ("ושבישראל", "ישראל", False),  # three prefixes: rare, left out
        ("Erdoğan'ın açıklaması", "erdogan", True),
        ("TÜRKİYE ISPARTA", "ısparta", True),
    ],
)
def test_Should_FindTheTerm_When_APrefixIsJoinedToIt(text, term, found):
    assert bool(find_terms(text, [term])) is found


@pytest.mark.parametrize(
    "title",
    [
        "Nu ook files rond Utrecht",
        "Regeringen vill nu höja skatten",
        "Akın Gürlek'in İmamoğlu'nu eleştirdi",
        "Now all eyes are on the meta debate",
    ],
)
def test_Should_NotMatchATicker_When_ItIsAnOrdinaryWord(ctx, title):
    ctx.cfg.watchlists.us = ["NU", "ALL", "META"]
    it = make_item(title)
    prefilter(ctx, [it])
    assert it.watch_hits == [] and not it.must_keep


def test_Should_KeepTheItem_When_ATickerIsWrittenInCapitals(ctx):
    ctx.cfg.watchlists.us = ["nu"]  # config in lower case still names the ticker
    it = make_item("Nu Holdings (NYSE: NU) beats estimates")
    prefilter(ctx, [it])
    assert it.watch_hits == ["nu"] and it.must_keep


@pytest.mark.parametrize(
    ("text", "term", "found"),
    [
        ("Eu acho que não", "EU", False),
        ("EU-China summit", "EU", True),
        ("AI半導体の需要", "AI", True),
        ("ＡＩ半導体", "AI", True),
        ("New ai rules", "ai", True),
        ("EA adia o novo jogo", "EA", True),  # short keywords of the games and autos categories
        ("GM recalls 40,000 EV trucks", "GM", True),
        ("GM recalls 40,000 EV trucks", "EV", True),
        ("Ea a spus că pleacă", "EA", False),  # "she" in Romanian
    ],
)
def test_Should_MatchAShortTermInCapitalsOnly_When_ItIsWrittenSo(text, term, found):
    assert bool(find_terms(text, [term])) is found


@pytest.mark.parametrize(
    "signature",
    [
        "[…] The post Um título first appeared on O País .",
        "L’article Caisses sociales est apparu en premier sur Business News .",
        "[...] ظهرت المقالة 30 يومًا إضافية أولاً على followict .",
        "הפוסט כותרת הופיע לראשונה באתר.",
    ],
)
def test_Should_DropTheWordPressSignature_When_ItIsInAnotherLanguage(signature):
    assert clean_text(f"Texto. {signature}") == "Texto."


def test_Should_ClusterTheSameHeadline_When_OutletsSpellItDifferently(ctx):
    a = make_item("المركزي المصرى يخفض الفائدة ٢٪ فى اجتماع القاهرة", source="a", lang="ar")
    b = make_item("المركزي المصري يخفض الفائدة 2% في إجتماع القاهره", source="b", lang="ar")
    c = make_item("الجيش السوداني يعلن السيطرة على مدينة بارا", source="c", lang="ar")
    assert jaccard(shingles(a.title), shingles(b.title)) == 1.0
    for it in (a, b, c):
        it.relevance, it.profiles = {"mea-economy": 0.5}, ["mea-economy"]
    assert sorted(len(s.members) for s in cluster(ctx, [a, b, c])) == [1, 2]


def test_Should_ReadTheNumber_When_APrepositionIsJoinedToIt():
    assert "57" in anchors("إيرادات بـ57 مليار دولار") and "57" in anchors("בכ57 מיליארד")


def test_Should_NotCountAYearAsASharedName_When_OneHeadlineIsArabic():
    assert not shared_names("Saudi budget 2026 approved", "ميزانية مصر 2026")
    assert shared_names("ECB cuts rates to 2%", "المركزي الأوروبي يخفض الفائدة إلى 2%")
    assert not shared_names("ECB cuts rates to 2%", "La BCE baisse ses taux a 2 %")


@pytest.mark.parametrize(
    ("lede", "wire"),
    [("القاهرة (رويترز) - قال مسؤول", "reuters"), ("بيروت (أ ف ب)", "afp"), ("قال مصدر", None)],
)
def test_Should_TagTheAgency_When_CreditIsInArabic(lede, wire):
    assert detect_wire("https://news.test/1", None, lede) == wire
