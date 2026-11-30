"""Asia-Pacific region (apac-economy, apac-tech, apac-politics) and its sources."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.cli import main
from herald.config import load_config
from herald.onboarding import all_categories, render_list, resolve
from herald.pipeline.prompts import scoring_system

ROOT = Path(__file__).parent.parent
APAC = ["apac-economy", "apac-tech", "apac-politics"]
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


def test_Should_LoadEveryApacProfileWithBilingualNamesAndGuidance(cats):
    for pid in APAC:
        p = cats[pid]
        assert p.category == "apac", pid
        assert p.names["pt-BR"] and p.names["en"] and p.names["pt-BR"] != pid, pid
        assert len(p.keywords) >= 15 and len(p.description) > 100, pid
        for section in ("Relevant", "Ignore", "Scoring rubric", "Output"):
            assert p.section(section), f"{pid} missing '{section}'"
        assert p.section("Scoring rubric") in scoring_system(p), pid


def test_Should_TellTheScorerWhyAsiaMattersToBrazil(cats):
    for pid in APAC:
        assert "brazil" in cats[pid].section("Relevant").lower(), pid
    assert "brics" in cats["apac-economy"].section("Relevant").lower()
    assert "iron ore" in cats["apac-economy"].section("Relevant").lower()


def test_Should_SelectApac_When_UsingTheApacGroupOrIds(cats):
    assert resolve(["apac"], cats) == sorted(APAC)
    assert resolve(["apac-tech eu-politics"], cats) == ["apac-tech", "eu-politics"]
    listing = render_list(cats, ["apac-tech"], "en")
    assert "Asia-Pacific" in listing and "Asia-Pacific Tech" in listing
    assert "Ásia-Pacífico" in render_list(cats, [], "pt-BR")


def test_Should_FollowApac_When_OnboardingWithCategoriesFlag(tmp_path, monkeypatch, capsys):
    for name in ("config.example.json", ".env.example"):
        (tmp_path / name).write_text((ROOT / name).read_text())
    (tmp_path / "profiles").symlink_to(ROOT / "profiles")
    (tmp_path / "sources").symlink_to(ROOT / "sources")
    monkeypatch.delenv("HERALD_AI_PROVIDER", raising=False)
    cfg_path = str(tmp_path / "config.json")
    assert main(["--config", cfg_path, "init", "--provider", "none", "--categories", "apac"]) == 0
    out = capsys.readouterr().out
    assert "categories (3)" in out
    assert int(out.split("sources to fetch:")[1].split()[0]) >= 50


def test_Should_PlaceEveryApacProfileInTheDigestOrderAndApacGroup(cfg):
    assert set(APAC) <= set(cfg.digest.section_order)
    assert cfg.digest.groups["apac"].profiles == [p for p in cfg.digest.section_order if p in APAC]


def test_Should_RouteEveryApacSourceToValidProfilesWithValidTierAndStatus(cats, catalog):
    statuses = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}
    regional = [s for s in catalog if s.file == "apac.yaml"]
    for pid in APAC:
        ok = sum(s.status == "ok" and pid in s.route for s in regional)
        assert ok >= 10, (pid, ok)
    for s in regional:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route), s.id
        assert set(s.route) & set(APAC), s.id
        assert s.tier in (1, 2, 3) and s.status in statuses and s.type == "rss", s.id
        assert s.site and s.lang == "en", s.id
        assert s.status != "ok" or s.feed_url, s.id
        assert s.spectrum is None or (s.spectrum in SPECTRUM and "apac-politics" in s.route), s.id


def test_Should_KeepNamedPaywalledOutletsHeadlineOnly(catalog):
    by_id = {s.id: s for s in catalog}
    for sid in ("nikkei-asia", "scmp-business", "afr", "digitimes-asia", "caixin-global"):
        assert by_id[sid].paywall, sid


def test_Should_GiveEveryApacProfileTenOrMoreLiveSources(cfg, catalog):
    live = select_sources(cfg, catalog)
    count: Counter[str] = Counter()
    for s in live:
        routes = [s.route] if isinstance(s.route, str) else s.route
        for pid in set(routes) & set(APAC):
            count[pid] += 1
    for pid in APAC:
        assert count[pid] >= 10, (pid, count[pid])
