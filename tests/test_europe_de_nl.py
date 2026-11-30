"""German- and Dutch-speaking Europe catalog (sources/europe-de-nl.yaml): DE, AT, LI, NL."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog
from herald.config import load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
FILE = "europe-de-nl.yaml"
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


def test_Should_GiveEveryEntryAValidRouteTierLangAndStatus(cfg, regional):
    profiles = all_categories(cfg)
    assert regional
    for s in regional:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in profiles for r in s.route), s.id
        assert any(r.startswith("eu-") for r in s.route), s.id
        assert s.tier in (1, 2, 3) and s.status in STATUSES and s.type == "rss", s.id
        assert s.country in {"DE", "AT", "LI", "NL"} and s.site, s.id
        assert s.lang in {"de", "nl", "en"}, s.id
        assert s.lang != "nl" or s.country == "NL", s.id
        assert s.status != "ok" or s.feed_url, s.id
        assert s.status == "ok" or s.note, s.id
        assert s.spectrum is None or s.spectrum in SPECTRUM, s.id


def test_Should_GiveEachCountryAFloorOfLiveSources_When_CountingTheNewCatalog(regional):
    live = Counter(s.country for s in regional if s.status == "ok")
    assert live["DE"] >= 8 and live["NL"] >= 8, live
    assert live["AT"] >= 5 and live["LI"] >= 3, live


def test_Should_CoverEachCountryAcrossTheWholeCatalog(catalog):
    live = Counter(s.country for s in catalog if s.status == "ok")
    assert live["DE"] >= 15 and live["NL"] >= 10 and live["AT"] >= 6 and live["LI"] >= 3, live


def test_Should_IncludeLiveOfficialSources_When_ACountryHasOfficialFeeds(regional):
    official = {s.country for s in regional if s.official and s.status == "ok"}
    assert {"DE", "AT", "NL"} <= official
    by_id = {s.id: s for s in regional}
    for sid in ("bundesbank", "dnb", "cbs-nl"):
        assert by_id[sid].status == "ok" and by_id[sid].official, sid


def test_Should_NotDuplicateFeedsAlreadyInTheCatalog(catalog, regional):
    elsewhere = {s.feed_url for s in catalog if s.file != FILE and s.feed_url}
    mine = [s.feed_url for s in regional if s.feed_url]
    assert len(mine) == len(set(mine))
    assert not set(mine) & elsewhere


def test_Should_KeepPaywalledOutletsHeadlineOnly(regional):
    by_id = {s.id: s for s in regional}
    for sid in ("zeit-online", "manager-magazin", "die-presse", "de-telegraaf", "trouw"):
        assert by_id[sid].paywall, sid
