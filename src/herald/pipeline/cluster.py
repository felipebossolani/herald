"""Stage 5: group items about the same story; choose the best source.

Greedy single pass over items sorted by relevance: an item joins the first
cluster whose seed is similar enough (embedding cosine, or title shingle
Jaccard without embeddings) and close enough in time. Wire copies with the
same agency and similar titles join regardless of outlet.

Multilingual embeddings score a close translation lower than a same-language copy
(0.79-0.95 in tests/fixtures/multilingual), so items in different languages join at a
lower cosine when their headlines also share at least two anchors (names, acronyms,
numbers), or one number when a headline is in Arabic or Hebrew. Looser cross-language pairs
are left to the LLM merge in `dedupe`.

The default model also puts unrelated Korean headlines above the threshold: of 406 pairs it
matched in one day of Korean news, 342 had next to no text in common. Two items in the
same Chinese, Japanese or Korean edition therefore need some characters in common as well.
"""

from __future__ import annotations

import numpy as np

from ..models import Item, Story
from ..text.match import jaccard, shared_names, shingles
from ..text.wire import is_wire_origin
from .context import RunContext

WIRE_TITLE_JACCARD = 0.45
CROSS_LANGUAGE_MARGIN = 0.08  # subtracted from cluster.threshold for different languages
CROSS_LANGUAGE_ANCHORS = 2
CJK = {"ja", "ko", "zh"}
CJK_MIN_JACCARD = 0.05  # same story, other words: seen from 0.05 up


def _base_lang(it: Item) -> str:
    return it.lang.split("-")[0].lower()


def representative(members: list[Item]) -> Item:
    """Best source: wire origin > lower tier > not paywalled > has text > earliest."""
    return min(
        members,
        key=lambda i: (
            not is_wire_origin(i.url, i.wire),
            i.source_type == "google_news",
            i.tier,
            i.paywall,
            not (i.text or i.lede),
            i.published_at,
        ),
    )


def _similar(ctx: RunContext, a: Item, b: Item, sa: set[str], sb: set[str]) -> bool:
    gap = abs((a.published_at - b.published_at).total_seconds()) / 3600
    if gap > ctx.cfg.cluster.max_gap_hours:
        return False
    if a.wire and a.wire == b.wire and jaccard(sa, sb) >= WIRE_TITLE_JACCARD:
        return True
    va, vb = ctx.vectors.get(a.id), ctx.vectors.get(b.id)
    if va is not None and vb is not None:
        cos = float(np.dot(va, vb))
        if cos >= ctx.cfg.cluster.threshold:
            # not between zh-CN and zh-TW: the two scripts write the same words differently
            unsure = a.lang == b.lang and _base_lang(a) in CJK
            return not unsure or jaccard(sa, sb) >= CJK_MIN_JACCARD
        return (
            _base_lang(a) != _base_lang(b)
            and cos >= ctx.cfg.cluster.threshold - CROSS_LANGUAGE_MARGIN
            and shared_names(a.title, b.title, CROSS_LANGUAGE_ANCHORS)
        )
    return jaccard(sa, sb) >= ctx.cfg.cluster.lexical_threshold


def cluster(ctx: RunContext, items: list[Item]) -> list[Story]:
    ordered = sorted(items, key=lambda i: (-i.must_keep, -i.best_relevance))
    seeds: list[tuple[Item, set[str], list[Item]]] = []
    for it in ordered:
        sh = shingles(it.title)
        for seed, seed_sh, members in seeds:
            if _similar(ctx, seed, it, seed_sh, sh):
                members.append(it)
                break
        else:
            seeds.append((it, sh, [it]))

    stories = []
    for seed, _, members in seeds:
        rep = representative(members)
        profiles = list(dict.fromkeys(seed.profiles + rep.profiles))[:2]
        rep.profiles = profiles
        for m in members:
            if m is not rep:
                for pid, r in m.relevance.items():
                    rep.relevance[pid] = max(rep.relevance.get(pid, 0), r)
                rep.must_keep = rep.must_keep or m.must_keep
                rep.watch_hits = list(dict.fromkeys(rep.watch_hits + m.watch_hits))
        others = sorted(
            (m for m in members if m is not rep), key=lambda i: (i.tier, i.published_at)
        )
        stories.append(Story(id=rep.id, primary=rep, members=[rep, *others]))

    stories = drop_repeats(ctx, stories)
    ctx.stats.funnel["clusters"] = len(stories)
    return stories


def centroid(ctx: RunContext, story: Story) -> np.ndarray | None:
    vecs = [ctx.vectors[m.id] for m in story.members if m.id in ctx.vectors]
    if not vecs:
        return None
    c = np.mean(vecs, axis=0)
    n = np.linalg.norm(c)
    return c / n if n else c


def drop_repeats(ctx: RunContext, stories: list[Story]) -> list[Story]:
    """Drop stories that match one published in the last N days (unless watchlisted)."""
    past = ctx.store.recent_embeddings(ctx.cfg.history.repeat_window_days)
    if past is None or ctx.embedder is None:
        return stories
    out = []
    for s in stories:
        c = centroid(ctx, s)
        if c is not None and not s.must_keep and past.shape[1] == c.shape[0]:
            if float(np.max(past @ c)) >= ctx.cfg.history.repeat_similarity:
                continue
        out.append(s)
    return out
