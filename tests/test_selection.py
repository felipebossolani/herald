"""Selection: same-story merge, per-category floor, automatic total."""

import numpy as np

from herald.ai.base import Completion, NoLLM, Usage
from herald.pipeline.dedupe import dedupe
from herald.pipeline.select import select, total_items
from tests.test_pipeline_stages import story


class GroupingLLM:
    model = "fake"

    def __init__(self, reply: str):
        self.reply, self.calls = reply, []

    async def complete(self, system, user, **kw):
        self.calls.append(user)
        return Completion(self.reply, Usage(50, 5, 0), "fake")


def scored(title, profile, score, **kw):
    s = story(title, profile=profile, **kw)
    s.profile, s.score = profile, score
    return s


async def test_Should_MergeSameStoryIntoTopScored_When_ModelGroupsThem(ctx):
    a = scored("Spain's right wins majority", "markets", 9, source="guardian")
    b = scored("Copom mantém Selic", "markets", 8)
    c = scored("Direita vence eleição na Espanha", "markets", 7, source="g1")
    low = scored("Receita de bolo", "markets", 2)
    ctx.scorer = GroupingLLM('{"groups": [[1, 3], [2]]}')
    out = await dedupe(ctx, [a, b, c, low])
    assert out == [a, b, low]  # below-threshold stories are left alone
    assert [m.source_id for m in a.members] == ["guardian", "g1"]
    assert ctx.stats.funnel["merged"] == 1
    assert "[3] Direita vence eleição na Espanha" in ctx.scorer.calls[0]
    assert "Receita de bolo" not in ctx.scorer.calls[0]


async def test_Should_KeepUnrelatedStories_When_TheModelMixesUpTheNumbers(ctx):
    """Replies from the run of 2026-12-22 joined the ISS with a fire, and lost the fire."""
    iss = scored("Een van twee koelsystemen ruimtestation ISS uitgevallen", "tech", 9)
    fire = scored("Incêndio atinge 24 mil hectares de reserva na Amazônia", "markets", 8)
    iss_en = scored("ISS loses one of its two cooling loops", "tech", 7, source="b")
    fire_es = scored("Un incendio arrasa una reserva en la Amazonia", "markets", 6, source="c")
    axes = [(iss, (1, 0)), (fire, (0.1, 0.99)), (iss_en, (0.9, 0.4)), (fire_es, (0, 1))]
    ctx.vectors = {s.primary.id: np.array(v, np.float32) for s, v in axes}
    ctx.scorer = GroupingLLM('{"groups": [[1, 2, 3, 4]]}')

    out = await dedupe(ctx, [iss, fire, iss_en, fire_es])

    assert out == [iss, fire]
    assert [m.title for m in iss.members] == [iss.primary.title, iss_en.primary.title]
    assert [m.title for m in fire.members] == [fire.primary.title, fire_es.primary.title]


async def test_Should_KeepStories_When_ReplyIsInvalidOrNoProvider(ctx):
    a, b = scored("A", "markets", 9), scored("B", "markets", 8)
    ctx.scorer = GroupingLLM("not json")
    assert await dedupe(ctx, [a, b]) == [a, b]
    ctx.scorer = NoLLM()
    assert await dedupe(ctx, [a, b]) == [a, b]


def test_Should_GiveEveryCategoryAFloorSlot_When_OneCategoryDominates(ctx):
    ctx.cfg.digest.max_items = 3
    markets = [scored(f"m{n}", "markets", 9 - n * 0.1) for n in range(3)]
    tech = scored("LLM release", "tech", 6.5)
    picked = select(ctx, [*markets, tech])
    assert tech in picked and len(picked) == 3
    assert picked[-1] is tech  # output stays in score order


def test_Should_FillByScoreOnly_When_FloorDisabled(ctx):
    ctx.cfg.digest.max_items = 3
    ctx.cfg.digest.min_per_category = 0
    markets = [scored(f"m{n}", "markets", 9 - n * 0.1) for n in range(3)]
    tech = scored("LLM release", "tech", 6.5)
    assert tech not in select(ctx, [*markets, tech])


def test_Should_SizeTotalByCategories_When_Auto(ctx):
    assert ctx.cfg.digest.max_items == "auto"
    assert total_items(ctx) == 20  # 2 categories × 2, raised to the minimum
    ctx.profiles.update({f"p{n}": ctx.profiles["tech"] for n in range(30)})
    assert total_items(ctx) == 50  # 32 × 2, capped
    ctx.cfg.digest.max_items = 12
    assert total_items(ctx) == 12


def test_Should_GiveTheSlotsToTheBestCategories_When_MoreCategoriesThanSlots(ctx):
    base = ctx.profiles["tech"]
    ctx.profiles.clear()
    ctx.profiles.update({f"p{n:02}": base for n in range(52)})
    # the last categories in the listing have the best stories
    stories = [scored(f"story {n}", f"p{n:02}", 7 + n * 0.05) for n in range(52)]
    picked = select(ctx, stories)
    assert len(picked) == 50
    assert {"p51", "p50"} <= {s.profile for s in picked}
    assert not {"p00", "p01"} & {s.profile for s in picked}
