"""Spain, Portugal, Andorra, Ireland and the United Kingdom (sources/europe-iberia-uk.yaml)."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
FILE = "europe-iberia-uk.yaml"
COUNTRIES = {"ES", "PT", "AD", "IE", "GB"}
LANGS = {"ES": {"es", "ca", "en"}, "PT": {"pt-PT"}, "AD": {"ca"}, "IE": {"en"}, "GB": {"en"}}
# live sources per country across the whole catalog (this file plus europe.yaml)
FLOORS = {"ES": 15, "GB": 15, "PT": 8, "IE": 6, "AD": 3}
STATUSES = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}
SPECTRUM = {"left", "center-left", "center", "center-right", "right"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


@pytest.fixture(scope="module")
def regional(catalog):
    return [s for s in catalog if s.file == FILE]


def test_Should_RouteEverySourceToAnEuProfileWithValidMetadata(cfg, regional):
    cats = all_categories(cfg)
    for s in regional:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route), s.id
        assert any(r.startswith("eu-") for r in s.route), s.id
        assert s.country in COUNTRIES and s.lang in LANGS[s.country], s.id
        assert s.tier in (1, 2, 3) and s.status in STATUSES and s.type == "rss", s.id
        assert s.site and (s.status != "ok" or s.feed_url), s.id
        assert s.status == "ok" or s.note, s.id
        assert s.spectrum is None or (s.spectrum in SPECTRUM and "eu-politics" in s.route), s.id


def test_Should_GiveEveryCountryAFloorOfLiveSources(catalog, regional):
    here = Counter(s.country for s in regional if s.status == "ok")
    for country in COUNTRIES:
        assert here[country] >= 3, (country, here[country])
    total = Counter(s.country for s in catalog if s.status == "ok")
    for country, floor in FLOORS.items():
        assert total[country] >= floor, (country, total[country])


def test_Should_IncludeOfficialStatisticsRegulatorAndGovernmentSources(regional):
    official = {s.id for s in regional if s.official and s.status == "ok"}
    assert {"ons", "fca-news", "hm-treasury", "gov-uk-news", "governo-pt"} <= official


def test_Should_CoverPoliticsEconomyAndRegulation_When_CountingLiveRoutes(regional):
    routes = Counter(r for s in regional if s.status == "ok" for r in s.route)
    for pid in ("eu-politics", "eu-economy", "eu-markets", "eu-regulatory"):
        assert routes[pid] >= 3, (pid, routes[pid])


def test_Should_NotDuplicateFeedsFromOtherCatalogFiles(catalog, regional):
    others = {s.feed_url for s in catalog if s.file != FILE and s.feed_url}
    for s in regional:
        assert s.feed_url not in others, s.id


def test_Should_KeepPaywalledOutletsHeadlineOnly(regional):
    by_id = {s.id: s for s in regional}
    for sid in ("expresso", "business-post", "new-statesman", "spectator"):
        assert by_id[sid].paywall, sid
