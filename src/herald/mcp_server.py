"""MCP server for agents and chat bots.

- Bot tools: the latest briefing (whole or one category), history search, the categories
  followed (list, follow, unfollow).
- Pipeline tools: each stage, resumable per run_id, for agents that drive a run.

`herald-mcp` serves stdio. `herald-mcp --http` serves streamable HTTP on 127.0.0.1:8765 (`/mcp`)
and requires `Authorization: Bearer $HERALD_MCP_TOKEN`. Config path from HERALD_CONFIG
(default ./config.json).
"""

from __future__ import annotations

import argparse
import hmac
import os
import re
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any

from mcp.server.fastmcp import FastMCP

from .config import load_config
from .models import Brief, Item, RunStats, Story
from .pipeline import run as pipeline
from .pipeline.render import day_editions
from .pipeline.report import format_report

mcp = FastMCP("herald")


def _cfg():
    return load_config(os.environ.get("HERALD_CONFIG", "config.json"))


@asynccontextmanager
async def _ctx(
    run_id: str | None = None, hours: int | None = None, profiles: list[str] | None = None
):
    cfg = _cfg()
    if run_id:  # resume: same profile subset, clock and window as the original fetch
        store = pipeline.open_store(cfg)
        saved = store.get_run(run_id)
        store.close()
        if saved is None:
            raise ValueError(f"unknown run_id {run_id}")
        profiles = saved.get("profiles") or None
    async with pipeline.open_context(
        cfg, hours=hours, only_profiles=profiles, run_id=run_id
    ) as ctx:
        if run_id:
            ctx.stats = RunStats.model_validate(saved)
            ctx.meter.stages = ctx.stats.ai
            ctx.now = ctx.stats.started_at
            ctx.since = ctx.now - timedelta(hours=ctx.stats.window_hours)
        yield ctx


def _load(ctx, stage: str, model):
    data = ctx.store.load_stage(ctx.stats.run_id, stage)
    if data is None:
        raise ValueError(f"run {ctx.stats.run_id} has no '{stage}' stage yet")
    return [model.model_validate(d) for d in data]


def _summary(ctx, **extra: Any) -> dict[str, Any]:
    return {"run_id": ctx.stats.run_id, "funnel": ctx.stats.funnel, **extra}


@mcp.tool()
async def herald_fetch(
    hours: int = 24, sources: list[str] | None = None, profiles: list[str] | None = None
) -> dict:
    """Start a new run: fetch all enabled sources (or the given source ids)."""
    async with _ctx(hours=hours, profiles=profiles) as ctx:
        items = await pipeline.stage_fetch(ctx, sources)
        errors = [s.model_dump() for s in ctx.stats.sources if s.status == "error"]
        return _summary(ctx, fetched=len(items), source_errors=errors[:50])


@mcp.tool()
async def herald_prefilter(run_id: str, max_candidates: int | None = None) -> dict:
    """Normalize, drop already-published, and pre-filter (no LLM)."""
    async with _ctx(run_id) as ctx:
        if max_candidates:
            ctx.cfg.prefilter.max_candidates = max_candidates
        items = pipeline.stage_prefilter(ctx, _load(ctx, "fetched", Item))
        sample = [
            {
                "title": i.title,
                "source": i.source_id,
                "profiles": i.profiles,
                "relevance": i.relevance,
            }
            for i in items[:20]
        ]
        return _summary(ctx, candidates=len(items), sample=sample)


@mcp.tool()
async def herald_cluster(run_id: str) -> dict:
    """Group candidates into stories (same event across outlets)."""
    async with _ctx(run_id) as ctx:
        stories = pipeline.stage_cluster(ctx, _load(ctx, "candidates", Item))
        multi = [
            {"title": s.primary.title, "outlets": s.outlets} for s in stories if len(s.members) > 1
        ]
        return _summary(ctx, stories=len(stories), multi_outlet=multi[:30])


@mcp.tool()
async def herald_score(run_id: str) -> dict:
    """Batched LLM scoring per profile (cheap model)."""
    async with _ctx(run_id) as ctx:
        stories = await pipeline.stage_score(ctx, _load(ctx, "stories", Story))
        dist: dict[str, int] = {}
        for s in stories:
            key = "unscored" if s.score is None else str(int(s.score))
            dist[key] = dist.get(key, 0) + 1
        return _summary(ctx, distribution=dist, usage=ctx.stats.model_dump(mode="json")["ai"])


@mcp.tool()
async def herald_select(
    run_id: str, max_items: int | None = None, thresholds: dict[str, float] | None = None
) -> dict:
    """Apply thresholds and caps. Optional overrides for this call."""
    async with _ctx(run_id) as ctx:
        if max_items:
            ctx.cfg.digest.max_items = max_items
        for pid, t in (thresholds or {}).items():
            if pid in ctx.profiles:
                ctx.profiles[pid].threshold = t
        selected = await pipeline.stage_select(ctx, _load(ctx, "scored", Story))
        return _summary(
            ctx,
            selected=[
                {
                    "profile": s.profile,
                    "score": s.score,
                    "title": s.primary.title,
                    "outlets": s.outlets,
                }
                for s in selected
            ],
        )


@mcp.tool()
async def herald_enrich(run_id: str) -> dict:
    """Write headline/summary/why-it-matters for selected stories (strong model)."""
    async with _ctx(run_id) as ctx:
        briefs = await pipeline.stage_enrich(ctx, _load(ctx, "selected", Story))
        return _summary(ctx, briefs=len(briefs), failures=ctx.stats.failures)


@mcp.tool()
async def herald_render(run_id: str, language: str = "pt-BR") -> str:
    """Render the Markdown briefing for a run (no delivery)."""
    async with _ctx(run_id) as ctx:
        briefs = _load(ctx, "briefs", Brief)
        from .calendar import upcoming_events

        upcoming = await upcoming_events(ctx, pipeline.local_day(ctx))
        md, _ = pipeline.stage_render(ctx, briefs, upcoming)
        return md.get(language) or next(iter(md.values()))


@mcp.tool()
async def herald_run(
    hours: int = 24, dry_run: bool = True, profiles: list[str] | None = None
) -> dict:
    """Run the full pipeline. dry_run=True (default) skips delivery and history."""
    result = await pipeline.run(_cfg(), hours=hours, only_profiles=profiles, dry_run=dry_run)
    return {
        "run_id": result.stats.run_id,
        "report": result.report,
        "paths": {k: str(v) for k, v in result.paths.items()},
    }


@mcp.tool()
def herald_get_run(run_id: str, stage: str | None = None, max_items: int = 50) -> dict:
    """Run stats and report, or the stored output of one stage."""
    store = pipeline.open_store(_cfg())
    try:
        stats = store.get_run(run_id)
        if stats is None:
            raise ValueError(f"unknown run_id {run_id}")
        if stage:
            data = store.load_stage(run_id, stage) or []
            return {"stage": stage, "total": len(data), "items": data[:max_items]}
        return {
            "stats": stats,
            "report": format_report(RunStats.model_validate(stats)),
            "stages": store.stages(run_id),
        }
    finally:
        store.close()


@mcp.tool()
def herald_list_runs(limit: int = 20) -> list[dict]:
    """Most recent runs."""
    store = pipeline.open_store(_cfg())
    try:
        return store.list_runs(limit)
    finally:
        store.close()


@mcp.tool()
def herald_history_search(
    query: str, days: int = 30, profile: str | None = None, limit: int = 10
) -> list[dict]:
    """Full-text search over stories published in past briefings."""
    store = pipeline.open_store(_cfg())
    try:
        return store.search_history(query, days, profile, limit)
    finally:
        store.close()


# ---- bot tools -------------------------------------------------------------------------


def split_sections(md: str) -> tuple[str, dict[str, str]]:
    """Header text and the `## Section` blocks of a rendered briefing, keyed by title."""
    body = re.sub(r"\A---\n.*?\n---\n", "", md, flags=re.S)
    parts = re.split(r"(?m)^## ", body)
    sections = {}
    for part in parts[1:]:
        title, _, rest = part.partition("\n")
        sections[title.strip()] = rest.strip()
    return parts[0].strip(), sections


@mcp.tool()
def herald_briefing(
    date: str | None = None, language: str = "pt-BR", category: str | None = None
) -> dict:
    """The latest briefing (or the one for `date`, YYYY-MM-DD) as Markdown.

    With per-category times (`run --scheduled`) a day has several editions: they come in time
    order, joined, and `editions` lists their times (null for the default one).
    `category` limits it to one section: a category id such as `br-markets` or its name.
    """
    cfg = _cfg()
    editions = day_editions(cfg, language, date)
    if not editions:
        raise ValueError(f"no {language} briefing found" + (f" for {date}" if date else ""))
    texts = [path.read_text(encoding="utf-8") for _, path in editions]
    md = "\n\n".join(texts)
    day = editions[0][1].name.split(".")[0]
    sections: dict[str, str] = {}
    for text in texts:
        for title, body in split_sections(text)[1].items():
            sections[title] = f"{sections[title]}\n\n{body}" if title in sections else body
    if category:
        from .onboarding import all_categories

        prof = all_categories(cfg).get(category)
        title = prof.name(language) if prof else category
        match = next((k for k in sections if k.lower() == title.lower()), None)
        if match is None:
            return {"date": day, "category": category, "markdown": "", "sections": list(sections)}
        return {"date": day, "category": match, "markdown": f"## {match}\n\n{sections[match]}"}
    return {
        "date": day,
        "editions": [edition for edition, _ in editions],
        "sections": list(sections),
        "markdown": md,
    }


def _config_path() -> Path:
    return Path(os.environ.get("HERALD_CONFIG", "config.json"))


@mcp.tool()
def herald_categories(language: str = "pt-BR") -> list[dict]:
    """Every category with its region and whether this deployment follows it."""
    from .onboarding import all_categories, enabled_ids

    cfg = _cfg()
    cats = all_categories(cfg)
    on = set(enabled_ids(cfg, cats))
    return [
        {"id": c, "name": p.name(language), "region": p.category or "global", "followed": c in on}
        for c, p in cats.items()
    ]


def _change_categories(action: str, categories: list[str]) -> dict:
    import contextlib
    import io

    from .onboarding import categories_command

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        categories_command(_config_path(), action, categories, "en")
    return {"result": out.getvalue().strip()}


@mcp.tool()
def herald_follow(categories: list[str]) -> dict:
    """Follow more categories: ids, or groups such as `br`, `eu`, `sports`. Next run onward."""
    return _change_categories("add", categories)


@mcp.tool()
def herald_unfollow(categories: list[str]) -> dict:
    """Stop following categories (at least one must stay). Takes effect on the next run."""
    return _change_categories("remove", categories)


# ---- transports ------------------------------------------------------------------------


def bearer_guard(app, token: str):
    """ASGI middleware: reject HTTP requests without `Authorization: Bearer <token>`."""
    expected = f"Bearer {token}".encode()

    async def guarded(scope, receive, send):
        if scope["type"] == "http":
            got = dict(scope.get("headers") or []).get(b"authorization", b"")
            if not hmac.compare_digest(got, expected):
                await send(
                    {
                        "type": "http.response.start",
                        "status": 401,
                        "headers": [(b"content-type", b"text/plain")],
                    }
                )
                await send({"type": "http.response.body", "body": b"unauthorized"})
                return
        await app(scope, receive, send)

    return guarded


def main(argv: list[str] | None = None) -> None:
    import logging

    p = argparse.ArgumentParser(prog="herald-mcp", description="Herald MCP server")
    p.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    args = p.parse_args(argv)
    # request URLs can carry API keys (FRED, Congress) or bot tokens: keep httpx quiet
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if not args.http:
        mcp.run()
        return
    _cfg()  # loads .env next to the config
    token = os.environ.get("HERALD_MCP_TOKEN", "")
    if len(token) < 16:
        raise SystemExit("set HERALD_MCP_TOKEN (16+ characters) to serve MCP over HTTP")
    import uvicorn

    uvicorn.run(bearer_guard(mcp.streamable_http_app(), token), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
