"""Brazilian regional catalog (sources/br-regional.yaml) and the `sources.states` filter."""

from pathlib import Path

import pytest

from herald.catalog import SourceSpec, load_catalog, select_sources
from herald.config import Config, load_config
from herald.onboarding import all_categories

ROOT = Path(__file__).parent.parent
UFS = set(
    "AC AL AP AM BA CE DF ES GO MA MT MS MG PA PB PR PE PI RJ RN RS RO RR SC SP SE TO".split()
)


@pytest.fixture(scope="module")
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture(scope="module")
def regional(cfg):
    return [s for s in load_catalog(cfg) if s.file == "br-regional.yaml"]


def test_Should_GiveEveryRegionalEntryAValidRouteTierAndState(cfg, regional):
    profiles = all_categories(cfg)
    assert len(regional) >= 40
    for s in regional:
        assert isinstance(s.route, list) and s.route, s.id
        assert all(r in profiles and r.startswith("br-") for r in s.route), s.id
        assert s.tier in (1, 2, 3), s.id
        assert s.state in UFS, s.id
        assert s.country == "BR" and s.lang == "pt-BR" and s.type == "rss", s.id
        assert s.feed_url and s.status == "ok", s.id


def test_Should_CoverEveryMacroRegion(regional):
    regions = {
        "norte": {"AC", "AP", "AM", "PA", "RO", "RR", "TO"},
        "nordeste": {"AL", "BA", "CE", "MA", "PB", "PE", "PI", "RN", "SE"},
        "centro-oeste": {"DF", "GO", "MT", "MS"},
        "sudeste": {"ES", "MG", "RJ", "SP"},
        "sul": {"PR", "RS", "SC"},
    }
    states = {s.state for s in regional}
    for name, ufs in regions.items():
        assert len(states & ufs) >= 2, name


def test_Should_UseOnlyValidStateCodes_When_AnyCatalogEntryIsTagged(cfg):
    tagged = [s for s in load_catalog(cfg) if s.state]
    assert tagged
    assert all(s.state in UFS and s.country == "BR" for s in tagged)


def _spec(sid: str, tier: int, state: str | None = None) -> SourceSpec:
    return SourceSpec(id=sid, name=sid, type="rss", tier=tier, state=state, status="ok")


def test_Should_SelectEveryState_When_StatesIsEmpty():
    cfg = Config(sources={"max_tier": 2})
    specs = [_spec("national", 1), _spec("rs-paper", 2, "RS"), _spec("ce-paper", 2, "CE")]
    assert [s.id for s in select_sources(cfg, specs)] == ["national", "rs-paper", "ce-paper"]


def test_Should_SkipOtherStatesAndKeepFollowedOnesAnyTier_When_StatesIsSet():
    cfg = Config(sources={"max_tier": 2, "states": ["rs"]})
    specs = [
        _spec("national", 1),
        _spec("national-niche", 3),
        _spec("rs-paper", 2, "RS"),
        _spec("rs-portal", 3, "RS"),
        _spec("ce-paper", 2, "CE"),
    ]
    assert [s.id for s in select_sources(cfg, specs)] == ["national", "rs-paper", "rs-portal"]
