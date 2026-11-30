"""Canada region (ca-politics, ca-economy) and its English and French sources."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.cli import main
from herald.config import load_config
from herald.onboarding import all_categories, render_list, resolve
from herald.pipeline.prompts import scoring_system

ROOT = Path(__file__).parent.parent
CANADA = ["ca-politics", "ca-economy"]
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


def test_Should_LoadEveryCanadaProfileWithBilingualNamesAndGuidance(cats):
    for pid in CANADA:
        p = cats[pid]
        assert p.category == "canada", pid
        assert p.names["pt-BR"] and p.names["en"] and p.names["pt-BR"] != pid, pid
        assert len(p.keywords) >= 15 and len(p.description) > 100, pid
        for section in ("Relevant", "Ignore", "Scoring rubric", "Output"):
            assert p.section(section), f"{pid} missing '{section}'"
        assert p.section("Scoring rubric") in scoring_system(p), pid
        assert "brazil" in p.section("Relevant").lower(), pid
        # English keywords: French items are matched by meaning, not penalized for missing them
        assert p.speaks("en") and not p.speaks("fr"), pid


def test_Should_SelectCanada_When_UsingTheCanadaGroupShortcutOrIds(cats):
    assert resolve(["canada"], cats) == sorted(CANADA)
    assert resolve(["ca"], cats) == sorted(CANADA)
    assert resolve(["ca-economy eu-politics"], cats) == ["ca-economy", "eu-politics"]
    listing = render_list(cats, ["ca-economy"], "en")
    assert "Canada" in listing and "Canada Economy" in listing
    assert "Canadá" in render_list(cats, [], "pt-BR")


def test_Should_FollowCanada_When_OnboardingWithCategoriesFlag(tmp_path, monkeypatch, capsys):
    for name in ("config.example.json", ".env.example"):
        (tmp_path / name).write_text((ROOT / name).read_text())
    (tmp_path / "profiles").symlink_to(ROOT / "profiles")
    (tmp_path / "sources").symlink_to(ROOT / "sources")
    monkeypatch.delenv("HERALD_AI_PROVIDER", raising=False)
    cfg_path = str(tmp_path / "config.json")
    assert main(["--config", cfg_path, "init", "--provider", "none", "--categories", "ca"]) == 0
    out = capsys.readouterr().out
    assert "categories (2)" in out
    assert int(out.split("sources to fetch:")[1].split()[0]) >= 20


def test_Should_PlaceEveryCanadaProfileInTheDigestOrderAndCanadaGroup(cfg):
    assert set(CANADA) <= set(cfg.digest.section_order)
    order = cfg.digest.section_order
    assert cfg.digest.groups["canada"].profiles == [p for p in order if p in CANADA]


def test_Should_RouteEveryCanadaSourceToValidProfilesWithValidTierAndStatus(cats, catalog):
    statuses = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}
    regional = [s for s in catalog if s.file == "canada.yaml"]
    for s in regional:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route), s.id
        assert set(s.route) & set(CANADA), s.id
        assert s.tier in (1, 2, 3) and s.status in statuses and s.type == "rss", s.id
        assert s.site and s.lang in ("en", "fr") and s.country == "CA", s.id
        assert s.status != "ok" or s.feed_url, s.id
        assert s.status == "ok" or s.note, s.id
        assert s.spectrum is None or (s.spectrum in SPECTRUM and "ca-politics" in s.route), s.id


def test_Should_CoverEnglishFrenchAndOfficialSources(catalog):
    live = [s for s in catalog if s.file == "canada.yaml" and s.status == "ok"]
    for pid in CANADA:
        langs = Counter(s.lang for s in live if pid in s.route)
        assert langs["en"] >= 5 and langs["fr"] >= 3, (pid, langs)
    official = {s.id for s in live if s.official}
    assert {"bank-of-canada-press", "statcan-the-daily"} <= official


def test_Should_KeepNamedPaywalledOutletsHeadlineOnly(catalog):
    by_id = {s.id: s for s in catalog}
    for sid in ("globe-and-mail-politics", "globe-and-mail-business", "le-devoir-politique"):
        assert by_id[sid].paywall, sid


def test_Should_GiveEveryCanadaProfileTenOrMoreLiveSources(cfg, catalog):
    live = select_sources(cfg, catalog)
    count: Counter[str] = Counter()
    for s in live:
        routes = [s.route] if isinstance(s.route, str) else s.route
        for pid in set(routes) & set(CANADA):
            count[pid] += 1
    for pid in CANADA:
        assert count[pid] >= 10, (pid, count[pid])
