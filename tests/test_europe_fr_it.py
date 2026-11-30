"""France, Benelux, Switzerland, Monaco, Italy, Malta, San Marino and Vatican sources (#64)."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.config import load_config

ROOT = Path(__file__).parent.parent
FILE = "europe-fr-it.yaml"
EU = {"eu-politics", "eu-economy", "eu-markets", "eu-regulatory"}
TECH = {"global-tech-ai", "startups-vc"}
LARGE = {"FR", "IT", "CH"}
SMALL = {"BE", "LU", "MC", "MT", "SM", "VA"}
LANGS = {"fr", "it", "de", "nl", "en", "mt"}
SPECTRUM = {"left", "center-left", "center", "center-right", "right"}
STATUSES = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


def _entries(catalog):
    return [s for s in catalog if s.file == FILE]


def test_Should_RouteEverySourceToEuropeanOrTechProfilesWithValidMetadata(catalog):
    entries = _entries(catalog)
    assert len(entries) >= 60
    for s in entries:
        assert isinstance(s.route, list) and s.route, s.id
        assert set(s.route) <= EU | TECH and set(s.route) & (EU | TECH), s.id
        assert s.tier in (1, 2, 3) and s.status in STATUSES and s.type == "rss", s.id
        assert s.site and s.lang in LANGS, s.id
        assert s.country in LARGE | SMALL, s.id
        assert s.status != "ok" or s.feed_url, s.id
        assert s.spectrum is None or s.spectrum in SPECTRUM, s.id


def test_Should_NotDuplicateFeedsAlreadyInTheEuropeCatalog(catalog):
    europe = {s.feed_url for s in catalog if s.file == "europe.yaml" and s.feed_url}
    for s in _entries(catalog):
        assert s.feed_url not in europe, s.id


def test_Should_CoverEveryCountryWithWorkingSources(catalog):
    per_country = Counter(s.country for s in _entries(catalog) if s.status == "ok")
    for country in LARGE:
        assert per_country[country] >= 8, (country, per_country[country])
    for country in SMALL:
        assert per_country[country] >= 3, (country, per_country[country])


def test_Should_EnableTheLargeCountriesByDefault(cfg, catalog):
    live = [s for s in select_sources(cfg, catalog) if s.file == FILE]
    per_country = Counter(s.country for s in live)
    for country in LARGE:
        assert per_country[country] >= 8, (country, per_country[country])


def test_Should_IncludeLiveOfficialSourcesForCentralBanksStatisticsAndGovernment(catalog):
    official = {s.id for s in _entries(catalog) if s.official and s.status == "ok"}
    assert {"snb", "bcl", "insee", "istat"} <= official
    assert {"elysee", "governo-it", "admin-ch", "gouvernement-lu"} <= official


def test_Should_UseTheLocalLanguageOfEachCountry(catalog):
    langs: dict[str, set[str]] = {}
    for s in _entries(catalog):
        langs.setdefault(s.country, set()).add(s.lang)
    assert "fr" in langs["FR"] and "it" in langs["IT"] and "it" in langs["SM"]
    assert {"de", "fr", "it"} <= langs["CH"]
    assert {"fr", "nl"} <= langs["BE"]


def test_Should_FlagSubscriptionOutletsAsPaywalledSoOnlyTheLedeIsUsed(catalog):
    by_id = {s.id: s for s in _entries(catalog)}
    for sid in ("les-echos", "corriere-della-sera", "le-temps", "tages-anzeiger",
                "luxemburger-wort", "milano-finanza", "l-echo"):  # fmt: skip
        assert by_id[sid].paywall, sid
