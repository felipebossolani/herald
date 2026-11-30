"""Nordic and Baltic coverage (sources/europe-nordic-baltic.yaml) routed to the eu-* profiles."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
FILE = "europe-nordic-baltic.yaml"
LARGE = {"DK", "SE", "NO", "FI"}
SMALL = {"IS", "EE", "LV", "LT"}
LANGS = {"en", "da", "sv", "no", "fi", "is", "et", "lv", "lt"}
STATUSES = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}
SPECTRUM = {"left", "center-left", "center", "center-right", "right"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def regional(cfg):
    return [s for s in load_catalog(cfg) if s.file == FILE]


def test_Should_RouteEveryNordicBalticSourceToValidEuProfiles(cfg, regional):
    cats = all_categories(cfg)
    for s in regional:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats and r.startswith("eu-") for r in s.route), s.id
        assert s.country in LARGE | SMALL and s.lang in LANGS, s.id
        assert s.type == "rss" and s.site and s.tier in (1, 2, 3), s.id
        assert s.status in STATUSES and (s.status != "ok" or s.feed_url), s.id
        assert s.spectrum is None or s.spectrum in SPECTRUM, s.id
        assert s.status == "ok" or s.note, s.id


def test_Should_GiveEveryNordicAndBalticCountryLiveSources(cfg, regional):
    ok = Counter(s.country for s in regional if s.status == "ok")
    for country in SMALL:
        assert ok[country] >= 3, (country, ok[country])
    for country in LARGE:
        assert ok[country] >= 8, (country, ok[country])


def test_Should_MixLocalLanguagesEnglishEditionsAndOfficialSources(regional):
    ok = [s for s in regional if s.status == "ok"]
    assert {s.lang for s in ok} >= {"en", "da", "sv", "no", "fi", "et", "lt"}
    assert sum(s.official for s in ok) >= 4
    assert {r for s in ok for r in s.route} >= {"eu-politics", "eu-economy", "eu-markets"}


def test_Should_SelectNordicBalticSourcesByDefault(cfg, regional):
    live = {s.id for s in select_sources(cfg, regional)}
    assert {"err-news", "lsm-english", "lrt-english", "ruv-english"} <= live


def test_Should_KeepPaywalledOutletsHeadlineOnly(regional):
    by_id = {s.id: s for s in regional}
    for sid in ("dagens-nyheter", "helsingin-sanomat", "aftenposten", "borsen"):
        assert by_id[sid].paywall, sid
