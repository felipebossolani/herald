"""Stage 7: thresholds and caps.

Two passes over the eligible stories, best first:
1. floor: each enabled category gets up to `digest.min_per_category` stories, so a quiet
   category is not crowded out by a busy one (with more categories than the automatic total has
   slots, starting from the categories with the best stories);
2. fill: the remaining slots go to the highest scores, within the per-category caps
   (`max_items` in each profile) and the optional per-group caps.
The total is `digest.max_items`, or with "auto" two per enabled category within 20–50.
"""

from __future__ import annotations

from collections import Counter

from ..models import Story
from .cluster import centroid
from .context import RunContext
from .dedupe import eligible

AUTO_PER_CATEGORY, AUTO_MIN, AUTO_MAX = 2, 20, 50


def total_items(ctx: RunContext) -> int:
    n = ctx.cfg.digest.max_items
    if n == "auto":
        return max(AUTO_MIN, min(AUTO_MAX, AUTO_PER_CATEGORY * len(ctx.profiles)))
    return int(n)


def select(ctx: RunContext, stories: list[Story]) -> list[Story]:
    cfg = ctx.cfg.digest
    pool = eligible(ctx, stories)
    limit = total_items(ctx)
    group_of = {pid: g for g, grp in cfg.groups.items() for pid in grp.profiles}
    chosen_vecs: list = []
    per_profile: Counter[str] = Counter()
    per_group: Counter[str] = Counter()
    taken: set[int] = set()

    def take(s: Story, floor: bool) -> None:
        pid = s.profile or ""
        g = group_of.get(pid)
        if len(taken) >= limit or per_profile[pid] >= ctx.profiles[pid].max_items:
            return
        cap = cfg.groups[g].max_items if g else None
        if not floor and cap is not None and per_group[g] >= cap:
            return
        vec = centroid(ctx, s)
        if vec is not None and any(float(vec @ v) >= cfg.diversity_threshold for v in chosen_vecs):
            return  # another angle of a story already selected
        if vec is not None:
            chosen_vecs.append(vec)
        taken.add(id(s))
        per_profile[pid] += 1
        if g:
            per_group[g] += 1

    if cfg.min_per_category:
        crowded = len(ctx.profiles) > AUTO_MAX
        for pid in dict.fromkeys(s.profile or "" for s in pool) if crowded else ctx.profiles:
            for s in pool:
                if per_profile[pid] >= cfg.min_per_category:
                    break
                if s.profile == pid and id(s) not in taken:
                    take(s, floor=True)
    for s in pool:
        if id(s) not in taken:
            take(s, floor=False)
    out = [s for s in pool if id(s) in taken]
    ctx.stats.funnel["selected"] = len(out)
    return out
