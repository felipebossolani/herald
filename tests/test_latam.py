"""Latin America region (latam-politics, latam-economy, latam-tech) and its sources."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.cli import main
from herald.config import load_config
from herald.onboarding import all_categories, render_list, resolve
from herald.pipeline.prompts import scoring_system

ROOT = Path(__file__).parent.parent
LATAM = ["latam-economy", "latam-politics", "latam-tech"]
COUNTRIES = {"AR", "MX", "CL", "CO", "PE", "UY"}
SPECTRUM = {"left", "center-left", "center", "center-right", "right", "official"}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def cats(cfg):
    return all_categories(cfg)


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


def _latam(catalog):
    return [s for s in catalog if s.file == "latam.yaml"]


def test_Should_LoadEveryLatamProfileWithBilingualNamesAndGuidance(cats):
    for pid in LATAM:
        p = cats[pid]
        assert p.category == "latam", pid
        assert p.names["pt-BR"] and p.names["en"] and p.names["pt-BR"] != pid, pid
        assert len(p.keywords) >= 15 and len(p.description) > 100, pid
        for section in ("Relevant", "Ignore", "Scoring rubric", "Output"):
            assert p.section(section), f"{pid} missing '{section}'"
        assert p.section("Scoring rubric") in scoring_system(p), pid


def test_Should_TellTheScorerToWeighBrazilRelevance(cats):
    for pid in LATAM:
        assert "brazil" in cats[pid].section("Scoring rubric").lower(), pid
    assert "mercosur" in cats["latam-economy"].section("Relevant").lower()
    assert "commodit" in cats["latam-economy"].section("Relevant").lower()
    assert "election" in cats["latam-politics"].section("Relevant").lower()


def test_Should_SelectLatam_When_UsingTheLatamGroupOrIds(cats):
    assert resolve(["latam"], cats) == sorted([*LATAM, "latam-sports"])
    assert resolve(["latam-tech br-markets"], cats) == ["latam-tech", "br-markets"]
    listing = render_list(cats, ["latam-politics"], "en")
    assert "Latin America" in listing and "Latin America Politics" in listing
    assert "América Latina" in render_list(cats, [], "pt-BR")


def test_Should_ListLatamRightAfterBrazil(cats):
    order = resolve(["all"], cats)
    brazil = [c for c in order if cats[c].category == "brazil"]
    assert order[len(brazil) : len(brazil) + 4] == sorted([*LATAM, "latam-sports"])


def test_Should_FollowLatam_When_OnboardingWithCategoriesFlag(tmp_path, monkeypatch, capsys):
    for name in ("config.example.json", ".env.example"):
        (tmp_path / name).write_text((ROOT / name).read_text())
    (tmp_path / "profiles").symlink_to(ROOT / "profiles")
    (tmp_path / "sources").symlink_to(ROOT / "sources")
    monkeypatch.delenv("HERALD_AI_PROVIDER", raising=False)
    cfg_path = str(tmp_path / "config.json")
    assert main(["--config", cfg_path, "init", "--provider", "none", "--categories", "latam"]) == 0
    out = capsys.readouterr().out
    assert "categories (4)" in out
    assert int(out.split("sources to fetch:")[1].split()[0]) >= 40


def test_Should_PlaceEveryLatamCategoryInTheDigestOrderAndLatamGroup(cfg):
    assert set(LATAM) <= set(cfg.digest.section_order)
    assert cfg.digest.groups["latam"].profiles == [
        p for p in cfg.digest.section_order if p in LATAM
    ]


def test_Should_RouteEveryLatamSourceToValidProfilesWithValidTierAndStatus(cats, catalog):
    statuses = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}
    entries = _latam(catalog)
    assert len(entries) >= 50
    for s in entries:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route), s.id
        assert set(s.route) & set(LATAM), s.id
        assert s.tier in (1, 2, 3) and s.status in statuses and s.type == "rss", s.id
        assert s.site and s.lang in ("es", "en", "pt-BR"), s.id
        assert s.country in COUNTRIES or s.country is None, s.id
        assert s.status != "ok" or s.feed_url, s.id


def test_Should_LabelThePoliticalSpectrumOfEveryLatamPoliticsSource(catalog):
    politics = [s for s in _latam(catalog) if "latam-politics" in s.route]
    assert politics
    for s in politics:
        assert s.spectrum in SPECTRUM, s.id
    assert {s.spectrum for s in politics} >= {"left", "center-left", "center", "center-right"}


def test_Should_FlagSubscriptionOutletsAsPaywalledSoOnlyTheLedeIsUsed(catalog):
    by_id = {s.id: s for s in _latam(catalog)}
    for sid in ("la-nacion-ar", "la-tercera-politica", "diario-financiero", "el-tiempo-politica",
                "gestion", "el-observador-uy"):  # fmt: skip
        assert by_id[sid].paywall, sid


def test_Should_CoverEveryCountryWithLiveSources(cfg, catalog):
    live = [s for s in select_sources(cfg, catalog) if s.file == "latam.yaml"]
    per_country = Counter(s.country for s in live)
    for country in COUNTRIES:
        assert per_country[country] >= 4, (country, per_country[country])
    assert per_country[None] >= 3  # regional outlets


def test_Should_GiveEveryLatamCategoryTenOrMoreLiveSources(cfg, catalog):
    count: Counter[str] = Counter()
    for s in select_sources(cfg, catalog):
        routes = [s.route] if isinstance(s.route, str) else s.route
        for pid in set(routes) & set(LATAM):
            count[pid] += 1
    for pid in LATAM:
        assert count[pid] >= 10, (pid, count[pid])
