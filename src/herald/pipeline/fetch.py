"""Stage 1: fetch every selected source concurrently; failures are isolated."""

from __future__ import annotations

import asyncio
import logging
import time

from ..catalog import SourceSpec
from ..http import redact
from ..models import Item, SourceOutcome
from ..sources import SOURCES
from .context import RunContext

log = logging.getLogger(__name__)

SOURCE_TIMEOUT_S = 120


async def fetch_one(ctx: RunContext, spec: SourceSpec) -> tuple[list[Item], SourceOutcome]:
    cls = SOURCES.get(spec.type)
    if cls is None:
        return [], SourceOutcome(source_id=spec.id, status="skipped", error="unknown type")
    start = time.monotonic()
    try:
        items = await asyncio.wait_for(
            cls(spec, ctx.fetcher, ctx.cfg.watchlists).fetch(ctx.since), SOURCE_TIMEOUT_S
        )
    except Exception as e:
        if isinstance(e, ValueError) and "configur" in str(e):  # credentials not set
            log.info("source %s skipped: %s", spec.id, e)
            return [], SourceOutcome(
                source_id=spec.id, status="skipped", error=redact(str(e))[:300]
            )
        log.warning("source %s failed: %s", spec.id, redact(str(e)))
        return [], SourceOutcome(
            source_id=spec.id,
            status="error",
            latency_ms=int((time.monotonic() - start) * 1000),
            error=redact(f"{type(e).__name__}: {e}")[:300],
        )
    for it in items:
        it.meta.setdefault("route", spec.route)
    return items, SourceOutcome(
        source_id=spec.id,
        status="ok" if items else "empty",
        items=len(items),
        latency_ms=int((time.monotonic() - start) * 1000),
    )


async def fetch_all(ctx: RunContext, specs: list[SourceSpec]) -> list[Item]:
    results = await asyncio.gather(*(fetch_one(ctx, s) for s in specs))
    items: list[Item] = []
    for got, outcome in results:
        items += got
        ctx.stats.sources.append(outcome)
    attempted = [o for _, o in results if o.status != "skipped"]
    if attempted and all(o.status == "error" for o in attempted):
        raise RuntimeError("every enabled source failed; see fetch report")
    ctx.stats.funnel["fetched"] = len(items)
    return items
