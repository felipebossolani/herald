"""Stage 6b: merge eligible stories that report the same event.

Clustering by embeddings misses the same story told by different outlets, often in other
languages (cosine 0.6–0.7, while distinct stories on one topic reach 0.75). One call to the
scoring model over the eligible headlines, each with a short excerpt, groups them; each group
collapses into its top-scored story, which keeps every outlet as a member. Without an AI
provider, or if the call fails, stories pass through unchanged and the embedding diversity check
in `select` remains the only guard.

`recheck` asks once more after enrichment, on the written headlines and summaries: an opinion
column under a metaphor only shows which event it is about once its entry is written.
"""

from __future__ import annotations

import logging

from ..ai.base import NoLLM, parse_json
from ..models import Brief, Story
from ..sources.base import clean_text
from .context import RunContext
from .enrich import source_refs
from .prompts import UNTRUSTED

log = logging.getLogger(__name__)

MAX_STORIES = 150
# Characters of text next to each headline: enough to name the event, cheap over 150 stories.
EXCERPT_CHARS = 160
WRITTEN_CHARS = 240

SYSTEM = f"""You deduplicate the candidate list of a daily news briefing.
Group the numbered stories that report the same event or development, even when the outlets,
wording or languages differ. Each has a headline and, when available, a short excerpt; a headline
can be a metaphor, so read both. Follow-ups, reactions, opinion columns and analysis of one
specific event belong to that event's group (e.g. "X votes", "X results" and "reactions to X
result" are one group).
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
    line = f"[{n}] {it.title} — {it.source_name or it.source_id} ({it.lang})"
    excerpt = clean_text(it.lede, EXCERPT_CHARS)
    return f"{line}\n    {excerpt}" if excerpt else line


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


async def _ask(ctx: RunContext, stage: str, lines: list[str]) -> list[list[int]] | None:
    """The groups the scoring model sees in `lines`; None on a provider error or invalid reply."""
    try:
        user = "Stories:\n" + "\n".join(lines)
        c = await ctx.scorer.complete(SYSTEM, user, json_schema={"type": "object"})
        ctx.meter.record(stage, c)
        data = parse_json(c.text)
        groups = data.get("groups", []) if isinstance(data, dict) else []
        return [g for g in groups if isinstance(g, list)]
    except Exception as e:
        log.warning("%s failed, keeping stories unmerged: %s", stage, e)
        return None


async def dedupe(ctx: RunContext, stories: list[Story]) -> list[Story]:
    pool = eligible(ctx, stories)[:MAX_STORIES]
    if len(pool) < 2 or isinstance(ctx.scorer, NoLLM):
        return stories
    groups = await _ask(ctx, "dedupe", [_line(n, s) for n, s in enumerate(pool, 1)])
    if groups is None:
        return stories
    kept = {id(s) for s in merge_groups(pool, groups)}
    merged = len(pool) - len(kept)
    ctx.stats.funnel["merged"] = merged
    pooled = {id(s) for s in pool}
    return [s for s in stories if id(s) not in pooled or id(s) in kept]


def _written(n: int, b: Brief) -> str:
    """One language is enough, and the same one for every story: English when it was written."""
    text = b.text.get("en") or next(iter(b.text.values()))
    return f"[{n}] {clean_text(text.headline)}\n    {clean_text(text.summary, WRITTEN_CHARS)}"


async def recheck(ctx: RunContext, stories: list[Story], briefs: list[Brief]) -> list[Brief]:
    """Merge written stories that report the same event, for every output language at once.

    The best-ranked story of a group keeps its text and takes over the members of the others, so
    its sources and the published history cover them. Freed slots stay empty."""
    if len(briefs) < 2 or isinstance(ctx.scorer, NoLLM) or not ctx.enrichment_enabled:
        return briefs
    groups = await _ask(ctx, "recheck", [_written(n, b) for n, b in enumerate(briefs, 1)])
    if groups is None:
        return briefs
    # Nothing refills the briefing after this point, and these stories were already merged once:
    # a reply that joins many of them is a bad reply, not many duplicates.
    if sum(len(g) - 1 for g in groups if g) > max(2, len(briefs) // 4):
        log.warning("recheck ignored: it would merge too many of %d stories", len(briefs))
        return briefs
    by_id = {s.id: s for s in stories}
    kept = {s.id: s for s in merge_groups([by_id[b.story_id] for b in briefs], groups)}
    ctx.stats.funnel["merged_late"] = len(briefs) - len(kept)
    return [
        b.model_copy(update={"sources": source_refs(kept[b.story_id])})
        for b in briefs
        if b.story_id in kept
    ]
