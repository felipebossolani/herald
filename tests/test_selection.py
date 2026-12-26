"""Selection: same-story merge, per-category floor, automatic total."""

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
