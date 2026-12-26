"""Second same-story check, on the written entries (#198)."""

import json
import re

import numpy as np
import pytest

from herald.ai.base import Completion, NoLLM, Usage
from herald.pipeline import run as pipeline
from herald.pipeline.dedupe import dedupe
from herald.pipeline.normalize import drop_seen
from tests.conftest import fixture_bytes
from tests.test_selection import GroupingLLM, scored

CASE = json.loads(fixture_bytes("dedupe/copom.json"))["stories"]


class EventLLM:
    """Stands in for a model that recognises one event: groups the entries matching `event`.
    It only sees the prompt, so it finds nothing the prompt does not show."""

    model = "fake"

    def __init__(self, event: str):
        self.event, self.calls = event, []

    async def complete(self, system, user, **kw):
        self.calls.append(user)
        entries = re.findall(r"^\[(\d+)\] (.*(?:\n    .*)?)", user, re.M)
        hits = [int(n) for n, text in entries if re.search(self.event, text)]
        return Completion(json.dumps({"groups": [hits]}), Usage(50, 5, 0), "fake")


class CaseWriter:
    """Writes the entries given per original headline, in every language."""

    model = "fake"

    def __init__(self, texts: dict[str, dict]):
        self.texts = texts

    async def complete(self, system, user, **kw):
        title = re.search(r"^Title: (.*)$", user, re.M).group(1)
        return Completion(json.dumps(self.texts[title]), Usage(50, 5, 0), "fake")


COPOM = r"Copom (holds|mantém)"


@pytest.fixture
def case(ctx):
    ctx.cfg.output.languages = ["pt-BR", "en"]
    ctx.cfg.sources.full_text = False
    ctx.writer = CaseWriter({c["title"]: c["text"] for c in CASE})
    return [
        scored(
            c["title"],
            "markets",
            c["score"],
            source=c["source"],
            source_name=c["outlet"],
            url=c["url"],
        )
        for c in CASE
    ]


def write(ctx, *headlines):
    """Selected stories whose entries carry `headlines`."""
    stories = [scored(f"t{n}", "markets", 9 - n * 0.1) for n in range(len(headlines))]
    ctx.cfg.output.languages = ["en"]
    ctx.cfg.sources.full_text = False
    ctx.writer = CaseWriter(
        {f"t{n}": {"en": {"headline": h, "summary": h}} for n, h in enumerate(headlines)}
    )
    return stories


async def test_Should_PublishOneCopomStory_When_ColumnHeadlineWasAMetaphor(ctx, case):
    ctx.scorer = EventLLM(COPOM)
    stories = await dedupe(ctx, case)
    assert len(stories) == 4  # the original headlines do not show the duplicate

    briefs = await pipeline.stage_enrich(ctx, stories)

    assert [b.story_id for b in briefs] == [s.id for s in case[:3]]
    assert [r.name for r in briefs[0].sources] == ["Correio do Estado", "Estadão Economia"]
    assert briefs[0].sources[1].url == CASE[3]["url"]
    assert ctx.stats.funnel["merged_late"] == 1
    md, _ = pipeline.stage_render(ctx, briefs)
    assert md["pt-BR"].count("### Copom mantém") == md["en"].count("### Copom holds") == 1
    assert "27 de janeiro" not in md["pt-BR"] and "January 27" not in md["en"]


async def test_Should_AskOnceWithOneLanguage_When_BriefingHasSeveral(ctx, case):
    ctx.scorer = EventLLM(COPOM)
    await pipeline.stage_enrich(ctx, case)
    assert len(ctx.scorer.calls) == ctx.stats.ai["recheck"].calls == 1
    assert "Copom holds" in ctx.scorer.calls[0] and "Copom mantém" not in ctx.scorer.calls[0]


async def test_Should_NotBringMergedStoryBack_When_NextRunFetchesIt(ctx, case):
    ctx.scorer = EventLLM(COPOM)
    briefs = await pipeline.stage_enrich(ctx, case)
    pipeline.record_history(ctx, case, briefs)
    assert drop_seen(ctx, [s.primary for s in case]) == []


@pytest.mark.parametrize("scorer", [GroupingLLM("not json"), NoLLM()])
async def test_Should_KeepEveryStory_When_CheckFailsOrNoProvider(ctx, case, scorer):
    ctx.scorer = scorer
    briefs = await pipeline.stage_enrich(ctx, case)
    assert len(briefs) == 4
    assert "merged_late" not in ctx.stats.funnel and not ctx.stats.failures


async def test_Should_KeepDifferentEventsApart_When_TheyShareATopic(ctx):
    stories = write(
        ctx,
        "Flamengo beat Santos 2-0",
        "Palmeiras beat Bahia 1-0",
        "Itaúsa profit rises 5%",
        "Vale profit falls 3%",
        "Fans react to Flamengo's win over Santos",
    )
    ctx.scorer = EventLLM("Flamengo.*Santos")
    briefs = await pipeline.stage_enrich(ctx, stories)
    assert [b.story_id for b in briefs] == [s.id for s in stories[:4]]


@pytest.mark.parametrize(("cosine", "left"), [(0.2, 3), (0.7, 2)])
async def test_Should_CompareTheWrittenEntries_When_TheModelGroupsThem(
    ctx, monkeypatch, cosine, left
):
    stories = write(ctx, "Copom holds the Selic", "The knot in the rope", "Fire in the Amazon")
    ctx.scorer = EventLLM("Copom|knot")
    written = []

    def embed(texts):
        written.extend(texts)
        return np.array([[1, 0], [cosine, (1 - cosine**2) ** 0.5], [0, 1]], np.float32)

    ctx.embedder = object()
    monkeypatch.setattr(ctx, "embed", embed)
    briefs = await pipeline.stage_enrich(ctx, stories)
    assert len(briefs) == left
    assert written[1].startswith("The knot in the rope")


async def test_Should_IgnoreReply_When_ItWouldMergeMostOfTheBriefing(ctx):
    stories = write(ctx, *(f"Event {n}" for n in range(8)))
    ctx.scorer = EventLLM("Event")
    assert len(await pipeline.stage_enrich(ctx, stories)) == 8
    assert all(len(s.members) == 1 for s in stories)


async def test_Should_ShowShortExcerpt_When_FeedHasOne(ctx):
    a = scored("Copom mantém Selic", "markets", 9)
    b = scored("A quimioterapia e o câncer", "markets", 8, lede="Copom mantém juros. " + "x " * 300)
    ctx.scorer = EventLLM(COPOM)
    assert await dedupe(ctx, [a, b]) == [a]
    assert max(len(line) for line in ctx.scorer.calls[0].splitlines()) < 200
