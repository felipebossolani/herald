"""Sources in any language: pre-filter, clustering and scoring do not favor pt/en.

Embeddings are recorded from the default multilingual model by
tests/fixtures/multilingual/record.py, so the similarities are real but no network is used.
"""

import json

import numpy as np
import pytest

from herald.models import Story
from herald.pipeline.cluster import cluster
from herald.pipeline.prefilter import item_text, prefilter
from herald.pipeline.prompts import scoring_system, scoring_user
from herald.profiles import load_profiles
from tests.conftest import FIXTURES, make_ctx, make_item

FX = FIXTURES / "multilingual"
ROWS = json.loads((FX / "items.json").read_text(encoding="utf-8"))
LANGS = ["es", "fr", "de", "it", "nl", "pl", "sv"]
# The model routes these as well as the others, but puts most of them at 0.55-0.80 from the
# English headline: joining them across languages is left to the LLM merge
ASIAN = ["ja", "zh-CN", "zh-TW", "ko", "hi", "id", "vi", "th", "ms"]


class RecordedEmbedder:
    cache_id = "recorded"

    def __init__(self) -> None:
        self.vectors = json.loads((FX / "vectors.json").read_text(encoding="utf-8"))["vectors"]

    def embed(self, texts: list[str]) -> np.ndarray:
        missing = [t for t in texts if t not in self.vectors]
        assert not missing, f"no recorded vector for {missing}; rerun record.py"
        return np.array([self.vectors[t] for t in texts], dtype=np.float32)


@pytest.fixture
def mctx(tmp_path):
    ctx = make_ctx(tmp_path)
    ctx.cfg.profiles.dir = str(FX / "profiles")
    ctx.profiles = load_profiles(ctx.cfg)
    ctx.embedder = RecordedEmbedder()
    return ctx


def item(story: str, lang: str):
    row = next(r for r in ROWS if r["story"] == story and r["lang"] == lang)
    it = make_item(row["title"], source=f"{story}-{lang}", lang=lang)
    it.meta["route"] = "auto"
    return it


@pytest.mark.parametrize("lang", LANGS + ASIAN)
@pytest.mark.parametrize(("story", "profile"), [("ecb", "economy"), ("nvidia", "tech")])
def test_Should_KeepAndRouteItemLikeItsEnglishVersion_When_WrittenInAnotherLanguage(
    mctx, story, profile, lang
):
    en, other = item(story, "en"), item(story, lang)
    kept = prefilter(mctx, [en, other])
    assert other in kept
    assert other.profiles[0] == en.profiles[0] == profile
    # English keywords do not hold the translation back
    assert other.best_relevance >= en.best_relevance - (0.15 if lang in LANGS else 0.2)


def test_Should_StillCountKeywordMisses_When_ItemIsInAKeywordLanguage(mctx):
    amd = item("amd", "en")  # no keyword of `tech` in the headline
    prefilter(mctx, [amd])
    vec = mctx.vectors[amd.id]
    cos = float(vec @ mctx.profile_vectors["tech"])
    sim = min(1.0, max(0.0, (cos - 0.10) / 0.50))
    w = mctx.cfg.prefilter.weights
    assert amd.relevance["tech"] == round(w.embedding * sim + w.tier * 0.5, 4)


def _stories(mctx, items):
    mctx.embed_items(items, item_text)
    for it in items:
        it.relevance = {"x": 0.9 if it.lang == "en" else 0.5}
        it.profiles = ["economy"]
    return cluster(mctx, items)


@pytest.mark.parametrize("lang", LANGS)
@pytest.mark.parametrize("story", ["ecb", "nvidia"])
def test_Should_ClusterWithTheEnglishDuplicate_When_WrittenInAnotherLanguage(mctx, story, lang):
    en, other = item(story, "en"), item(story, lang)
    stories = _stories(mctx, [en, other, item("boe", "en"), item("amd", "en")])
    assert len(stories) == 3
    together = next(s for s in stories if s.primary.id in (en.id, other.id))
    assert {m.id for m in together.members} == {en.id, other.id}


def test_Should_GroupEveryLanguageIntoOneStory_And_KeepDistinctEventsApart(mctx):
    items = [item(r["story"], r["lang"]) for r in ROWS if r["lang"] not in ASIAN]
    stories = _stories(mctx, items)
    by_story = {s.primary.title: {m.lang for m in s.members} for s in stories}
    assert len(stories) == 4
    assert sorted(len(langs) for langs in by_story.values()) == [1, 1, 8, 8]


def test_Should_JoinAtTheLowerCosine_Only_When_LanguagesDifferAndNamesMatch(mctx):
    def pair(lang_b: str, title_b: str, cos: float):
        a = make_item("ECB cuts rates to 2%, Lagarde says", source="a", lang="en")
        b = make_item(title_b, source="b", lang=lang_b)
        for it in (a, b):
            it.relevance, it.profiles = {"economy": 0.8}, ["economy"]
        mctx.vectors[a.id] = np.array([1.0, 0.0])
        mctx.vectors[b.id] = np.array([cos, np.sqrt(1 - cos**2)])
        return len(cluster(mctx, [a, b]))

    assert pair("de", "EZB senkt Zinsen auf 2 Prozent, sagt Lagarde", 0.80) == 1
    assert pair("en-GB", "ECB lowers rates to 2%, Lagarde says", 0.80) == 2  # same language
    assert pair("de", "EZB senkt Zinsen, Notenbank vorsichtig", 0.80) == 2  # no shared anchors
    assert pair("de", "EZB senkt Zinsen auf 2 Prozent, sagt Lagarde", 0.70) == 2  # too far


def test_Should_TellTheScorerToJudgeContentNotLanguage(mctx):
    system = scoring_system(mctx.profiles["economy"])
    assert "any language" in system
    s = Story(id="x", primary=item("ecb", "pl"), members=[item("ecb", "pl")])
    assert "lang: pl" in scoring_user([("s1", s)], mctx.profiles["economy"])
