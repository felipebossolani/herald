"""Stage 1: fetch the selected sources with bounded concurrency; failures are isolated."""

from __future__ import annotations

import asyncio
import logging
import time
from collections import defaultdict

from ..catalog import SourceSpec
from ..http import redact
from ..models import Item, SourceOutcome
from ..progress import Progress
from ..sources import SOURCES
from .context import RunContext

log = logging.getLogger(__name__)


async def fetch_one(ctx: RunContext, spec: SourceSpec) -> tuple[list[Item], SourceOutcome]:
    cls = SOURCES.get(spec.type)
    if cls is None:
        return [], SourceOutcome(source_id=spec.id, status="skipped", error="unknown type")
    start = time.monotonic()
    try:
        items = await asyncio.wait_for(
            cls(spec, ctx.fetcher, ctx.cfg.watchlists).fetch(ctx.since), cls.fetch_timeout_s
        )
    except Exception as e:
        # credentials not set: logged once per type and reason by fetch_all
        if isinstance(e, ValueError) and "configur" in str(e):
            return [], SourceOutcome(
                source_id=spec.id, status="skipped", error=redact(str(e))[:300]
            )
        # first line only: httpx adds "For more information check: <mozilla docs>" on a second
        error = redact(f"{type(e).__name__}: {next(iter(str(e).splitlines()), '')}")
        log.warning("source %s failed: %s", spec.id, error)
        return [], SourceOutcome(
            source_id=spec.id,
            status="error",
            latency_ms=int((time.monotonic() - start) * 1000),
            error=error[:300],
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
    # bounded so ~1300 sources never queue in the connection pool; a source's timeout
    # starts only once it has a slot
    sem = asyncio.Semaphore(ctx.fetcher.limits.max_concurrency)
    progress = Progress("fetch", len(specs), "sources")
    got_items = 0

    async def one(spec: SourceSpec) -> tuple[list[Item], SourceOutcome]:
        nonlocal got_items
        async with sem:
            got, outcome = await fetch_one(ctx, spec)
        got_items += len(got)
        progress.detail = f"{got_items:,} items"
        progress.advance()
        return got, outcome

    async with progress.ticking():
        results = await asyncio.gather(*(one(s) for s in specs))
    items: list[Item] = []
    skipped: dict[tuple[str, str], int] = defaultdict(int)
    for spec, (got, outcome) in zip(specs, results, strict=True):
        items += got
        ctx.stats.sources.append(outcome)
        if outcome.status == "skipped":
            skipped[(spec.type, outcome.error or "")] += 1
    for (kind, why), n in skipped.items():
        log.info("%s: %d source%s skipped, %s", kind, n, "" if n == 1 else "s", why)
    attempted = [o for _, o in results if o.status != "skipped"]
    if attempted and all(o.status == "error" for o in attempted):
        raise RuntimeError("every enabled source failed; see fetch report")
    ctx.stats.funnel["fetched"] = len(items)
    return items
