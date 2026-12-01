"""Sports for Latin America, Canada, Oceania and the rest of Europe (sources/sports-world.yaml)."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog
from herald.config import load_config
from herald.onboarding import all_categories, resolve
from herald.pipeline.prompts import scoring_system

ROOT = Path(__file__).parent.parent
FILE = "sports-world.yaml"
NEW = {"latam-sports": "latam", "oceania-sports": "oceania"}
LATAM = {"AR", "MX", "CO", "CL", "PE", "UY", "EC", "VE", "PY", "BO"}
OCEANIA = {"AU", "NZ"}
# route expected for each country; None (regional or international outlets) may use any of them
ROUTE_BY_COUNTRY = {
    **dict.fromkeys(LATAM, "latam-sports"),
    **dict.fromkeys(OCEANIA, "oceania-sports"),
    "CA": "us-sports",
}
# live sources per region in this file
ROUTE_FLOORS = {"latam-sports": 20, "us-sports": 6, "oceania-sports": 10, "eu-sports": 40}
COUNTRY_FLOORS = {"AR": 4, "MX": 3, "CO": 3, "CL": 3, "PE": 3, "UY": 1, "CA": 6, "AU": 6, "NZ": 3}
# European countries with no sports outlet in sources/sports.yaml that this file must cover
EU_COUNTRIES = {"IE", "BE", "CH", "AT", "NL", "SE", "DK", "NO", "FI", "PL", "CZ", "GR", "HR"}
STATUSES = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def cats(cfg):
    return all_categories(cfg)


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


@pytest.fixture(scope="module")
def world(catalog):
    return [s for s in catalog if s.file == FILE]


def test_Should_RouteEverySourceToTheSportsProfileOfItsCountry(cats, world):
    assert world
    for s in world:
        assert isinstance(s.route, list) and len(s.route) == 1, s.id
        route = s.route[0]
        assert route in cats and route.endswith("-sports"), s.id
        assert route != "br-sports" and s.country != "BR", s.id
        expected = ROUTE_BY_COUNTRY.get(s.country, "eu-sports" if s.country else route)
        assert route == expected, (s.id, s.country, route)


def test_Should_GiveEveryEntryValidMetadata(world):
    for s in world:
        assert s.tier in (1, 2, 3) and s.status in STATUSES and s.type == "rss", s.id
        assert s.site and s.lang, s.id
        assert s.status != "ok" or s.feed_url, s.id
        assert s.status == "ok" or s.note, s.id


def test_Should_NotDuplicateFeedsFromOtherCatalogFiles(catalog, world):
    def feeds(s):
        return {u.rstrip("/") for u in [s.feed_url, *s.options.get("feeds", [])] if u}

    others = set().union(*(feeds(s) for s in catalog if s.file != FILE))
    for s in world:
        assert not feeds(s) & others, s.id
    live = [s.feed_url for s in world if s.feed_url]
    assert len(live) == len(set(live))


def test_Should_GiveEveryRegionAFloorOfLiveSources(world):
    routes = Counter(s.route[0] for s in world if s.status == "ok")
    for route, floor in ROUTE_FLOORS.items():
        assert routes[route] >= floor, (route, routes[route])
    countries = Counter(s.country for s in world if s.status == "ok")
    for country, floor in COUNTRY_FLOORS.items():
        assert countries[country] >= floor, (country, countries[country])
    for country in EU_COUNTRIES:
        assert countries[country] >= 1, country


def test_Should_CoverTennisCyclingAndMotorsport(world):
    live = {s.id for s in world if s.status == "ok"}
    assert {"ubitennis", "tennis365"} & live
    assert {"cycling-weekly", "escape-collective"} & live
    assert {"motorsport-week", "f1i"} & live


def test_Should_KeepPaywalledOutletsHeadlineOnly(world):
    by_id = {s.id: s for s in world}
    for sid in ("la-nacion-deportes", "globe-and-mail-sports", "smh-sport", "nz-herald-sport",
                "lequipe"):  # fmt: skip
        assert by_id[sid].paywall, sid


def test_Should_ShipTheNewSportsProfilesInTheirRegions(cats):
    for pid, region in NEW.items():
        p = cats[pid]
        assert p.category == region, pid
        assert p.names["pt-BR"] and p.names["en"] and p.names["pt-BR"] != pid, pid
        assert len(p.keywords) >= 15 and len(p.description) > 100, pid
        assert p.section("Scoring rubric") in scoring_system(p), pid
    assert "brazil" in cats["latam-sports"].section("Scoring rubric").lower()


def test_Should_SelectEverySportsCategory_When_UsingTheSportsGroup(cfg, cats):
    picked = resolve(["sports"], cats)
    assert set(NEW) <= set(picked)
    assert cfg.digest.groups["sports"].profiles == [
        p for p in cfg.digest.section_order if p.endswith("-sports")
    ]
