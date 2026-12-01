"""Central and Eastern Europe sources (sources/europe-central-east.yaml), routed to eu-*."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
FILE = "europe-central-east.yaml"
EU = {"eu-politics", "eu-economy", "eu-markets", "eu-regulatory"}
LANGS = {
    "PL": {"pl", "en"},
    "CZ": {"cs", "en"},
    "SK": {"sk", "en"},
    "HU": {"hu", "en"},
    "RO": {"ro", "en"},
    "BG": {"bg", "en"},
    "SI": {"sl", "en"},
    "HR": {"hr", "en"},
    "UA": {"uk", "en"},
    "MD": {"ro", "ru", "en"},
    "BY": {"be", "ru", "en"},
}
LARGE = {"PL", "CZ", "HU", "RO", "UA"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def regional(cfg):
    return [s for s in load_catalog(cfg) if s.file == FILE]


def test_Should_RouteEverySourceToAnEuProfileWithValidTierStatusAndLanguage(cfg, regional):
    cats = all_categories(cfg)
    statuses = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}
    assert regional
    for s in regional:
        assert isinstance(s.route, list) and set(s.route) & EU, s.id
        assert all(r in cats for r in s.route), s.id
        assert s.tier in (1, 2, 3) and s.status in statuses and s.type == "rss", s.id
        assert s.site and s.country in LANGS, s.id
        assert s.lang in LANGS[s.country], (s.id, s.lang)
        assert s.status != "ok" or s.feed_url, s.id
        assert s.status == "ok" or s.note, s.id


def test_Should_GiveEveryCountryThreeOrMoreLiveSourcesAndLargerOnesEight(cfg, regional):
    live = select_sources(cfg, regional)
    count = Counter(s.country for s in live)
    for country in LANGS:
        floor = 8 if country in LARGE else 3
        assert count[country] >= floor, (country, count[country])


def test_Should_CoverPoliticsEconomyAndMarketsWithLiveSources(cfg, regional):
    live = select_sources(cfg, regional)
    count = Counter(r for s in live for r in s.route)
    assert count["eu-politics"] >= 30
    assert count["eu-economy"] >= 15
    assert count["eu-markets"] >= 5


def test_Should_FlagCentralBanksAndStatisticsOfficesAsOfficial(regional):
    by_id = {s.id: s for s in regional}
    for sid in (
        "nbp",
        "cnb",
        "nbs-sk",
        "mnb",
        "bnr",
        "bnb",
        "banka-slovenije",
        "hnb",
        "nbu",
        "bnm",
    ):
        assert by_id[sid].official, sid
    assert any(s.official and s.status == "ok" for s in regional)


def test_Should_KeepNamedPaywalledOutletsHeadlineOnly(regional):
    by_id = {s.id: s for s in regional}
    for sid in ("rzeczpospolita", "sme", "dennik-n-sk", "denik-n-cz", "capital-bg", "delo"):
        assert by_id[sid].paywall, sid


def test_Should_NotDuplicateTheBroaderEuropeCatalog(cfg, regional):
    others = [s for s in load_catalog(cfg) if s.file != FILE]
    feeds = {s.feed_url for s in others if s.feed_url}
    assert not [s.id for s in regional if s.feed_url in feeds]
