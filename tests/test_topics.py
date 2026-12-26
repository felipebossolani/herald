"""Topic categories of sources/topics.yaml: science, health, climate, culture, startups."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.cli import main
from herald.config import load_config
from herald.onboarding import all_categories, render_list, resolve
from herald.pipeline.prompts import scoring_system

ROOT = Path(__file__).parent.parent
TOPICS = ["science", "health", "climate-energy", "culture", "startups-vc"]


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def cats(cfg):
    return all_categories(cfg)


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


def test_Should_LoadEveryTopicProfileWithBilingualNamesAndGuidance(cats):
    for pid in TOPICS:
        p = cats[pid]
        assert p.category == "topics", pid
        assert p.names["pt-BR"] and p.names["en"] and p.names["pt-BR"] != pid, pid
        assert len(p.keywords) >= 15 and len(p.description) > 100, pid
        for section in ("Relevant", "Ignore", "Scoring rubric", "Output"):
            assert p.section(section), f"{pid} missing '{section}'"
        assert p.section("Scoring rubric") in scoring_system(p), pid


def test_Should_TellTheScorerToDiscountHypeAndUnreplicatedStudies(cats):
    for pid in ("science", "health"):
        ignore = cats[pid].section("Ignore").lower()
        assert "press-release hype" in ignore, pid
        assert "flag" in cats[pid].output_prompt.lower(), pid


def test_Should_SelectTopics_When_UsingTheTopicsGroupOrIds(cats):
    assert set(TOPICS) < set(resolve(["topics"], cats))
    assert resolve(["science culture"], cats) == ["science", "culture"]
    listing = render_list(cats, ["health"], "en")
    assert "Topics" in listing and "Health" in listing
    assert "Temas" in render_list(cats, [], "pt-BR")


def test_Should_FollowTopics_When_OnboardingWithCategoriesFlag(tmp_path, monkeypatch, capsys):
    for name in ("config.example.json", ".env.example"):
        (tmp_path / name).write_text((ROOT / name).read_text())
    (tmp_path / "profiles").symlink_to(ROOT / "profiles")
    (tmp_path / "sources").symlink_to(ROOT / "sources")
    monkeypatch.delenv("HERALD_AI_PROVIDER", raising=False)
    cfg_path = str(tmp_path / "config.json")
    assert main(["--config", cfg_path, "init", "--provider", "none", "--categories", "topics"]) == 0
    out = capsys.readouterr().out
    assert "categories (13)" in out
    assert int(out.split("sources to fetch:")[1].split()[0]) >= 50


def test_Should_PlaceEveryTopicInTheDigestOrderAndTopicsGroup(cfg):
    assert set(TOPICS) <= set(cfg.digest.section_order)
    group = cfg.digest.groups["topics"].profiles
    assert set(TOPICS) <= set(group)
    assert group == [p for p in cfg.digest.section_order if p in group]


def test_Should_RouteEveryTopicSourceToValidProfilesWithValidTierAndStatus(cats, catalog):
    statuses = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}
    topical = [s for s in catalog if s.file == "topics.yaml"]
    assert len(topical) >= 50
    for s in topical:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route), s.id
        assert set(s.route) & {*TOPICS, "br-energy-infra"}, s.id
        assert s.tier in (1, 2, 3) and s.status in statuses, s.id
        assert s.type in ("rss", "html_list", "govbr_news"), s.id
        assert s.site and s.lang in ("pt-BR", "en"), s.id
        assert s.status != "ok" or s.feed_url or {"list_url", "org"} & set(s.options), s.id


def test_Should_GiveEveryTopicTenOrMoreLiveSourcesMixingBrazilAndGlobal(cfg, catalog):
    live = select_sources(cfg, catalog)
    count: Counter[str] = Counter()
    brazil: Counter[str] = Counter()
    for s in live:
        routes = [s.route] if isinstance(s.route, str) else s.route
        for pid in set(routes) & set(TOPICS):
            count[pid] += 1
            brazil[pid] += s.country == "BR"
    for pid in TOPICS:
        assert count[pid] >= 10, (pid, count[pid])
        assert 3 <= brazil[pid] < count[pid], (pid, brazil[pid])
