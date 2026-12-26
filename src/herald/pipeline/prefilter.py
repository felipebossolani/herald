"""Stage 4: cheap relevance pre-filter (no LLM).

relevance(item, profile) = w_emb * sim + w_kw * keyword_score + w_tier * tier_score

- sim: cosine between item (title + lede) and the profile description, rescaled
  from the typical sentence-embedding range [SIM_FLOOR, SIM_CEIL] to [0, 1].
  Without embeddings a neutral prior is used (higher for fixed routes).
- keyword_score: min(1, hits / 2) over the profile keywords. For an item in a language the
  profile's keywords are not written in (`keyword_languages`), a miss is not evidence: with
  embeddings the score is max(keyword_score, sim), so a German or Polish story is ranked by
  meaning instead of by English or Portuguese keywords. An item in a language the model
  cannot read (`FastEmbedder.unread`) has the neutral prior in both.
- tier_score: 1.0 / 0.5 / 0.0 for tiers 1 / 2 / 3.

Items outside the window and reader polls or quizzes (`is_reader_prompt`) are dropped first.
"""

from __future__ import annotations

import re
from collections import defaultdict
from urllib.parse import urlsplit

import numpy as np

from ..models import Item
from ..profiles import Profile
from ..text.match import find_terms, find_tickers
from .context import RunContext

SIM_FLOOR, SIM_CEIL = 0.10, 0.60
TIER_SCORE = {1: 1.0, 2: 0.5, 3: 0.0}

# Reader polls and quizzes are not news. Only unambiguous signals: a title that opens by asking
# the reader's own opinion and ends in "?", a quiz label or a /quiz/ path. "Poll", "Umfrage",
# "sondage", "encuesta", "sondaggio" and "enquete" are left alone: they also head reporting on
# opinion surveys, and in French "enquête" is an investigation.
_ASKS_READER = re.compile(
    r"^\W*(?:para (?:você|vocês|ti|usted|ustedes)|na (?:sua|tua) opinião"
    r"|o que (?:você|vocês) (?:acha|acham|pensa|pensam)"
    r"|in your (?:opinion|view)|what do you think|have your say"
    r"|en (?:su|tu) opinión|qué (?:opina|opinas|piensa|piensas)"
    r"|selon vous|à votre avis|et vous|qu'en pensez-vous"
    r"|secondo (?:voi|te)|cosa ne pensate|voi cosa ne pensate"
    r"|was (?:meinen|denken|halten) sie|wie (?:finden|sehen) sie|ihre meinung)\b.*\?\W*$",
    re.I | re.S,
)
_QUIZ_TITLE = re.compile(r"^\W*quiz\s*[:|–—-]", re.I)
_QUIZ_PATH = re.compile(r"/quiz(?:z|zes)?(?:/|$)", re.I)


def is_reader_prompt(it: Item) -> bool:
    """A reader poll or quiz rather than a story."""
    title = it.title.strip()
    return bool(
        _ASKS_READER.search(title)
        or _QUIZ_TITLE.search(title)
        or _QUIZ_PATH.search(urlsplit(it.url).path)
    )


def item_text(it: Item) -> str:
    return f"{it.title}. {it.lede[:300]}"


def profile_text(p: Profile) -> str:
    return f"{p.description} {' '.join(p.keywords)}"


CROSS_REGION = {None, "global", "topics"}


def candidates(
    route: str | list[str], profiles: dict[str, Profile], region: str | None = None
) -> list[str]:
    """Enabled profiles a source's items can go to. `auto` reaches the cross-region categories
    and those of the source's own region (`SourceSpec.region`), so a Spanish outlet's story
    never lands under Brazil Markets (#194)."""
    if route == "auto":
        return [
            pid for pid, p in profiles.items() if p.category in CROSS_REGION or p.category == region
        ]
    wanted = [route] if isinstance(route, str) else route
    return [p for p in wanted if p in profiles]


def prefilter(ctx: RunContext, items: list[Item]) -> list[Item]:
    cfg = ctx.cfg
    w = cfg.prefilter.weights
    tickers, watch_terms = cfg.watchlists.tickers(), cfg.watchlists.terms()

    # recency: sources already filter by window; enforce for safety
    items = [i for i in items if i.published_at >= ctx.since and not is_reader_prompt(i)]

    ctx.embed_items(items, item_text)
    if ctx.embedder is not None and not ctx.profile_vectors:
        vecs = ctx.embed([profile_text(p) for p in ctx.profiles.values()])
        ctx.profile_vectors = dict(zip(ctx.profiles, vecs, strict=True))

    kept: list[Item] = []
    for it in items:
        route = it.meta.get("route", "auto")
        spec = ctx.specs.get(it.source_id)
        cands = candidates(route, ctx.profiles, spec.region if spec else None)
        if not cands:
            continue
        text = f"{it.title}\n{it.lede}"
        it.watch_hits = find_tickers(text, tickers) + find_terms(text, watch_terms)
        it.must_keep = bool(it.watch_hits)
        fixed = isinstance(route, str) and route != "auto"
        vec = ctx.vectors.get(it.id)
        rel: dict[str, float] = {}
        for pid in cands:
            p = ctx.profiles[pid]
            if find_terms(text, p.exclude):
                continue
            if p.require_any and not find_terms(text, p.require_any):
                continue
            if vec is not None:
                cos = float(np.dot(vec, ctx.profile_vectors[pid]))
                sim = min(1.0, max(0.0, (cos - SIM_FLOOR) / (SIM_CEIL - SIM_FLOOR)))
            else:
                sim = 0.6 if fixed else (0.4 if route != "auto" else 0.2)
            kw = min(1.0, len(find_terms(text, p.keywords)) / 2)
            if ctx.embedder is not None and not p.speaks(it.lang):
                kw = max(kw, sim)
            rel[pid] = round(
                w.embedding * sim + w.keywords * kw + w.tier * TIER_SCORE.get(it.tier, 0), 4
            )
        if not rel:
            continue
        it.relevance = rel
        best_pid = max(rel, key=rel.get)
        best = rel[best_pid]
        floor = ctx.profiles[best_pid].min_relevance or cfg.prefilter.min_relevance
        if best < floor and not it.must_keep:
            continue
        margin = cfg.routing.ambiguity_margin
        it.profiles = sorted(
            (pid for pid, r in rel.items() if r >= best - margin), key=lambda p: -rel[p]
        )[:2]
        kept.append(it)

    kept = cap_per_source(ctx, kept)
    kept = cap_global(kept, cfg.prefilter.max_candidates)
    ctx.stats.funnel["prefiltered"] = len(kept)
    return kept


def cap_per_source(ctx: RunContext, items: list[Item]) -> list[Item]:
    by_source: dict[str, list[Item]] = defaultdict(list)
    for it in items:
        by_source[it.source_id].append(it)
    out: list[Item] = []
    for sid, group in by_source.items():
        spec = ctx.specs.get(sid)
        cap = spec.cap(ctx.cfg.sources.tier_caps) if spec else 10
        group.sort(key=lambda i: (-i.must_keep, -i.best_relevance))
        out += [i for n, i in enumerate(group) if n < cap or i.must_keep]
    return out


def cap_global(items: list[Item], limit: int) -> list[Item]:
    """Keep must_keep items, then round-robin across profiles by relevance."""
    keep = [i for i in items if i.must_keep]
    rest = [i for i in items if not i.must_keep]
    if len(keep) + len(rest) <= limit:
        return keep + rest
    queues: dict[str, list[Item]] = defaultdict(list)
    for it in sorted(rest, key=lambda i: -i.best_relevance):
        queues[it.profiles[0]].append(it)
    out = list(keep)
    while len(out) < limit and any(queues.values()):
        for q in queues.values():
            if q and len(out) < limit:
                out.append(q.pop(0))
    return out
