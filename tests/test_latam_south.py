"""South America coverage (sources/latam-south.yaml) on top of latam.yaml."""

from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from herald.catalog import load_catalog, select_sources
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
LATAM = {"latam-economy", "latam-politics", "latam-tech"}
SOUTH_AMERICA = {"AR", "BO", "CL", "CO", "EC", "GY", "PY", "PE", "SR", "UY", "VE"}
LARGER = {"AR", "CL", "CO", "PE", "VE"}
LANGS = {"GY": {"en"}, "SR": {"nl"}}
SPECTRUM = {"left", "center-left", "center", "center-right", "right", "official"}
STATUSES = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


def _south(catalog):
    return [s for s in catalog if s.file == "latam-south.yaml"]


def _host(url):
    return urlsplit(url).netloc.removeprefix("www.")


def test_Should_RouteEverySouthAmericaSourceToLatamProfilesWithValidMetadata(cfg, catalog):
    cats = all_categories(cfg)
    entries = _south(catalog)
    assert len(entries) >= 60
    for s in entries:
        assert isinstance(s.route, list) and s.route, s.id
        assert set(s.route) <= LATAM and all(r in cats for r in s.route), s.id
        assert s.tier in (1, 2, 3) and s.status in STATUSES and s.type == "rss", s.id
        assert s.country in SOUTH_AMERICA and s.site, s.id
        assert s.lang in LANGS.get(s.country, {"es", "en"}), s.id
        assert s.status != "ok" or s.feed_url, s.id
        assert s.status == "ok" or s.note, s.id  # failures keep the reason


def test_Should_LabelThePoliticalSpectrumOfEverySouthAmericaPoliticsSource(catalog):
    for s in _south(catalog):
        if "latam-politics" in s.route:
            assert s.spectrum in SPECTRUM, s.id


def test_Should_NotDuplicateAnOutletAlreadyInAnotherCatalog(catalog):
    # Sports catalogs carry the sports section feed of general outlets on purpose.
    skip = {"latam-south.yaml", "sports.yaml", "sports-world.yaml"}
    others = {_host(u) for s in catalog if s.file not in skip
              for u in (s.site, s.feed_url) if u}  # fmt: skip
    for s in _south(catalog):
        assert _host(s.site) not in others, s.id
        assert not s.feed_url or _host(s.feed_url) not in others, s.id


def test_Should_CoverEverySouthAmericanCountryWithLiveSources(cfg, catalog):
    live = [
        s
        for s in select_sources(cfg, catalog)
        if s.file in ("latam.yaml", "latam-south.yaml") and s.country
    ]
    per_country = Counter(s.country for s in live)
    for country in SOUTH_AMERICA:
        floor = 8 if country in LARGER else 3
        assert per_country[country] >= floor, (country, per_country[country])


def test_Should_IncludeOfficialSourcesFromTheNewCountries(catalog):
    official = {s.country for s in _south(catalog) if s.official and s.status == "ok"}
    assert official >= {"EC", "GY"}
