"""End-to-end over recorded fixtures: fetch → prefilter → cluster → score → select →
enrich → render → history. No network, fake LLM."""

import httpx
import yaml

from herald.http import Fetcher
from herald.pipeline import run as pipeline
from herald.store import Store
from tests.conftest import FakeLLM, fixture_bytes, make_config

ROUTES = {
    "https://feed.test/infomoney": ("rss/infomoney.xml", "application/rss+xml"),
    "https://hn.algolia.com/": ("hackernews/search.json", "application/json"),
}


def handler(request: httpx.Request) -> httpx.Response:
    for prefix, (path, ctype) in ROUTES.items():
        if str(request.url).startswith(prefix):
            return httpx.Response(200, content=fixture_bytes(path), headers={"content-type": ctype})
    return httpx.Response(404)


def write_catalog(tmp_path):
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "test.yaml").write_text(
        yaml.safe_dump(
            [
                {
                    "id": "infomoney",
                    "name": "InfoMoney",
                    "type": "rss",
                    "status": "ok",
                    "tier": 1,
                    "lang": "pt-BR",
                    "route": "markets",
                    "full_text": False,
                    "feed_url": "https://feed.test/infomoney",
                },
                {
                    "id": "hn",
                    "name": "Hacker News",
                    "type": "hackernews",
                    "status": "ok",
                    "tier": 1,
                    "route": "tech",
                    "full_text": False,
                    "options": {"min_points": 100},
                },
                {
                    "id": "broken",
                    "name": "Broken",
                    "type": "rss",
                    "status": "ok",
                    "tier": 1,
                    "feed_url": "https://feed.test/missing",
                },
            ]
        )
    )


async def run_once(cfg, store):
    fetcher = Fetcher(
        "Herald-test",
        cfg.sources.rate_limit,
        respect_robots=False,
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    fetcher.limits.per_host_interval_s = 0
    async with pipeline.open_context(cfg, hours=24 * 365 * 30, store=store, fetcher=fetcher) as ctx:
        ctx.scorer, ctx.writer = FakeLLM(), FakeLLM()
        fetched = await pipeline.stage_fetch(ctx)
        cands = pipeline.stage_prefilter(ctx, fetched)
        stories = await pipeline.stage_score(ctx, pipeline.stage_cluster(ctx, cands))
        selected = await pipeline.stage_select(ctx, stories, cands)
        briefs = await pipeline.stage_enrich(ctx, selected)
        md, paths = pipeline.stage_render(ctx, briefs)
        pipeline.record_history(ctx, selected, briefs)
        return ctx, briefs, md, paths


async def test_Should_ProduceBilingualBriefingAndRecordHistory(tmp_path):
    write_catalog(tmp_path)
    cfg = make_config(tmp_path)
    store = Store(tmp_path / "herald.db")
    ctx, briefs, md, paths = await run_once(cfg, store)

    assert ctx.stats.funnel["fetched"] == 14
    errors = [s for s in ctx.stats.sources if s.status == "error"]
    assert [e.source_id for e in errors] == ["broken"]  # isolated failure
    assert 0 < len(briefs) <= 6  # max_items 3 per profile
    assert set(md) == {"pt-BR", "en"}
    assert "## Mercados" in md["pt-BR"] and "## Technology" in md["en"]
    assert paths["pt-BR"].exists()
    assert set(store.stages(ctx.stats.run_id)) == {
        "fetched",
        "candidates",
        "stories",
        "scored",
        "selected",
        "briefs",
    }

    # history: same URLs are not repeated on the next run
    headline = briefs[0].text["pt-BR"].headline
    word = max(headline.split(), key=len)
    assert store.search_history(word)
    ctx2, briefs2, _, _ = await run_once(cfg, store)
    assert not {b.story_id for b in briefs} & {b.story_id for b in briefs2}
    assert ctx2.stats.funnel["unseen"] < ctx2.stats.funnel["normalized"]


def test_Should_DefaultToRunCommand_When_OnlyFlagsGiven():
    from herald.cli import _insert_run, build_parser

    argv = _insert_run(["--config", "c.json", "--hours", "12", "--dry-run", "--profile", "x"])
    args = build_parser().parse_args(argv)
    assert (args.command, args.hours, args.dry_run, args.profiles) == ("run", 12, True, ["x"])


def test_Should_RegisterStageAndHistoryTools_When_McpServerLoads():
    import asyncio

    from herald.mcp_server import mcp

    names = {t.name for t in asyncio.run(mcp.list_tools())}
    assert {"herald_fetch", "herald_score", "herald_history_search", "herald_run"} <= names
