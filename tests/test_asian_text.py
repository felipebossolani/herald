"""Text without spaces, legacy charsets and local date formats: Chinese, Japanese, Korean, Hindi,
Indonesian, Thai and Vietnamese sources, from the feed bytes to the clusters.

The feeds in tests/fixtures/asia are real, cut to two items; the EUC-KR, GB2312 and Big5 ones are
encoded here, since no source of the catalog still sends them."""

from datetime import UTC, datetime

import httpx
import numpy as np
import pytest

from herald.catalog import SourceSpec
from herald.http import Fetcher
from herald.pipeline.cluster import cluster
from herald.pipeline.prefilter import prefilter
from herald.sources.base import clean_text, parse_date
from herald.sources.rss import RSSSource, item_date, parse_feed
from herald.text.match import anchors, find_terms, fold, jaccard, shingles
from tests.conftest import fixture_bytes, make_ctx, make_item


def rss(title: str, codec: str, declared: str, filler: str = "") -> bytes:
    return (
        f'<?xml version="1.0" encoding="{declared}"?><rss version="2.0"><channel><title>x</title>'
        f"<item><title>{title}</title><link>https://a.example/1</link>"
        f"<description>{filler}</description></item></channel></rss>"
    ).encode(codec)


# --- charsets -----------------------------------------------------------------------------------


def test_Should_ReadTheShiftJisFeedOfAJapaneseMinistry():
    feed = parse_feed(fixture_bytes("asia/soumu-shift-jis.rdf"))
    assert feed.entries[0].title == "第77回独立行政法人評価制度委員会評価部会　議事概要"


@pytest.mark.parametrize(
    ("title", "codec", "declared"),
    [
        ("①日銀、髙橋委員が利上げ提案", "cp932", "Shift_JIS"),  # ① and 髙 are not in Shift_JIS
        ("日銀が利上げ", "euc_jp", "EUC-JP"),
        ("한국은행, 기준금리 인상", "euc_kr", "EUC-KR"),
        ("똠얌꿍 가게, 펲시와 제휴", "cp949", "EUC-KR"),  # 똠 and 펲 are not in EUC-KR
        ("한국은행, 기준금리 인상", "cp949", "ks_c_5601-1987"),
        ("朱镕基时期的国企改革", "gbk", "GB2312"),  # 镕 is not in GB2312
        ("中央銀行宣布降息", "big5", "Big5"),
        ("香港嘅樓價跌咗", "big5hkscs", "Big5"),  # Cantonese characters are not in Big5
        ("日銀が利上げ", "utf-8", "Shift_JIS"),  # converted to UTF-8, declaration left behind
    ],
)
def test_Should_ReadTheTitle_When_TheFeedIsInALegacyCharset(title, codec, declared):
    assert parse_feed(rss(title, codec, declared)).entries[0].title == title


def test_Should_LoseOneCharacterOnly_When_TheFeedCutsASummaryInTheMiddleOfIt():
    body = "한국은행 금융통화위원회가 기준금리를 인상했다고 밝혔다"
    for codec, half in (("utf-8", "다".encode()[:2]), ("euc_kr", "다".encode("euc_kr")[:1])):
        content = rss("한국은행 기준금리 인상", codec, codec.replace("_", "-"), body + "@@")
        entry = parse_feed(content.replace(b"@@", half)).entries[0]
        assert entry.title == "한국은행 기준금리 인상"
        assert entry.summary.startswith(body)


def test_Should_LeaveTheGuessToFeedparser_When_TheDeclaredCharsetIsSimplyWrong():
    content = rss("Inflação já é a menor do ano, diz São Paulo", "cp1252", "utf-8")
    assert parse_feed(content).entries[0].title == "Inflação já é a menor do ano, diz São Paulo"


@pytest.mark.parametrize(
    ("codec", "html"),
    [
        ("cp932", '<meta charset="Shift_JIS"><p>①日銀が利上げ'),
        ("cp949", '<meta http-equiv="Content-Type" content="text/html; charset=euc-kr"><p>똠얌꿍'),
        ("utf-8", "<p>日銀が利上げ"),
    ],
)
async def test_Should_DecodeThePage_When_OnlyItsMetaTagNamesTheCharset(codec, html):
    transport = httpx.MockTransport(
        lambda r: httpx.Response(
            200, content=html.encode(codec), headers={"content-type": "text/html"}
        )
    )
    async with Fetcher("test", respect_robots=False) as f:
        default = f.client._default_encoding
    client = httpx.AsyncClient(transport=transport, default_encoding=default)
    async with Fetcher("test", respect_robots=False, client=client) as f:
        assert (await f.get("https://a.example/")).text == html


# --- dates --------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12-25 10:00:00", "01:00"),
        ("2026-12-25T10:00:00", "01:00"),
        ("2026-12-25  9:30", "00:30"),
        ("2026/12/25 10:00", "01:00"),
        ("2026.12.25 10:00:00.0", "01:00"),
        ("2026年12月25日 10:00", "01:00"),
        ("Fri, 25 Dec 2026 10:00:00", "01:00"),
        # an offset or a zone name in the date beats the option
        ("2026-12-25 10:00:00 +0800", "02:00"),
        ("Fri, 25 Dec 2026 10:00:00 +07:00", "03:00"),
        ("Fri, 25 Dec 2026 10:00:00 +07", "03:00"),
        ("Fri, 25 Dec 2026 10:00:00 GMT+7", "03:00"),
        ("Fri, 25 Dec 2026 10:00:00 WIB", "03:00"),
        ("Fri, 25 Dec 2026 10:00:00 KST", "01:00"),
        ("25 Des 2026 10:00:00 +0000", "10:00"),
    ],
)
def test_Should_ReadLocalDateForms_InTheTimezoneOfTheSource(raw, expected):
    feed = parse_feed(
        b"<rss><channel><item><pubDate>" + raw.encode() + b"</pubDate></item></channel></rss>"
    )
    got = item_date(feed.entries[0], {"timezone": "Asia/Tokyo"})
    assert got.isoformat() == f"2026-12-25T{expected}:00+00:00"


def test_Should_NotReadAnImpossibleDate():
    assert parse_date("2026/13/45 10:00") is None


@pytest.mark.parametrize(
    ("file", "options", "expected"),
    [
        (
            "tuoi-tre.xml",  # month first, and a narrow no-break space before AM
            {"timezone": "Asia/Ho_Chi_Minh", "date_format": "%m/%d/%Y %I:%M:%S %p"},
            datetime(2026, 12, 25, 22, 7, tzinfo=UTC),
        ),
        ("infomax.xml", {"timezone": "Asia/Seoul"}, datetime(2026, 12, 26, 0, 59, 24, tzinfo=UTC)),
        ("genk.xml", {}, datetime(2026, 12, 26, 1, 25, tzinfo=UTC)),
        ("mk.xml", {}, datetime(2026, 12, 26, 0, 5, 45, tzinfo=UTC)),
    ],
)
def test_Should_DateTheItemsOfRealFeeds(file, options, expected):
    entry = parse_feed(fixture_bytes(f"asia/{file}")).entries[0]
    assert item_date(entry, options) == expected


# --- words --------------------------------------------------------------------------------------


def test_Should_KeepTheSpelling_When_FoldingScriptsWhereMarksAreNotAccents():
    assert fold("Câmara") == "camara"
    assert fold("ＡＩ半導体") == "ai半導体"
    assert fold("ガス") == "ガス" != fold("カス")
    assert fold("ｶﾞｽ") == "ガス"
    assert fold("삼성전자") == "삼성전자"  # not split into jamo
    assert fold("क्या मोदी") == "क्या मोदी"
    assert fold("ลดดอกเบี้ย") == "ลดดอกเบี้ย"


@pytest.mark.parametrize(
    ("text", "term"),
    [
        ("NVIDIAのAI半導体", "Nvidia"),
        ("トヨタ自動車が増産", "トヨタ"),
        ("삼성전자는 57조원 투자", "삼성전자"),
        ("台積電宣布擴產", "台積電"),
        ("ธนาคารแห่งประเทศไทยลดดอกเบี้ย", "ดอกเบี้ย"),
        ("नरेंद्र मोदी ने कहा", "मोदी"),
        ("Ngân hàng Nhà nước giảm lãi suất", "lãi suất"),
    ],
)
def test_Should_FindAWatchlistTerm_InEveryScript(text, term):
    assert find_terms(text, [term]) == [term]


def test_Should_KeepWordBoundaries_WhereTheScriptHasThem():
    assert find_terms("The chairman said", ["AI"]) == []
    assert find_terms("मोदीनगर में हादसा", ["मोद", "मोदी"]) == []


SAME_STORY = {
    "ja": (
        "大手企業の冬ボーナス 平均104万9991円 2年連続で過去最高更新",
        "大手企業 冬ボーナス過去最高 平均104万9991円",
    ),
    "zh": ("日本行政系統 My Number 遭駭，恐 30 萬人個資外洩", "日本My Number遭駭 約30萬人個資外洩"),
    "ko": (
        "'범여' 曺탄핵소추단, 헌재에 '주 2~3회 집중심리' 요청키로(종합)",
        '曺탄핵소추단 "헌재에 탄핵심판 주 2~3회 집중 심리 요청할 것"(종합)',
    ),
    "th": (
        "โปรดเกล้าฯ พระราชทานยศทหาร-เครื่องราชอิสริยาภรณ์ เป็นกรณีพิเศษ",
        "โปรดเกล้าฯ พระราชทานยศ-เครื่องราชฯ เป็นกรณีพิเศษแก่ทหาร",
    ),
    "vi": (
        "Hà Nội miễn phí xe buýt, tàu điện 23 ngày năm 2027",
        "Hà Nội miễn phí xe buýt và tàu điện 23 ngày trong năm 2027",
    ),
    "id": (
        "Pandan View di Sumbar Longsor, 25 Kendaraan Tertimbun",
        "Pandan View Mandeh Sumbar Longsor, 25 Kendaraan Tertimbun",
    ),
}


@pytest.mark.parametrize("lang", SAME_STORY)
def test_Should_ClusterTheSameStory_And_NoOther_WithoutEmbeddings(tmp_path, lang):
    """Real headlines of 2026-12-25 from two outlets each, and one of another story."""
    other = {
        "ja": "大手企業の夏休み 平均9日間 長期化の傾向",
        "zh": "日本央行維持利率不變 日圓走貶",
        "ko": "헌재, 새 재판관 취임식 개최",
        "th": "โปรดเกล้าฯ แต่งตั้งผู้ว่าราชการจังหวัด",
        "vi": "Hà Nội khởi công tuyến tàu điện mới năm 2027",
        "id": "Gempa Guncang Sumbar, Warga Mengungsi",
    }[lang]
    items = [
        make_item(t, source=f"s{n}", lang=lang) for n, t in enumerate((*SAME_STORY[lang], other))
    ]
    for it in items:
        it.relevance, it.profiles = {"x": 0.5}, ["x"]
    assert sorted(len(s.members) for s in cluster(make_ctx(tmp_path), items)) == [1, 2]


def test_Should_CompareHindiHeadlinesByWholeWords():
    a = shingles("मेघालय की कोयला खदान में धमाका, आठ मजदूरों की मौत")
    assert {"मेघालय", "कोयला खदान", "धमाका"} <= a
    assert jaccard(a, shingles("मेघालय की कोयला खदान में धमाका: आठ मजदूरों की मौत")) == 1
    assert jaccard(a, shingles("महाराष्ट्र में भाजपा और मनसे के बीच विवाद")) < 0.1


def test_Should_FindNumbersAndNames_When_GluedToCharacters():
    assert {"57", "nvidia"} <= anchors("NVIDIAの売上高57兆円")
    assert "57" in anchors("엔비디아 매출 570억달러, 57%증가")


# --- clusters with embeddings -------------------------------------------------------------------


def _clusters(tmp_path, lang_a: str, a: str, lang_b: str, b: str, cos: float) -> int:
    ctx = make_ctx(tmp_path)
    items = [make_item(a, source="a", lang=lang_a), make_item(b, source="b", lang=lang_b)]
    for it in items:
        it.relevance, it.profiles = {"x": 0.5}, ["x"]
    ctx.vectors[items[0].id] = np.array([1.0, 0.0])
    ctx.vectors[items[1].id] = np.array([cos, np.sqrt(1 - cos**2)])
    return len(cluster(ctx, items))


def test_Should_NotTrustTheCosineAlone_When_CjkHeadlinesShareNoText(tmp_path):
    """The default model gave these unrelated Korean stories 0.92."""
    court = "대법관들 증언대 서나…조희대 원장 탄핵심판 핵심 쟁점으로"
    school = "안산 대부도 공립형 국제학교, 행정절차 지연으로 개교 2년 연기"
    assert _clusters(tmp_path, "ko", court, "ko", school, 0.92) == 2
    walk = "장동혁, '조희대 탄핵 반대' 이틀째 도보투쟁…평택서 시국선언"
    march = "張 도보투쟁·당은 시민문화제…국힘, '曺탄핵반대' 연휴 여론전"
    assert _clusters(tmp_path, "ko", walk, "ko", march, 0.93) == 1
    # simplified against traditional characters: little text in common, same story
    cn, tw = (
        "韩国关税厅称疑似AI网络攻击致约86万人信息泄露",
        "韓國海關疑遭駭客入侵 八十六萬人個資外洩",
    )
    assert _clusters(tmp_path, "zh-CN", cn, "zh-TW", tw, 0.88) == 1


# --- the rest of the way ------------------------------------------------------------------------


def test_Should_CutLongTextNearTheLimit_When_ItHasNoSpaces():
    ja = "【東京】 " + "日本銀行は金融政策決定会合で政策金利を引き上げた。" * 20
    cut = clean_text(ja, 100)
    assert len(cut) == 100 and cut.endswith("…")
    assert clean_text("one two three four", 12) == "one two…"


def test_Should_KeepAndRouteItems_InLanguagesWithoutKeywords_And_WithoutEmbeddings(tmp_path):
    ctx = make_ctx(tmp_path)
    profile = next(iter(ctx.profiles))
    items = []
    for lang, title in (("ja", "日銀が利上げ"), ("hi", "रेपो दर घटी"), ("vi", "Giảm lãi suất")):
        it = make_item(title, source=lang, lang=lang)
        it.meta["route"] = [profile]
        items.append(it)
    assert len(prefilter(ctx, items)) == 3


def test_Should_KeepTheLanguageTagOfTheSource():
    spec = SourceSpec(
        id="x", name="X", type="rss", lang="zh-TW", options={"timezone": "Asia/Seoul"}
    )
    items = RSSSource(spec, None).parse(
        fixture_bytes("asia/infomax.xml"), datetime(2026, 12, 1, tzinfo=UTC)
    )
    assert len(items) == 2 and {i.lang for i in items} == {"zh-TW"}
