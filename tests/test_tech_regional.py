"""Regional tech and startup ecosystems: Europe, Latin America, Canada, Oceania
(sources/tech-regional.yaml)."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
FILE = "tech-regional.yaml"
TECH = {"global-tech-ai", "startups-vc", "latam-tech", "apac-tech"}
REGIONS = {
    "europe": {"FR", "DE", "AT", "CH", "NL", "BE", "FI", "SE", "NO", "DK", "IT", "ES", "PT"}
    | {"PL", "CZ", "RO", "GB"},
    "latam": {"MX", "AR", "CL", "CO", None},
    "canada": {"CA"},
    "oceania": {"AU", "NZ"},
}
# live sources per region in this file
FLOORS = {"europe": 12, "latam": 4, "canada": 2, "oceania": 4}
STATUSES = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}


def region(country):
    return next(r for r, cs in REGIONS.items() if country in cs)


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


@pytest.fixture(scope="module")
def regional(catalog):
    return [s for s in catalog if s.file == FILE]


def test_Should_RouteEverySourceToATechProfileWithValidMetadata(cfg, regional):
    cats = all_categories(cfg)
    for s in regional:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route), s.id
        assert any(r in TECH for r in s.route), s.id
        assert s.tier in (1, 2, 3) and s.status in STATUSES and s.type == "rss", s.id
        assert s.site and (s.status != "ok" or s.feed_url), s.id
        assert s.status == "ok" or s.note, s.id
        region(s.country)


def test_Should_GiveEveryRegionAFloorOfLiveSources(regional):
    live = Counter(region(s.country) for s in regional if s.status == "ok")
    for name, floor in FLOORS.items():
        assert live[name] >= floor, (name, live[name])


def test_Should_RouteRegionsToTheirTechProfiles(regional):
    for s in regional:
        r = region(s.country)
        if r == "latam":
            assert "latam-tech" in s.route, s.id
        if r == "oceania":
            assert "apac-tech" in s.route, s.id


def test_Should_FeedStartupsVcFromEveryRegion(regional):
    live = Counter(
        region(s.country) for s in regional if s.status == "ok" and "startups-vc" in s.route
    )
    for name in REGIONS:
        assert live[name] >= 1, name


def test_Should_NotDuplicateFeedsOrSitesFromOtherCatalogFiles(catalog, regional):
    others = [s for s in catalog if s.file != FILE]
    feeds = {s.feed_url for s in others if s.feed_url}
    sites = {s.site.rstrip("/") for s in others if s.site}
    for s in regional:
        assert s.feed_url not in feeds, s.id
        assert s.site.rstrip("/") not in sites, s.id


def test_Should_KeepPaywalledOutletsHeadlineOnly(regional):
    by_id = {s.id: s for s in regional}
    for sid in ("innovationaus",):
        assert by_id[sid].paywall, sid


def test_Should_FeedOceaniaEconomyFromAustralianAndNewZealandStartupPress(regional):
    live = {s.id for s in regional if "oceania-economy" in s.route and s.status == "ok"}
    assert {"startup-daily", "idealog"} <= live
