"""RSS, Hacker News and Google News plugins against recorded responses."""

from datetime import UTC, datetime

import httpx

from herald.sources.google_news import GoogleNewsSource
from herald.sources.hackernews import HackerNewsSource
from herald.sources.rss import RSSSource
from tests.conftest import fixture_bytes, make_ctx, spec

LONG_AGO = datetime(2000, 1, 1, tzinfo=UTC)


def transport(routes: dict[str, bytes]) -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        for prefix, body in routes.items():
            if str(request.url).startswith(prefix):
                return httpx.Response(200, content=body)
        return httpx.Response(404)

    return httpx.MockTransport(handler)


async def test_Should_ParseItemsWithDatesAndLede_When_FetchingRss(tmp_path):
    ctx = make_ctx(tmp_path, transport({"https://feed.test/": fixture_bytes("rss/infomoney.xml")}))
    src = RSSSource(spec("infomoney", feed_url="https://feed.test/rss", lang="pt-BR"), ctx.fetcher)
    items = await src.fetch(LONG_AGO)
    assert len(items) == 6
    for it in items:
        assert it.title and it.url.startswith("http")
        assert it.published_at.tzinfo is not None
        assert it.lang == "pt-BR"
        assert "<" not in it.lede


async def test_Should_DecodeBrotli_When_ServerSendsBrRegardlessOfAcceptEncoding(tmp_path):
    def handler(request: httpx.Request) -> httpx.Response:
        body = fixture_bytes("rss/infomoney.xml.br")
        return httpx.Response(200, content=body, headers={"Content-Encoding": "br"})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    src = RSSSource(spec("istoe", feed_url="https://feed.test/rss"), ctx.fetcher)
    assert len(await src.fetch(LONG_AGO)) == 6


async def test_Should_DropOldEntries_When_OutsideWindow(tmp_path):
    ctx = make_ctx(tmp_path, transport({"https://feed.test/": fixture_bytes("rss/infomoney.xml")}))
    src = RSSSource(spec("infomoney", feed_url="https://feed.test/rss"), ctx.fetcher)
    assert await src.fetch(datetime(2100, 1, 1, tzinfo=UTC)) == []


async def test_Should_NeverKeepFullText_When_SourceIsPaywalled(tmp_path):
    ctx = make_ctx(tmp_path, transport({"https://feed.test/": fixture_bytes("rss/infomoney.xml")}))
    src = RSSSource(spec("pw", feed_url="https://feed.test/rss", paywall=True), ctx.fetcher)
    assert all(it.text is None and it.paywall for it in await src.fetch(LONG_AGO))


async def test_Should_MapPointsAndDiscussion_When_FetchingHackerNews(tmp_path):
    ctx = make_ctx(
        tmp_path,
        transport({"https://hn.algolia.com/": fixture_bytes("hackernews/search.json")}),
    )
    src = HackerNewsSource(spec("hn", type="hackernews", options={"min_points": 100}), ctx.fetcher)
    items = await src.fetch(LONG_AGO)
    assert len(items) == 8
    assert all(it.meta["points"] >= 100 for it in items)
    assert all(
        it.meta["discussion_url"].startswith("https://news.ycombinator.com/item?id=")
        for it in items
    )


async def test_Should_StripOutletSuffixAndRecordOutlet_When_ParsingGoogleNews(tmp_path):
    ctx = make_ctx(tmp_path)
    src = GoogleNewsSource(spec("gn-br", type="google_news"), ctx.fetcher)
    items = src.parse(fixture_bytes("google_news/selic.xml"), LONG_AGO, "Selic")
    assert len(items) == 8
    for it in items:
        outlet = it.meta["outlet"]
        assert outlet and not it.title.endswith(f" - {outlet}")
        assert it.meta["full_text"] is False
        assert it.source_name.endswith("(Google News)")


def test_Should_ApplySourceTimezone_When_FeedDatesHaveNoOffset(tmp_path):
    from herald.sources.base import parse_date

    assert parse_date("2026-11-27T21:05:00").hour == 21
    from zoneinfo import ZoneInfo

    assert parse_date("2026-11-27T21:05:00", ZoneInfo("America/Sao_Paulo")).hour == 0


async def test_Should_RefuseRedirect_When_TargetHostDisallowsInRobots():
    import pytest

    from herald.http import Fetcher, RobotsDisallowed

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            body = "User-agent: *\nDisallow: /\n" if request.url.host == "admin.test" else ""
            return httpx.Response(200, text=body)
        if request.url.host == "www.test":
            return httpx.Response(301, headers={"location": "https://admin.test/feed/"})
        return httpx.Response(200, text="<rss/>")

    f = Fetcher("Herald-test", client=httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    f.limits.per_host_interval_s = 0
    with pytest.raises(RobotsDisallowed):
        await f.get("https://www.test/feed/")
