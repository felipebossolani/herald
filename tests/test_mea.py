"""Middle East and Africa region (mea-geopolitics, mea-economy, mea-fintech) and its sources."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.cli import main
from herald.config import load_config
from herald.onboarding import all_categories, render_list, resolve
from herald.pipeline.prompts import scoring_system

ROOT = Path(__file__).parent.parent
MEA = ["mea-geopolitics", "mea-economy", "mea-fintech"]
SPECTRUM = {"left", "center-left", "center", "center-right", "right"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def cats(cfg):
    return all_categories(cfg)


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


def test_Should_LoadEveryMeaProfileWithBilingualNamesAndGuidance(cats):
    for pid in MEA:
        p = cats[pid]
        assert p.category == "mea", pid
        assert p.names["pt-BR"] and p.names["en"] and p.names["pt-BR"] != pid, pid
        assert len(p.keywords) >= 15 and len(p.description) > 100, pid
        for section in ("Relevant", "Ignore", "Scoring rubric", "Output"):
            assert p.section(section), f"{pid} missing '{section}'"
        assert p.section("Scoring rubric") in scoring_system(p), pid


def test_Should_TellTheScorerWhyTheRegionMattersToBrazil(cats):
    for pid in MEA:
        assert "brazil" in cats[pid].section("Relevant").lower(), pid
    assert "brics" in cats["mea-geopolitics"].section("Relevant").lower()
    assert "fertiliser" in cats["mea-economy"].section("Relevant").lower()
    assert "pix" in cats["mea-fintech"].section("Relevant").lower()


def test_Should_AskForAttribution_When_SourcesAreStateAligned(cats):
    assert "state-aligned" in cats["mea-geopolitics"].output_prompt


def test_Should_SelectMea_When_UsingTheMeaGroupOrIds(cats):
    assert resolve(["mea"], cats) == sorted(MEA)
    assert resolve(["mea-fintech br-fintech"], cats) == ["mea-fintech", "br-fintech"]
    listing = render_list(cats, ["mea-fintech"], "en")
    assert "Middle East and Africa" in listing and "Middle East and Africa Fintech" in listing
    assert "Oriente Médio e África" in render_list(cats, [], "pt-BR")


def test_Should_FollowMea_When_OnboardingWithCategoriesFlag(tmp_path, monkeypatch, capsys):
    for name in ("config.example.json", ".env.example"):
        (tmp_path / name).write_text((ROOT / name).read_text())
    (tmp_path / "profiles").symlink_to(ROOT / "profiles")
    (tmp_path / "sources").symlink_to(ROOT / "sources")
    monkeypatch.delenv("HERALD_AI_PROVIDER", raising=False)
    cfg_path = str(tmp_path / "config.json")
    assert main(["--config", cfg_path, "init", "--provider", "none", "--categories", "mea"]) == 0
    out = capsys.readouterr().out
    assert "categories (3)" in out
    assert int(out.split("sources to fetch:")[1].split()[0]) >= 35


def test_Should_PlaceEveryMeaProfileInTheDigestOrderAndMeaGroup(cfg):
    assert set(MEA) <= set(cfg.digest.profile_order)
    assert cfg.digest.groups["mea"].profiles == [p for p in cfg.digest.profile_order if p in MEA]


def test_Should_RouteEveryMeaSourceToValidProfilesWithValidTierAndStatus(cats, catalog):
    statuses = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}
    regional = [s for s in catalog if s.file == "mea.yaml"]
    for pid in MEA:
        ok = sum(s.status == "ok" and pid in s.route for s in regional)
        assert ok >= 10, (pid, ok)
    for s in regional:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route), s.id
        assert set(s.route) & set(MEA), s.id
        assert s.tier in (1, 2, 3) and s.status in statuses and s.type == "rss", s.id
        assert s.site and s.lang == "en", s.id
        assert s.status != "ok" or s.feed_url, s.id
        assert s.spectrum is None or (s.spectrum in SPECTRUM and "mea-geopolitics" in s.route), s.id


def test_Should_KeepPaywalledOutletsHeadlineOnly(catalog):
    by_id = {s.id: s for s in catalog}
    for sid in ("haaretz", "al-monitor", "news24", "africa-report"):
        assert by_id[sid].paywall, sid


def test_Should_GiveEveryMeaProfileTenOrMoreLiveSourcesAcrossTheFintechMarkets(cfg, catalog):
    live = select_sources(cfg, catalog)
    count: Counter[str] = Counter()
    fintech_countries: set[str] = set()
    for s in live:
        routes = [s.route] if isinstance(s.route, str) else s.route
        for pid in set(routes) & set(MEA):
            count[pid] += 1
        if "mea-fintech" in routes and s.country:
            fintech_countries.add(s.country)
    for pid in MEA:
        assert count[pid] >= 10, (pid, count[pid])
    assert {"NG", "KE", "ZA", "AE"} <= fintech_countries
