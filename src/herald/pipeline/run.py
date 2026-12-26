"""The pipeline as a straight sequence of stages. Each stage persists its output
so a run can be inspected or resumed stage by stage (CLI and MCP)."""

from __future__ import annotations

import logging
import time
import uuid
from collections import Counter
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ..ai.base import Meter, make_llm
from ..catalog import load_catalog, select_sources
from ..config import Config, herald_command
from ..http import Fetcher
from ..models import Brief, CalendarEvent, Item, RunStats, Story
from ..profiles import load_profiles
from ..store import Store
from ..text.embed import make_embedder
from .cluster import centroid, cluster
from .context import RunContext
from .dedupe import dedupe, recheck
from .enrich import enrich
from .fetch import fetch_all
from .normalize import drop_seen, normalize
from .prefilter import candidates, prefilter
from .render import briefing_name, render
from .report import format_report
from .score import score
from .select import select

log = logging.getLogger(__name__)


@dataclass
class RunResult:
    stats: RunStats
    briefs: list[Brief] = field(default_factory=list)
    markdown: dict[str, str] = field(default_factory=dict)
    paths: dict[str, Path] = field(default_factory=dict)
    upcoming: list[CalendarEvent] = field(default_factory=list)
    report: str = ""


def open_store(cfg: Config) -> Store:
    return Store(cfg.path(cfg.data_dir) / "herald.db")


@asynccontextmanager
async def open_context(
    cfg: Config,
    *,
    hours: int | None = None,
    only_profiles: list[str] | None = None,
    dry_run: bool = False,
    run_id: str | None = None,
    store: Store | None = None,
    fetcher: Fetcher | None = None,
    http: Fetcher | None = None,
    edition: str | None = None,
    day: date | None = None,
):
    """Build a RunContext (loads profiles, catalog, models) and clean up after.

    Sources use `fetcher`; calendars and notifiers use `http`, a separate client and
    connection pool. An injected `fetcher` without `http` serves both. `edition` and `day`
    come from `run --scheduled`: an edition's start time (HH:MM, None for the default one)
    and the day its slot belongs to."""
    hours = hours or cfg.window_hours
    now = datetime.now(UTC)
    own_store = store is None
    store = store or open_store(cfg)
    own_fetcher = fetcher is None
    own_http = own_fetcher and http is None
    fetcher = fetcher or Fetcher(cfg.sources.user_agent, cfg.sources.rate_limit)
    if own_http:
        http = Fetcher(cfg.sources.user_agent, cfg.sources.rate_limit)
    stats = RunStats(
        run_id=run_id or now.strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6],
        started_at=now,
        window_hours=hours,
        profiles=only_profiles or [],
        edition=edition,
        day=day or now.astimezone(ZoneInfo(cfg.timezone)).date(),
        dry_run=dry_run,
    )
    meter = Meter(cfg.ai.pricing)
    stats.ai = meter.stages  # same dict: report reads live usage
    specs = load_catalog(cfg)
    ctx = RunContext(
        cfg=cfg,
        profiles=load_profiles(cfg, only_profiles),
        store=store,
        fetcher=fetcher,
        http=http,
        embedder=make_embedder(
            cfg.embeddings.model_copy(
                update={"cache_dir": str(cfg.path(cfg.embeddings.cache_dir))}
                if cfg.embeddings.cache_dir
                else {}
            )
        ),
        scorer=make_llm(cfg.ai.scoring),
        writer=make_llm(cfg.ai.enrichment),
        meter=meter,
        stats=stats,
        since=now - timedelta(hours=hours),
        now=now,
        specs={s.id: s for s in specs},
        dry_run=dry_run,
    )
    try:
        yield ctx
    finally:
        if own_fetcher:
            await fetcher.client.aclose()
        if own_http:
            await http.client.aclose()
        if own_store:
            store.close()


def local_day(ctx: RunContext) -> date:
    """The briefing's day: the one stored in the run's stats, else `now` in the config's zone."""
    return ctx.stats.day or ctx.now.astimezone(ZoneInfo(ctx.cfg.timezone)).date()


def _save(ctx: RunContext, stage: str, objs: list[Any]) -> None:
    ctx.store.save_stage(ctx.stats.run_id, stage, [o.model_dump(mode="json") for o in objs])
    ctx.store.save_run(ctx.stats.run_id, ctx.stats.model_dump(mode="json"))


def _start(stage: str, what: str) -> float:
    log.info("%s: %s", stage, what)
    return time.monotonic()


def _end(stage: str, started: float, what: str) -> None:
    log.info("%s: %s in %.1fs", stage, what, time.monotonic() - started)


# stages ------------------------------------------------------------------------------


async def stage_fetch(ctx: RunContext, source_ids: list[str] | None = None) -> list[Item]:
    specs = select_sources(ctx.cfg, list(ctx.specs.values()))
    if source_ids:
        specs = [ctx.specs[s] for s in source_ids if s in ctx.specs]
    # skip sources that cannot feed any enabled profile
    specs = [s for s in specs if candidates(s.route, ctx.profiles, s.region)]
    started = _start("fetch", f"{len(specs):,} sources")
    items = await fetch_all(ctx, specs)
    _end("fetch", started, f"{len(items):,} items")
    _save(ctx, "fetched", items)
    return items


def stage_prefilter(ctx: RunContext, items: list[Item]) -> list[Item]:
    started = _start("prefilter", f"{len(items):,} items")
    out = prefilter(ctx, drop_seen(ctx, normalize(ctx, items)))
    _end("prefilter", started, f"{len(out):,} candidates")
    _save(ctx, "candidates", out)
    return out


def stage_cluster(ctx: RunContext, items: list[Item]) -> list[Story]:
    started = _start("cluster", f"{len(items):,} candidates")
    ctx.embed_items(items, lambda i: f"{i.title}. {i.lede[:300]}")
    stories = cluster(ctx, items)
    _end("cluster", started, f"{len(stories):,} stories")
    _save(ctx, "stories", stories)
    return stories


async def stage_score(ctx: RunContext, stories: list[Story]) -> list[Story]:
    started = _start("score", f"{len(stories):,} stories")
    stories = await score(ctx, stories)
    _end("score", started, f"{ctx.stats.funnel.get('scored', 0):,} scored")
    _save(ctx, "scored", stories)
    return stories


async def stage_select(
    ctx: RunContext, stories: list[Story], candidates: list[Item] | None = None
) -> list[Story]:
    started = _start("select", f"{len(stories):,} stories")
    stories = await dedupe(ctx, stories)
    # an MCP call starts without the vectors of the previous stage; diversity needs them
    ctx.embed_items([m for s in stories for m in s.members], lambda i: f"{i.title}. {i.lede[:300]}")
    selected = select(ctx, stories)
    spectrum_stats(ctx, candidates or [m for s in stories for m in s.members], selected)
    _end("select", started, f"{len(selected):,} selected")
    _save(ctx, "selected", selected)
    return selected


async def stage_enrich(ctx: RunContext, stories: list[Story]) -> list[Brief]:
    started = _start("enrich", f"{len(stories):,} stories")
    briefs = await enrich(ctx, stories)
    _end("enrich", started, f"{len(briefs):,} briefs")
    order = {s.id: n for n, s in enumerate(stories)}
    briefs.sort(key=lambda b: order.get(b.story_id, 0))
    briefs = await recheck(ctx, stories, briefs)
    _save(ctx, "briefs", briefs)
    return briefs


def stage_render(
    ctx: RunContext, briefs: list[Brief], upcoming: list[CalendarEvent] | None = None
) -> tuple[dict[str, str], dict[str, Path]]:
    day = local_day(ctx)
    out_dir = ctx.cfg.path(ctx.cfg.data_dir) / "briefings"
    out_dir.mkdir(parents=True, exist_ok=True)
    md, paths = {}, {}
    for lang in ctx.cfg.output.languages:
        md[lang] = render(
            day,
            lang,
            briefs,
            ctx.profiles,
            ctx.cfg.digest.section_order,
            ctx.stats,
            upcoming,
            ctx.cfg.timezone,
            ctx.stats.edition,
        )
        # a dry run must not overwrite the briefing a real run delivered the same day, nor a
        # later edition an earlier one
        path = out_dir / briefing_name(day, lang, ctx.stats.edition, ctx.dry_run)
        path.write_text(md[lang], encoding="utf-8")
        paths[lang] = path
    return md, paths


def record_history(ctx: RunContext, stories: list[Story], briefs: list[Brief]) -> None:
    by_id = {s.id: s for s in stories}
    rows = []
    for b in briefs:
        s = by_id.get(b.story_id)
        if s is None:
            continue
        c = centroid(ctx, s)
        rows.append(
            {
                "story_id": s.id,
                "profile": b.profile,
                "url": s.primary.url,
                "canonical_url": s.primary.canonical_url,
                "texts": {
                    lang: {"headline": t.headline, "summary": t.summary}
                    for lang, t in b.text.items()
                },
                "sources": [r.model_dump() for r in b.sources],
                "score": b.score,
                "embedding": c.tolist() if c is not None else None,
            }
        )
        # every member URL counts as seen
        for m in s.members[1:]:
            rows.append(
                {
                    "story_id": m.id,
                    "profile": b.profile,
                    "url": m.url,
                    "canonical_url": m.canonical_url,
                    "score": None,
                    "sources": [],
                }
            )
    ctx.store.record_published(ctx.stats.run_id, local_day(ctx).isoformat(), rows)


def spectrum_stats(ctx: RunContext, candidates: list[Item], selected: list[Story]) -> None:
    for pid in ctx.profiles:
        if "politics" not in pid:
            continue
        fetched = Counter(i.spectrum or "unlabeled" for i in candidates if pid in i.profiles)
        chosen = Counter(
            m.spectrum or "unlabeled" for s in selected if s.profile == pid for m in s.members
        )
        if fetched:
            ctx.stats.spectrum[pid] = {
                **{f"candidates.{k}": v for k, v in fetched.items()},
                **{f"selected.{k}": v for k, v in chosen.items()},
            }


async def send_failure_alert(ctx: RunContext, day, error: Exception) -> None:
    """Tell the operator the briefing did not go out, instead of failing silently."""
    from ..http import redact
    from ..i18n import LANGUAGES, alert_text
    from ..notify import alert_all

    # "***" from redact() would turn into emphasis in chat markup
    detail = redact(f"{type(error).__name__}: {error}")[:500].replace("***", "[redacted]")
    run_id = ctx.stats.run_id
    report = f"{ctx.cfg.data_dir}/reports/{run_id}.txt"
    text = {lang: alert_text(lang, day, run_id, detail, report) for lang in LANGUAGES}
    try:
        await alert_all(ctx, day, text, detail)
    except Exception as e:  # never mask the original failure
        log.warning("failure alert not sent: %s", e)


def health_warning(ctx: RunContext) -> str:
    """One report line naming sources that failed every one of the last runs."""
    from ..health import DEAD_STREAK, dead_sources, source_health

    dead = dead_sources(source_health(ctx.store.recent_run_stats(DEAD_STREAK)))
    if not dead:
        return ""
    ids = ", ".join(h.source_id for h in dead[:10]) + (" ..." if len(dead) > 10 else "")
    return (
        f"\nhealth  {len(dead)} sources failed the last {DEAD_STREAK} runs: {ids} "
        f"(see `{herald_command()} sources health`)"
    )


async def run(
    cfg: Config,
    *,
    hours: int | None = None,
    only_profiles: list[str] | None = None,
    dry_run: bool = False,
    deliver: bool = True,
    edition: str | None = None,
    calendars: bool = True,
    day: date | None = None,
) -> RunResult:
    """One briefing. `run --scheduled` runs one per edition: `edition` (see open_context),
    `calendars` False for every edition but the one that carries the Upcoming section."""
    from ..calendar import is_business_day, upcoming_events
    from ..notify import deliver_all
    from ..site import publish_site

    async with open_context(
        cfg, hours=hours, only_profiles=only_profiles, dry_run=dry_run, edition=edition, day=day
    ) as ctx:
        result = RunResult(stats=ctx.stats)
        day = local_day(ctx)
        if cfg.schedule.skip_non_business_days and not is_business_day(
            day, cfg.schedule.market_calendar
        ):
            ctx.stats.status = "skipped"
            result.report = (
                f"{day} is not a business day ({cfg.schedule.market_calendar}); skipped."
            )
            ctx.store.save_run(ctx.stats.run_id, ctx.stats.model_dump(mode="json"))
            return result
        try:
            fetched = await stage_fetch(ctx)
            candidates = stage_prefilter(ctx, fetched)
            stories = stage_cluster(ctx, candidates)
            stories = await stage_score(ctx, stories)
            if stories and ctx.scoring_enabled and not ctx.stats.funnel.get("scored"):
                raise RuntimeError(
                    "scoring failed for every story: check the AI provider (key, sign-in, limits)"
                )
            selected = await stage_select(ctx, stories, candidates)
            briefs = await stage_enrich(ctx, selected)
            if selected and not briefs:
                raise RuntimeError(
                    "enrichment failed for every selected story: check the AI provider"
                )
            if calendars:
                started = _start("calendars", f"{len(cfg.calendars.enabled)} enabled")
                result.upcoming = await upcoming_events(ctx, day)
                _end("calendars", started, f"{len(result.upcoming)} events")
            result.briefs = briefs
            result.markdown, result.paths = stage_render(ctx, briefs, result.upcoming)
            if cfg.site.enabled and not dry_run:
                publish_site(cfg, day, result.markdown, edition)
            if not dry_run:  # before delivery: a later failure must not re-send these stories
                record_history(ctx, selected, briefs)
            if deliver and not dry_run:
                started = _start("deliver", "sending")
                await deliver_all(ctx, day, result)
                _end("deliver", started, "done")
            if not dry_run:
                ctx.store.prune(cfg.history.retention_days)
                ctx.store.prune_subscribers()
            ctx.stats.status = "ok" if not ctx.stats.failures else "partial"
        except Exception as e:
            ctx.stats.status = "error"
            ctx.stats.failures.append(f"{type(e).__name__}: {e}")
            if deliver and not dry_run:
                await send_failure_alert(ctx, day, e)
            raise
        finally:
            ctx.stats.finished_at = datetime.now(UTC)
            result.report = format_report(ctx.stats, cfg.timezone)
            ctx.store.save_run(ctx.stats.run_id, ctx.stats.model_dump(mode="json"))
            result.report += health_warning(ctx)
            report_path = cfg.path(cfg.data_dir) / "reports" / f"{ctx.stats.run_id}.txt"
            report_path.parent.mkdir(parents=True, exist_ok=True)
            report_path.write_text(result.report + "\n", encoding="utf-8")
        return result
