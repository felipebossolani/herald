"""Oceania region (oceania-politics, oceania-economy) and its sources."""

from collections import Counter
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.cli import main
from herald.config import load_config
from herald.onboarding import all_categories, render_list, resolve
from herald.pipeline.prompts import scoring_system

ROOT = Path(__file__).parent.parent
OCEANIA = ["oceania-politics", "oceania-economy"]
SPECTRUM = {"left", "center-left", "center", "center-right", "right"}
STATUSES = {"ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"}
# country -> minimum working (status ok) sources routed to an Oceania category
COUNTRY_FLOOR = {"AU": 12, "NZ": 8, "FJ": 3, "WS": 3, "TO": 3, "SB": 3}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def cats(cfg):
    return all_categories(cfg)


@pytest.fixture(scope="module")
def catalog(cfg):
    return load_catalog(cfg)


def _routes(s):
    return [s.route] if isinstance(s.route, str) else s.route


def _oceania(sources):
    return [s for s in sources if set(_routes(s)) & set(OCEANIA)]


def test_Should_LoadEveryOceaniaProfileWithBilingualNamesAndGuidance(cats):
    for pid in OCEANIA:
        p = cats[pid]
        assert p.category == "oceania", pid
        assert p.names["pt-BR"] and p.names["en"] and p.names["pt-BR"] != pid, pid
        assert len(p.keywords) >= 15 and len(p.description) > 100, pid
        for section in ("Relevant", "Ignore", "Scoring rubric", "Output"):
            assert p.section(section), f"{pid} missing '{section}'"
        assert p.section("Scoring rubric") in scoring_system(p), pid


def test_Should_CoverCentralBanksAndThePacific_When_ScoringOceania(cats):
    economy = cats["oceania-economy"].section("Relevant").lower()
    assert "rba" in economy and "rbnz" in economy and "iron ore" in economy
    assert "pacific islands forum" in cats["oceania-politics"].section("Relevant").lower()
    for pid in OCEANIA:
        assert "brazil" in cats[pid].section("Relevant").lower(), pid


def test_Should_SelectOceania_When_UsingTheOceaniaGroupOrIds(cats):
    assert sorted(resolve(["oceania"], cats)) == sorted([*OCEANIA, "oceania-sports"])
    assert resolve(["oceania-economy apac-economy"], cats) == ["oceania-economy", "apac-economy"]
    listing = render_list(cats, ["oceania-economy"], "en")
    assert "Oceania" in listing and "Oceania Economy" in listing
    assert "Economia Oceania" in render_list(cats, [], "pt-BR")


def test_Should_FollowOceania_When_OnboardingWithCategoriesFlag(tmp_path, monkeypatch, capsys):
    for name in ("config.example.json", ".env.example"):
        (tmp_path / name).write_text((ROOT / name).read_text())
    (tmp_path / "profiles").symlink_to(ROOT / "profiles")
    (tmp_path / "sources").symlink_to(ROOT / "sources")
    monkeypatch.delenv("HERALD_AI_PROVIDER", raising=False)
    cfg_path = str(tmp_path / "config.json")
    assert (
        main(["--config", cfg_path, "init", "--provider", "none", "--categories", "oceania"]) == 0
    )
    out = capsys.readouterr().out
    assert "categories (3)" in out
    assert int(out.split("sources to fetch:")[1].split()[0]) >= 25


def test_Should_PlaceEveryOceaniaProfileInTheDigestOrderAndOceaniaGroup(cfg):
    assert set(OCEANIA) <= set(cfg.digest.section_order)
    assert cfg.digest.groups["oceania"].profiles == [
        p for p in cfg.digest.section_order if p in OCEANIA
    ]


def test_Should_RouteEveryOceaniaSourceToValidProfilesWithValidTierAndStatus(cats, catalog):
    entries = [s for s in catalog if s.file == "oceania.yaml"]
    for s in entries:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in cats for r in s.route), s.id
        assert set(s.route) & set(OCEANIA), s.id
        assert s.tier in (1, 2, 3) and s.status in STATUSES and s.type == "rss", s.id
        assert s.site and s.lang == "en", s.id
        assert s.status != "ok" or s.feed_url, s.id
        assert s.spectrum is None or (s.spectrum in SPECTRUM and "oceania-politics" in s.route), (
            s.id
        )


def test_Should_KeepRoutedApacSourcesFetchedForApacUsers(catalog):
    by_id = {s.id: s for s in catalog}
    for sid in ("abc-au-just-in", "abc-au-business", "guardian-australia", "rba-media-releases"):
        s = by_id[sid]
        assert s.file == "apac.yaml", sid
        assert any(r.startswith("apac-") for r in s.route), sid
        assert set(s.route) & set(OCEANIA), sid


def test_Should_KeepPaywalledOutletsHeadlineOnly(catalog):
    by_id = {s.id: s for s in catalog}
    for sid in ("afr", "crikey", "the-age", "nz-herald", "businessdesk-nz"):
        assert by_id[sid].paywall, sid


def test_Should_GiveEveryOceaniaCountryAFloorOfWorkingSources(catalog):
    ok = Counter(s.country for s in _oceania(catalog) if s.status == "ok")
    for country, floor in COUNTRY_FLOOR.items():
        assert ok[country] >= floor, (country, ok[country])


def test_Should_IncludeOfficialSources_When_AFeedExists(catalog):
    official = {s.country for s in _oceania(catalog) if s.official and s.status == "ok"}
    assert {"AU", "NZ", "FJ", "TO"} <= official


def test_Should_GiveEveryOceaniaCategoryTenOrMoreLiveSources(cfg, catalog):
    live = _oceania(select_sources(cfg, catalog))
    count: Counter[str] = Counter()
    for s in live:
        for pid in set(_routes(s)) & set(OCEANIA):
            count[pid] += 1
    for pid in OCEANIA:
        assert count[pid] >= 10, (pid, count[pid])
    assert set(COUNTRY_FLOOR) <= {s.country for s in live}
