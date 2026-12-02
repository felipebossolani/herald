"""Stages 2-3: canonical URLs, ids, wire tags, exact dedup, already-published filter."""

from __future__ import annotations

from datetime import timedelta

from ..models import Item
from ..text.urls import canonical_url, url_date, url_id
from ..text.wire import detect_wire
from .context import RunContext

URL_DATE_SLACK = timedelta(days=2)  # time zones, late edits, a story posted near midnight


def _richness(it: Item) -> tuple:
    return (-it.tier, bool(it.text), len(it.lede))


def normalize(ctx: RunContext, items: list[Item]) -> list[Item]:
    by_id: dict[str, Item] = {}
    for it in items:
        it.canonical_url = canonical_url(it.url)
        it.id = url_id(it.url)
        it.wire = detect_wire(it.url, it.author, f"{it.lede}\n{it.text or ''}")
        if it.published_at > ctx.now:  # future-dated feeds
            it.published_at = ctx.now
        # a feed date days after the URL's date is an update or a recycled permalink (Valor
        # re-dates a 2023 live blog every day), not new: prefilter's window then drops it
        day = url_date(it.url)
        if day and it.published_at - day > URL_DATE_SLACK:
            it.published_at = day
        prev = by_id.get(it.id)
        if prev is None:
            by_id[it.id] = it
            continue
        keep, other = (it, prev) if _richness(it) > _richness(prev) else (prev, it)
        for k, v in other.meta.items():
            keep.meta.setdefault(k, v)
        keep.meta.setdefault("also_from", []).append(other.source_name or other.source_id)
        by_id[it.id] = keep
    out = list(by_id.values())
    ctx.stats.funnel["normalized"] = len(out)
    return out


def drop_seen(ctx: RunContext, items: list[Item]) -> list[Item]:
    """Drop URLs published recently. Items whose date is synthetic (no publication time
    at the source: data series, trending lists, undated pages) are checked against the
    whole history, otherwise they would come back every few days."""
    seen = ctx.store.recent_urls(ctx.cfg.history.repeat_window_days)
    if any(i.meta.get("synthetic_date") for i in items):
        seen_ever = ctx.store.recent_urls(ctx.cfg.history.retention_days)
    else:
        seen_ever = seen
    out = [
        i
        for i in items
        if i.canonical_url not in (seen_ever if i.meta.get("synthetic_date") else seen)
    ]
    ctx.stats.funnel["unseen"] = len(out)
    return out
