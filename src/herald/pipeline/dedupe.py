"""Stage 6b: merge eligible stories that report the same event.

Clustering by embeddings misses the same story told by different outlets, often in other
languages (cosine 0.6–0.7, while distinct stories on one topic reach 0.75). One call to the
scoring model over the eligible headlines groups them; each group collapses into its
top-scored story, which keeps every outlet as a member. Without an AI provider, or if the
call fails, stories pass through unchanged and the embedding diversity check in `select`
remains the only guard.
"""

from __future__ import annotations

import logging

from ..ai.base import NoLLM, parse_json
from ..models import Story
from .context import RunContext
from .prompts import UNTRUSTED

log = logging.getLogger(__name__)

MAX_STORIES = 150

SYSTEM = f"""You deduplicate the candidate list of a daily news briefing.
Group the numbered headlines that report the same event or development, even when the outlets,
wording or languages differ. Follow-ups, reactions and analysis of one specific event belong to
that event's group (e.g. "X votes", "X results" and "reactions to X result" are one group).
Different events on the same broad topic are NOT the same story (two different matches of one
league, two different companies' earnings, two different bills).
- {UNTRUSTED}
Reply with one JSON object and nothing else: {{"groups": [[1, 4, 9], [2, 7]]}}
List only groups with two or more numbers; each number at most once."""


def eligible(ctx: RunContext, stories: list[Story]) -> list[Story]:
    """Stories above their category's threshold (or watchlisted), best first."""
    cfg = ctx.cfg.digest
    out = []
    for s in stories:
        if s.score is None or s.profile not in ctx.profiles:
            continue
        if s.score >= ctx.profiles[s.profile].threshold or (
            s.must_keep and s.score >= cfg.watchlist_min_score
        ):
            out.append(s)
    out.sort(key=lambda s: (-(s.score or 0), -len(s.outlets), s.primary.tier))
    return out


def _line(n: int, s: Story) -> str:
    it = s.primary
    return f"[{n}] {it.title} — {it.source_name or it.source_id} ({it.lang})"


def merge_groups(stories: list[Story], groups: list[list[int]]) -> list[Story]:
    """Collapse each group (1-based indexes into `stories`) into its first, best-ranked story."""
    dropped: set[int] = set()
    for group in groups:
        idx = sorted({i - 1 for i in group if isinstance(i, int) and 0 < i <= len(stories)})
        idx = [i for i in idx if i not in dropped]
        if len(idx) < 2:
            continue
        lead = stories[idx[0]]
        seen = {m.id for m in lead.members}
        for i in idx[1:]:
            for m in stories[i].members:
                if m.id not in seen:
                    lead.members.append(m)
                    seen.add(m.id)
            dropped.add(i)
    return [s for i, s in enumerate(stories) if i not in dropped]


async def dedupe(ctx: RunContext, stories: list[Story]) -> list[Story]:
    pool = eligible(ctx, stories)[:MAX_STORIES]
    if len(pool) < 2 or isinstance(ctx.scorer, NoLLM):
        return stories
    user = "Headlines:\n" + "\n".join(_line(n, s) for n, s in enumerate(pool, 1))
    try:
        c = await ctx.scorer.complete(SYSTEM, user, json_schema={"type": "object"})
        ctx.meter.record("dedupe", c)
        data = parse_json(c.text)
        groups = data.get("groups", []) if isinstance(data, dict) else []
        groups = [g for g in groups if isinstance(g, list)]
    except Exception as e:  # provider error or invalid reply: keep the stories as they are
        log.warning("dedupe failed, keeping stories unmerged: %s", e)
        return stories
    kept = {id(s) for s in merge_groups(pool, groups)}
    merged = len(pool) - len(kept)
    ctx.stats.funnel["merged"] = merged
    pooled = {id(s) for s in pool}
    return [s for s in stories if id(s) not in pooled or id(s) in kept]
