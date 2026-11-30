"""Mexico, Central America and the Caribbean catalog (sources/latam-central.yaml)."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
FILE = "latam-central.yaml"
LATAM = {"latam-economy", "latam-politics", "latam-tech"}
COUNTRIES = {"MX", "GT", "BZ", "HN", "SV", "NI", "CR", "PA", "CU", "DO", "PR", "JM", "HT", "TT"}
SPECTRUM = {"left", "center-left", "center", "center-right", "right", "official"}
STATUSES = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


def _central(specs):
    return [s for s in specs if s.file == FILE]


def test_Should_RouteEveryEntryToLatamProfilesWithValidMetadata(cfg, catalog):
    cats = all_categories(cfg)
    entries = _central(catalog)
    assert entries
    for s in entries:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route) and set(s.route) <= LATAM, s.id
        assert s.tier in (1, 2, 3) and s.status in STATUSES and s.type == "rss", s.id
        assert s.site and s.lang in ("es", "en", "fr"), s.id
        assert s.country in COUNTRIES or s.country is None, s.id
        assert s.status != "ok" or s.feed_url, s.id
        assert s.status == "ok" or s.note, s.id  # failures keep a note, never a guessed URL


def test_Should_LabelThePoliticalSpectrumOfEveryPoliticsSource(catalog):
    politics = [s for s in _central(catalog) if "latam-politics" in s.route]
    for s in politics:
        assert s.spectrum in SPECTRUM, s.id
    assert all(s.spectrum == "official" for s in politics if s.official)


def test_Should_FlagSubscriptionOutletsAsPaywalledSoOnlyTheLedeIsUsed(catalog):
    by_id = {s.id: s for s in _central(catalog)}
    for sid in ("reforma", "la-nacion-cr", "el-nuevo-dia"):
        assert by_id[sid].paywall, sid


def test_Should_NotRepeatAFeedAlreadyInAnotherCatalogFile(catalog):
    elsewhere = {s.feed_url for s in catalog if s.file != FILE and s.feed_url}
    for s in _central(catalog):
        assert s.feed_url not in elsewhere, s.id


def test_Should_CoverEveryCountryWithThreeOrMoreLiveSources(cfg, catalog):
    live = select_sources(cfg, catalog)
    per_country = Counter(s.country for s in live if s.file == FILE)
    for country in COUNTRIES:
        assert per_country[country] >= 3, (country, per_country[country])
    # Mexico is deep: its main papers live in latam.yaml, this file adds the rest
    mexico = [s for s in live if s.country == "MX" and s.file in (FILE, "latam.yaml")]
    assert len(mexico) >= 15


def test_Should_IncludeOfficialSourcesForTheRegion(catalog):
    official = [s for s in _central(catalog) if s.official and s.status == "ok"]
    assert len({s.country for s in official}) >= 5
