"""Fetch load must not starve the connection pool, calendars or delivery (#123).

A fake transport stands in for httpx's connection pool: it has a fixed number of slots, raises
`PoolTimeout` (with an empty message, like the real one) when a request waits too long for one,
and can leak the slot of a cancelled request, the way a connection cancelled mid-connect stays
stuck in the real pool.
"""

from __future__ import annotations

import asyncio
import json
from datetime import UTC, date, datetime
from email.utils import format_datetime

import httpx
import pytest

from herald.calendar import upcoming_events
from herald.config import RateLimit
from herald.http import Fetcher
from herald.pipeline import run as pipeline
from herald.pipeline.fetch import fetch_all
from herald.sources.community import RedditSource
from herald.sources.rss import RSSSource
from tests.conftest import FIXTURES, make_config, make_ctx, spec
from tests.test_notify import briefing

TELEGRAM_TOKEN = "fake-telegram-token-for-tests"


def rss(host: str) -> bytes:
    now = format_datetime(datetime.now(UTC))
    return (
        '<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>'
        f"<item><title>Story from {host}</title><link>https://{host}/a</link>"
        f"<pubDate>{now}</pubDate></item></channel></rss>"
    ).encode()


class FakePool(httpx.AsyncBaseTransport):
    def __init__(self, slots: int, pool_timeout: float, delay, leak_on_cancel: bool = False):
        self._sem = asyncio.Semaphore(slots)
        self.pool_timeout = pool_timeout
        self.delay = delay
        self.leak_on_cancel = leak_on_cancel
        self.in_flight = self.peak = self.pool_timeouts = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        try:
            await asyncio.wait_for(self._sem.acquire(), self.pool_timeout)
        except TimeoutError:
            self.pool_timeouts += 1
            raise httpx.PoolTimeout("", request=request) from None
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        try:
            await asyncio.sleep(self.delay(request))
        except asyncio.CancelledError:
            self.in_flight -= 1
            if not self.leak_on_cancel:
                self._sem.release()
            raise
        self.in_flight -= 1
        self._sem.release()
        return httpx.Response(200, content=rss(request.url.host), request=request)


def pooled_fetcher(pool: FakePool, max_concurrency: int) -> Fetcher:
    limits = RateLimit(per_host_interval_s=0, max_concurrency=max_concurrency)
    client = httpx.AsyncClient(transport=pool)
    return Fetcher("Herald-test", limits, client=client, respect_robots=False)


def sources(n: int, prefix: str = "src") -> list:
    return [spec(f"{prefix}-{i}", feed_url=f"https://{prefix}-{i}.example/feed") for i in range(n)]


async def test_Should_FetchEverySource_When_SourcesFarExceedPoolSize(tmp_path):
    pool = FakePool(slots=16, pool_timeout=0.2, delay=lambda r: 0.02)
    ctx = make_ctx(tmp_path)
    ctx.fetcher = pooled_fetcher(pool, max_concurrency=16)
    specs = sources(400)

    items = await fetch_all(ctx, specs)

    statuses = [o.status for o in ctx.stats.sources]
    assert statuses.count("ok") == 400, {o.error for o in ctx.stats.sources if o.error}
    assert len(items) == ctx.stats.funnel["fetched"] == 400
    assert pool.peak <= 16 and pool.pool_timeouts == 0


async def test_Should_DeliverAndLoadCalendars_When_FetchLeavesSourcePoolStarved(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(RSSSource, "fetch_timeout_s", 0.2)
    from herald.notify import telegram as tg

    async def instant(seconds):
        return None

    monkeypatch.setattr(tg, "_sleep", instant)
    # 40 fast sources, then 8 hung ones whose cancelled requests leak every pool slot
    pool = FakePool(
        slots=8,
        pool_timeout=0.2,
        delay=lambda r: 30 if r.url.host.startswith("hung-") else 0.01,
        leak_on_cancel=True,
    )
    sent = []

    def service(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/sendMessage"):
            sent.append(json.loads(request.content))
            return httpx.Response(200, json={"ok": True, "result": {}})
        ons = (FIXTURES / "calendar/ons_releases.json").read_text(encoding="utf-8")
        return httpx.Response(200, text=ons, headers={"content-type": "application/json"})

    ctx = make_ctx(tmp_path)
    ctx.fetcher = pooled_fetcher(pool, max_concurrency=8)
    ctx.http = Fetcher(
        "Herald-test",
        RateLimit(per_host_interval_s=0),
        client=httpx.AsyncClient(transport=httpx.MockTransport(service)),
        respect_robots=False,
    )
    ctx.cfg.calendars.enabled = ["ons"]
    ctx.cfg.calendars.days_ahead = 7

    items = await fetch_all(ctx, sources(40) + sources(8, prefix="hung"))

    by_status: dict[str, list] = {}
    for o in ctx.stats.sources:
        by_status.setdefault(o.status, []).append(o)
    assert len(by_status["ok"]) == 40 and len(by_status["error"]) == 8
    assert all(o.error.startswith("TimeoutError") for o in by_status["error"])
    assert len(items) == ctx.stats.funnel["fetched"] == 40
    with pytest.raises(httpx.PoolTimeout):  # the source pool really is exhausted
        await ctx.fetcher.get("https://late.example/feed", retries=0)

    events = await upcoming_events(ctx, date(2026, 12, 10))
    from herald.notify.telegram import TelegramNotifier

    res = await TelegramNotifier({"bot_token": TELEGRAM_TOKEN, "chat_id": "1"}, ctx).send(
        briefing()
    )

    assert events and not ctx.stats.failures
    assert res.ok and sent


async def test_Should_GiveCalendarsAndNotifiersTheirOwnClient_When_OpeningARun(tmp_path):
    cfg = make_config(tmp_path)
    async with pipeline.open_context(cfg) as ctx:
        assert ctx.http is not ctx.fetcher
        assert ctx.http.client is not ctx.fetcher.client
        fetch_pool = ctx.fetcher.client._transport._pool  # sized to the concurrency bound
        assert fetch_pool._max_connections == cfg.sources.rate_limit.max_concurrency
    assert ctx.fetcher.client.is_closed and ctx.http.client.is_closed


class CountingTransport(httpx.AsyncBaseTransport):
    """Counts requests in flight; answers like Reddit's token and listing endpoints."""

    def __init__(self) -> None:
        self.in_flight = self.peak = 0

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.in_flight += 1
        self.peak = max(self.peak, self.in_flight)
        await asyncio.sleep(0.02)
        self.in_flight -= 1
        if request.url.path == "/api/v1/access_token":
            return httpx.Response(200, json={"access_token": "tok"}, request=request)
        return httpx.Response(200, json={"data": {"children": []}}, request=request)


async def test_Should_WaitForAFetchSlot_When_RequestingTheRedditToken(monkeypatch):
    monkeypatch.setenv("REDDIT_CLIENT_ID", "id")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret")
    monkeypatch.setattr(RedditSource, "_token", None)
    transport = CountingTransport()
    fetcher = Fetcher(
        "Herald-test",
        RateLimit(per_host_interval_s=0, max_concurrency=1),
        client=httpx.AsyncClient(transport=transport),
        respect_robots=False,
    )
    reddit = RedditSource(spec("r", type="reddit", options={"subreddit": "x"}), fetcher)

    await asyncio.gather(
        *(fetcher.get(f"https://busy-{i}.example/feed") for i in range(3)),
        reddit.fetch(datetime.now(UTC)),
    )

    assert transport.peak == 1


async def test_Should_LogExceptionType_When_CalendarFailsWithEmptyMessage(tmp_path):
    def boom(request: httpx.Request) -> httpx.Response:
        raise TimeoutError  # str() is empty, like httpx.PoolTimeout in production

    ctx = make_ctx(tmp_path, httpx.MockTransport(boom))
    ctx.cfg.calendars.enabled = ["ons"]
    ctx.cfg.calendars.days_ahead = 7

    assert await upcoming_events(ctx, date(2026, 12, 10)) == []
    assert ctx.stats.failures == ["calendar ons: TimeoutError: "]
