"""The 12 categories added in issue #208: files, sources, boundaries and upgrade safety."""

from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import pytest

from herald.catalog import load_catalog, select_sources
from herald.config import load_config
from herald.models import Item, Story
from herald.onboarding import all_categories, resolve
from herald.pipeline.prefilter import candidates
from herald.pipeline.prompts import scoring_system, scoring_user
from herald.profiles import load_profiles

ROOT = Path(__file__).parent.parent
TOPICS = [
    "autos-mobility",
    "commodities-agri",
    "cybersecurity",
    "defense",
    "entertainment",
    "games",
    "space",
    "travel",
]
BRAZIL = ["br-agro", "br-energy-infra", "br-justice", "br-real-estate"]
NEW = TOPICS + BRAZIL
FILES = ("topics-2.yaml", "br-topics.yaml")


@pytest.fixture
def cfg():
    return load_config(ROOT / "config.example.json")


@pytest.fixture
def cats(cfg):
    return all_categories(cfg)


@pytest.mark.parametrize("pid", NEW)
def test_Should_ShipACompleteProfile_When_CategoryIsNew(cats, pid):
    p = cats[pid]
    assert p.category == ("topics" if pid in TOPICS else "brazil")
    for lang in ("pt-BR", "en", "es", "fr", "it", "de"):
        assert p.names[lang] and p.names[lang] != pid, lang
    for section in ("Relevant", "Ignore", "Scoring rubric", "Output"):
        assert p.section(section), section
    assert len(p.keywords) >= 15
    assert p.goes_to


def test_Should_IncludeNewCategories_When_FollowingTheirGroup(cats):
    assert set(TOPICS) <= set(resolve(["topics"], cats))
    assert set(BRAZIL) <= set(resolve(["br"], cats))


def test_Should_HaveEnoughLiveSources_When_CategoryIsNew(cfg):
    cfg.profiles.enabled = []
    count: Counter[str] = Counter()
    for s in select_sources(cfg, load_catalog(cfg)):
        if isinstance(s.route, list):
            count.update(set(s.route) & set(NEW))
    assert {pid: n for pid in NEW if (n := count[pid]) < 6} == {}


def test_Should_FetchNothingNew_When_AnExistingConfigListsOldCategories(cfg):
    catalog = load_catalog(cfg)
    added = [s for s in catalog if s.file in FILES]
    assert added
    for s in added:
        assert isinstance(s.route, list) and set(s.route) <= set(NEW), s.id
    assert not set(NEW) & set(cfg.profiles.enabled)
    assert not [s.id for s in added if candidates(s.route, cfg.profiles.enabled, s.region)]


def test_Should_NameRealCategories_When_DrawingALine(cats):
    for pid, p in cats.items():
        assert set(p.goes_to) <= set(cats) - {pid}, pid


def test_Should_KeepTheOldPrompt_When_TheNeighbourIsNotFollowed(cfg):
    cfg.profiles.enabled = ["br-economy", "culture"]
    alone = load_profiles(cfg)
    assert alone["culture"].goes_to == {}
    assert "Belongs to another section" not in scoring_system(alone["culture"])
    cfg.profiles.enabled = ["culture", "entertainment"]
    both = load_profiles(cfg)
    assert set(both["culture"].goes_to) == {"entertainment"}
    assert "- entertainment: " in scoring_system(both["culture"])


def test_Should_MarkOnlyItemsScoredForBoth_When_TheLineApplies(cfg):
    cfg.profiles.enabled = ["culture", "entertainment"]
    culture = load_profiles(cfg)["culture"]

    def prompt(profiles: list[str]) -> str:
        it = Item(
            source_id="x",
            source_name="X",
            source_type="rss",
            url="https://example.com/a",
            title="Studio merger closes",
            published_at=datetime(2026, 12, 25, tzinfo=UTC),
            lang="en",
            profiles=profiles,
        )
        return scoring_user([("s1", Story(id="s1", primary=it, members=[it]))], culture)

    assert "Also scored for: entertainment" in prompt(["culture", "entertainment"])
    assert "Also scored for" not in prompt(["culture"])
