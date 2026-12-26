"""Asian sources in local languages (sources/asia-east.yaml, sources/asia-south-southeast.yaml)."""

from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from herald.catalog import load_catalog, select_sources
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
FILES = {"asia-east.yaml", "asia-south-southeast.yaml"}
LANGS = {
    "JP": {"ja", "en"},
    "CN": {"zh-CN", "en"},
    "TW": {"zh-TW", "en"},
    "HK": {"zh-HK", "zh-TW", "en"},
    "KR": {"ko", "en"},
    "IN": {"hi", "en"},
    "ID": {"id", "en"},
    "VN": {"vi", "en"},
    "TH": {"th", "en"},
    "PH": {"tl", "en"},
    "MY": {"ms", "en"},
    "SG": {"en", "zh-CN"},
}
ABROAD = {"GB", "US", "DE", "FR"}  # BBC, DW, RFI and other newsrooms writing in these languages
SPECTRUM = {"left", "center-left", "center", "center-right", "right", "official"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


@pytest.fixture(scope="module")
def regional(catalog):
    return [s for s in catalog if s.file in FILES]


def test_Should_CoverEveryLanguage_WithinTheDefaultTier(cfg, regional):
    langs = Counter(s.lang.split("-")[0] for s in select_sources(cfg, regional))
    for lang, floor in {"ja": 15, "zh": 20, "ko": 15, "hi": 7, "id": 8, "vi": 10, "th": 8}.items():
        assert langs[lang] >= floor, (lang, langs[lang])


def test_Should_NotLetOneCountryFloodTheDefaultTier(cfg, catalog):
    """Counted with the English-language sources of apac.yaml."""
    asian = [s for s in select_sources(cfg, catalog) if s.country in LANGS]
    count = Counter(s.country for s in asian)
    for country, n in count.items():
        assert n <= len(asian) / 5, (country, n)


def test_Should_RouteEverySourceToExistingCategories_WithValidMetadata(cfg, regional):
    cats = all_categories(cfg)
    for s in regional:
        assert isinstance(s.route, list) and s.route and set(s.route) <= set(cats), s.id
        assert s.country in LANGS.keys() | ABROAD, s.id
        assert s.country in ABROAD or s.lang in LANGS[s.country], s.id
        assert s.status == "ok" and s.feed_url and s.site and s.type == "rss", s.id
        assert s.tier in (1, 2, 3), s.id
        assert s.spectrum is None or (s.spectrum in SPECTRUM and "apac-politics" in s.route), s.id


def test_Should_SayWhoControlsTheStateAndPartyMedia(regional):
    """`official` marks governments and the media they run; the outlets also say so in the note."""
    for s in regional:
        if s.spectrum == "official" and not s.official:
            assert s.note, s.id
    by_id = {s.id: s for s in regional}
    for sid in ("chinanews", "ecns", "rthk-local", "vietnamplus-politics", "nhan-dan", "vov"):
        assert by_id[sid].spectrum == "official", sid


def test_Should_PairEachCountryWithOutletsOfDifferentLeanings(regional):
    leaning = {
        "JP": {"asahi-politics", "fnn-prime"},
        "KR": {"chosun-politics", "khan-politics"},
        "TW": {"ltn-politics", "udn"},
        "IN": {"the-wire-hindi", "panchjanya"},
        "TH": {"prachatai", "thaipost"},
    }
    by_id = {s.id: s for s in regional}
    for country, ids in leaning.items():
        assert len({by_id[i].spectrum for i in ids}) == 2, country


def test_Should_IncludeOfficialSources(regional):
    official = Counter(s.country for s in regional if s.official)
    for country in ("JP", "CN", "TW", "HK", "KR", "IN", "ID", "VN"):
        assert official[country] >= 1, country


def test_Should_NotRepeatAFeedOfTheCatalog(catalog, regional):
    def key(url):
        parts = urlsplit(url)
        return parts.netloc.removeprefix("www.") + parts.path.rstrip("/") + "?" + parts.query

    seen = Counter(key(s.feed_url) for s in catalog if s.feed_url)
    for s in regional:
        assert seen[key(s.feed_url)] == 1, s.id
