"""A run is never silent (#170): every stage logs its start and end with counts and duration,
and a long stage logs progress at least every EVERY_S seconds. No network."""

from __future__ import annotations

import asyncio
import logging
import re
from datetime import UTC, datetime
from email.utils import format_datetime

import httpx

from herald import progress
from herald.pipeline.fetch import fetch_all
from herald.store import Store
from herald.text import embed
from tests.conftest import make_config, make_ctx, spec
from tests.test_embed import fake_model  # noqa: F401  (fixture)
from tests.test_integration import run_once, write_catalog


def messages(caplog, logger: str) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == logger]


async def test_Should_LogEveryStageWithCountsAndDuration_When_PipelineRuns(tmp_path, caplog):
    caplog.set_level(logging.INFO, logger="herald")
    write_catalog(tmp_path)
    await run_once(make_config(tmp_path), Store(tmp_path / "herald.db"))

    lines = messages(caplog, "herald.pipeline.run")
    assert "fetch: 3 sources" in lines and "prefilter: 14 items" in lines
    for stage, outcome in [
        ("fetch", "items"),
        ("prefilter", "candidates"),
        ("cluster", "stories"),
        ("score", "scored"),
        ("select", "selected"),
        ("enrich", "briefs"),
    ]:
        done = rf"{stage}: [\d,]+ {outcome} in \d+\.\ds"
        assert any(re.fullmatch(done, line) for line in lines), (stage, lines)


def rss(host: str) -> bytes:
    return (
        '<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>'
        f"<item><title>Story from {host}</title><link>https://{host}/a</link>"
        f"<pubDate>{format_datetime(datetime.now(UTC))}</pubDate></item></channel></rss>"
    ).encode()


async def test_Should_LogFetchProgress_When_ASourceIsStillRunning(tmp_path, caplog, monkeypatch):
    monkeypatch.setattr(progress, "EVERY_S", 0.05)
    caplog.set_level(logging.INFO, logger="herald")

    async def service(request: httpx.Request) -> httpx.Response:
        if request.url.host.startswith("slow"):
            await asyncio.sleep(0.6)
        return httpx.Response(200, content=rss(request.url.host))

    ctx = make_ctx(tmp_path, transport=httpx.MockTransport(service))
    specs = [spec(f"fast-{n}", feed_url=f"https://fast-{n}.example/feed") for n in range(3)]
    specs.append(spec("slow", feed_url="https://slow.example/feed"))

    await fetch_all(ctx, specs)

    lines = messages(caplog, "herald.progress")
    assert any(line.startswith("fetch: 3/4 sources, 3 items") for line in lines), lines


def test_Should_LogEmbeddingProgress_When_EmbeddingManyTexts(fake_model, monkeypatch, caplog):  # noqa: F811
    monkeypatch.setattr(progress, "EVERY_S", 0.0)
    caplog.set_level(logging.INFO, logger="herald")

    embed.FastEmbedder("model").embed([f"text {n}" for n in range(20)])

    lines = messages(caplog, "herald.progress")
    assert lines[-1].startswith("embed: 20/20 texts"), lines
