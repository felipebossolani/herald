"""Middle East, Turkey and Africa in the local languages (#207)."""

from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from herald.catalog import REGION_OF, load_catalog, select_sources
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
FILES = {"turkey.yaml", "middle-east.yaml", "gulf.yaml", "north-africa.yaml", "africa.yaml"}
MEA = {"mea-geopolitics", "mea-economy", "mea-fintech"}
# country -> the languages its press is read in
COUNTRIES = {
    "TR": {"tr"},
    "IL": {"he"},
    "PS": {"ar"},
    "JO": {"ar"},
    "LB": {"ar"},
    "SA": {"ar"},
    "AE": {"ar"},
    "QA": {"ar"},
    "EG": {"ar"},
    "MA": {"ar", "fr"},
    "TN": {"ar", "fr"},
    "DZ": {"ar", "fr"},
    "SN": {"fr"},
    "CI": {"fr"},
    "CM": {"fr"},
    "CD": {"fr"},
    "ET": {"am"},
    "GH": {"en"},
    "TZ": {"sw"},
    "AO": {"pt-AO"},
    "MZ": {"pt-MZ"},
}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


@pytest.fixture(scope="module")
def regional(catalog):
    return [s for s in catalog if s.file in FILES]


def routes(s) -> set[str]:
    return {s.route} if isinstance(s.route, str) else set(s.route)


def test_Should_CoverEveryCountryInItsOwnLanguage(regional):
    langs = defaultdict(set)
    for s in regional:
        if s.status == "ok":
            langs[s.country].add(s.lang)
    for country, wanted in COUNTRIES.items():
        assert wanted <= langs[country], (country, langs[country])
        assert REGION_OF[country] == "mea"


def test_Should_FetchSeveralSourcesPerCountry_And_LetNoneFloodTheDefault(cfg, regional):
    live = Counter(s.country for s in select_sources(cfg, regional))
    for country in COUNTRIES:
        assert 2 <= live[country] <= 12, (country, live[country])


def test_Should_RouteEverySourceToExistingCategoriesWithValidMetadata(cfg, regional):
    cats = all_categories(cfg)
    for s in regional:
        assert routes(s) and routes(s) <= set(cats), s.id
        assert s.country and s.site and s.tier in (1, 2, 3) and s.type == "rss", s.id
        assert (s.feed_url and s.last_item_at) if s.status == "ok" else s.note, s.id
        assert s.spectrum is None or "mea-geopolitics" in routes(s), s.id


def test_Should_MarkStateMediaAsOfficial(regional):
    """`spectrum: official` is how the catalog labels an outlet that speaks for a government."""
    by_id = {s.id: s for s in regional}
    for sid in ("anadolu-ajansi", "trt-haber", "al-jazeera-ar", "la-presse-tn", "aps-sn"):
        assert by_id[sid].spectrum == "official" and by_id[sid].note, sid
    for s in regional:
        note = s.note or ""
        state = any(w in note for w in ("state news agency", "state-owned", "state broadcaster"))
        if state and "mea-geopolitics" in routes(s):
            assert s.spectrum == "official", s.id


@pytest.mark.parametrize("country", ["IL", "TR", "MA", "LB"])
def test_Should_MixLeanings_When_ACountrysPressIsDivided(regional, country):
    seen = {s.spectrum for s in regional if s.country == country and s.status == "ok"}
    assert seen & {"left", "center-left"} and seen & {"right", "center-right"} and "center" in seen


def test_Should_KeepPaywalledOutletsHeadlineOnly(catalog):
    by_id = {s.id: s for s in catalog}
    for sid in ("haaretz-he", "themarker", "telquel", "jeune-afrique", "le-monde-afrique"):
        assert by_id[sid].paywall, sid


def test_Should_NotDuplicateFeeds(catalog, regional):
    def key(url):
        parts = urlsplit(url)
        return parts.netloc.removeprefix("www.") + parts.path.rstrip("/") + "?" + parts.query

    seen = Counter(key(s.feed_url) for s in catalog if s.feed_url)
    for s in regional:
        assert not s.feed_url or seen[key(s.feed_url)] == 1, s.id
