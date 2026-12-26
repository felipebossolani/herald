from pathlib import Path

import pytest

from herald.catalog import load_catalog
from herald.config import load_config
from herald.onboarding import all_categories
from herald.pipeline.prompts import enrichment_system, scoring_system
from herald.profiles import load_profiles

ROOT = Path(__file__).parent.parent
EXPECTED = {
    "br-markets",
    "br-economy",
    "br-politics",
    "br-regulatory",
    "br-fintech",
    "br-tech-startups",
    "us-markets",
    "us-economy-fed",
    "us-politics",
    "us-regulatory",
    "global-tech-ai",
    "global-fintech-crypto",
    "global-macro",
    "eu-markets",
    "eu-economy",
    "eu-politics",
    "eu-regulatory",
    "br-sports",
    "us-sports",
    "eu-sports",
    "latam-sports",
    "oceania-sports",
    "science",
    "health",
    "climate-energy",
    "culture",
    "startups-vc",
    "cybersecurity",
    "defense",
    "space",
    "commodities-agri",
    "autos-mobility",
    "games",
    "entertainment",
    "travel",
    "br-agro",
    "br-energy-infra",
    "br-justice",
    "br-real-estate",
    "apac-economy",
    "apac-tech",
    "apac-politics",
    "mea-geopolitics",
    "mea-economy",
    "mea-fintech",
    "ca-politics",
    "ca-economy",
    "latam-politics",
    "latam-economy",
    "latam-tech",
    "oceania-politics",
    "oceania-economy",
}


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def profiles(cfg):
    return all_categories(cfg)


def test_Should_ShipAllProfiles(cfg):
    assert set(all_categories(cfg)) == EXPECTED


def test_Should_LoadOnlyEnabledProfiles_When_ConfigListsThem(cfg):
    assert set(load_profiles(cfg)) == set(cfg.profiles.enabled)


def test_Should_HaveRubricIgnoreOutputAndBilingualNames(profiles):
    for p in profiles.values():
        for section in ("Relevant", "Ignore", "Scoring rubric", "Output"):
            assert p.section(section), f"{p.id} missing '{section}'"
        assert p.names.get("pt-BR") and p.names.get("en")
        assert p.output_schema["required"] == ["headline", "summary", "why_it_matters"]
        assert 0 < p.threshold <= 10 and p.max_items > 0


def test_Should_RouteEveryCatalogEntryToExistingProfiles(cfg, profiles):
    for s in load_catalog(cfg):
        routes = [s.route] if isinstance(s.route, str) else s.route
        assert all(r == "auto" or r in profiles for r in routes), s.id


def test_Should_ReferenceKnownProfilesInDigestConfig(cfg, profiles):
    assert set(cfg.digest.section_order) == EXPECTED
    for g in cfg.digest.groups.values():
        assert set(g.profiles) <= EXPECTED


def test_Should_DrawPoliticsFromBothSidesOfSpectrum(cfg):
    for country, pid in (("BR", "br-politics"), ("US", "us-politics")):
        labels = {
            s.spectrum
            for s in load_catalog(cfg)
            if s.spectrum and (pid == s.route or pid in s.route) and s.tier <= 2
        }
        assert {"left", "right"} & labels and ("center-left" in labels or "left" in labels)
        assert "right" in labels or "center-right" in labels, country


def test_Should_IncludeRubricInScoringAndBothLanguagesInEnrichmentPrompt(profiles):
    p = profiles["br-markets"]
    assert "Scoring" in scoring_system(p) and '"scores"' in scoring_system(p)
    system = enrichment_system(p, ["pt-BR", "en"])
    assert '"pt-BR", "en"' in system and "why_it_matters" in system
