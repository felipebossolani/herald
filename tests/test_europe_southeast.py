"""Western Balkans, Greece and Cyprus catalog (sources/europe-southeast.yaml)."""

from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from herald.catalog import load_catalog, select_sources
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
FILE = "europe-southeast.yaml"
COUNTRIES = {"GR", "CY", "RS", "BA", "ME", "MK", "AL", "XK"}
LARGE = {"GR", "RS"}
LANGS = {
    "GR": {"el", "en"},
    "CY": {"el", "en"},
    "RS": {"sr", "en"},
    "BA": {"bs", "sr", "hr", "en"},
    "ME": {"sr", "cnr", "en"},
    "MK": {"mk", "sq", "en"},
    "AL": {"sq", "en"},
    "XK": {"sq", "sr", "en"},
}
STATUSES = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


@pytest.fixture(scope="module")
def regional(catalog):
    return [s for s in catalog if s.file == FILE]


def test_Should_GiveEveryCountryThreeOrMoreLiveSources_And_LargerCountriesEight(cfg, regional):
    live = select_sources(cfg, regional)
    count = Counter(s.country for s in live if s.status == "ok")
    for country in COUNTRIES:
        floor = 8 if country in LARGE else 3
        assert count[country] >= floor, (country, count[country])


def test_Should_RouteEverySourceToEuProfilesWithValidMetadata(cfg, regional):
    cats = all_categories(cfg)
    for s in regional:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route), s.id
        assert any(r.startswith("eu-") for r in s.route), s.id
        assert s.country in COUNTRIES and s.lang in LANGS[s.country], s.id
        assert s.tier in (1, 2, 3) and s.status in STATUSES and s.type == "rss", s.id
        assert s.site and (s.status != "ok" or s.feed_url), s.id
        assert s.status == "ok" or s.note, s.id


def test_Should_CoverOfficialSourcesAndBusinessPress(regional):
    ok = [s for s in regional if s.status == "ok"]
    assert sum(s.official for s in ok) >= 2
    assert sum("eu-economy" in s.route for s in ok) >= 10
    assert sum("eu-politics" in s.route for s in ok) >= 20


def test_Should_KeepPaywalledOutletsHeadlineOnly(regional):
    by_id = {s.id: s for s in regional}
    for sid in ("kathimerini", "philenews"):
        assert by_id[sid].paywall, sid


def test_Should_NotDuplicateFeedsFromOtherCatalogFiles(catalog, regional):
    def key(url):
        parts = urlsplit(url)
        return parts.netloc.removeprefix("www.") + parts.path.rstrip("/")

    elsewhere = {key(s.feed_url) for s in catalog if s.file != FILE and s.feed_url}
    for s in regional:
        assert not s.feed_url or key(s.feed_url) not in elsewhere, s.id
