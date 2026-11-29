"""Stage 7: thresholds and caps (per profile, per group, global)."""

from __future__ import annotations

from collections import Counter

from ..models import Story
from .cluster import centroid
from .context import RunContext


def select(ctx: RunContext, stories: list[Story]) -> list[Story]:
    cfg = ctx.cfg.digest
    eligible = []
    for s in stories:
        if s.score is None or s.profile not in ctx.profiles:
            continue
        threshold = ctx.profiles[s.profile].threshold
        if s.score >= threshold or (s.must_keep and s.score >= cfg.watchlist_min_score):
            eligible.append(s)
    eligible.sort(key=lambda s: (-(s.score or 0), -len(s.outlets), s.primary.tier))

    group_of = {pid: g for g, grp in cfg.groups.items() for pid in grp.profiles}
    chosen_vecs: list = []
    per_profile: Counter[str] = Counter()
    per_group: Counter[str] = Counter()
    out: list[Story] = []
    for s in eligible:
        pid = s.profile or ""
        if per_profile[pid] >= ctx.profiles[pid].max_items:
            continue
        g = group_of.get(pid)
        if g and per_group[g] >= cfg.groups[g].max_items:
            continue
        vec = centroid(ctx, s)
        if vec is not None and any(float(vec @ v) >= cfg.diversity_threshold for v in chosen_vecs):
            continue  # another angle of a story already selected
        if vec is not None:
            chosen_vecs.append(vec)
        out.append(s)
        per_profile[pid] += 1
        if g:
            per_group[g] += 1
        if len(out) >= cfg.max_items:
            break
    ctx.stats.funnel["selected"] = len(out)
    return out
