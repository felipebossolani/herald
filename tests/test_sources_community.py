"""Community plugins and the generic HTML list scraper.

GitHub Trending is a recorded page. Reddit, Lobsters and GDELT fixtures are hand-built from
the documented formats (Reddit needs OAuth, Lobsters disallows generic agents in robots.txt,
GDELT rate-limited the recording host)."""

import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from herald.catalog import load_catalog
from herald.config import load_config
from herald.sources.community import (
    GdeltSource,
    GitHubReleases,
    GitHubTrending,
    LobstersSource,
    RedditSource,
)
from herald.sources.html_list import BRT, HtmlListSource
from tests.conftest import FIXTURES, make_ctx, spec

NOW = datetime.now(UTC)
HOUR_AGO = NOW - timedelta(hours=1)


def test_Should_ParseRepoAndStarsToday_When_ParsingTrending(ctx):
    html = (FIXTURES / "community/trending.html").read_text(encoding="utf-8")
    src = GitHubTrending(
        spec("gh", type="github_trending", options={"min_stars_today": 0}), ctx.fetcher
    )
    items = src.parse(html)
    assert len(items) == 6
    for it in items:
        assert it.url.startswith("https://github.com/") and "/" in it.title.split(":")[0]
        assert it.meta["points"] >= 0


def test_Should_FilterByScoreAndPreferExternalLink_When_ParsingReddit(ctx):
    data = {
        "data": {
            "children": [
                {
                    "data": {
                        "title": "New open model",
                        "score": 900,
                        "num_comments": 120,
                        "created_utc": HOUR_AGO.timestamp(),
                        "permalink": "/r/LocalLLaMA/comments/abc/x/",
                        "url_overridden_by_dest": "https://huggingface.co/blog/new-model",
                        "author": "u1",
                    }
                },
                {
                    "data": {
                        "title": "Discussion",
                        "score": 300,
                        "created_utc": HOUR_AGO.timestamp(),
                        "permalink": "/r/LocalLLaMA/comments/def/y/",
                        "selftext": "text body",
                    }
                },
                {
                    "data": {
                        "title": "Low",
                        "score": 3,
                        "created_utc": HOUR_AGO.timestamp(),
                        "permalink": "/r/LocalLLaMA/comments/ghi/z/",
                    }
                },
            ]
        }
    }
    src = RedditSource(
        spec("r", type="reddit", options={"subreddit": "LocalLLaMA", "min_score": 100}), ctx.fetcher
    )
    items = src.parse(data, NOW - timedelta(days=1))
    assert [i.url for i in items] == [
        "https://huggingface.co/blog/new-model",
        "https://www.reddit.com/r/LocalLLaMA/comments/def/y/",
    ]
    assert items[0].meta["discussion_url"].endswith("/abc/x/")


async def test_Should_UseOAuthApiNotWwwPages_When_FetchingReddit(tmp_path, monkeypatch):
    monkeypatch.setenv("REDDIT_CLIENT_ID", "id")
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "secret")
    RedditSource._token = None
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        if request.url.path == "/api/v1/access_token":
            return httpx.Response(200, json={"access_token": "tok"})
        assert request.headers["Authorization"] == "Bearer tok"
        return httpx.Response(200, json={"data": {"children": []}})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    ctx.fetcher.respect_robots = True  # www.reddit.com robots.txt must not be consulted
    await RedditSource(spec("r", type="reddit", options={"subreddit": "x"}), ctx.fetcher).fetch(
        HOUR_AGO
    )
    assert seen == ["www.reddit.com", "oauth.reddit.com"]
    RedditSource._token = None


def test_Should_ParseStories_When_ParsingLobsters(ctx):
    data = [
        {
            "short_id": "a",
            "short_id_url": "https://lobste.rs/s/a",
            "created_at": HOUR_AGO.isoformat(),
            "title": "Rust 2.0",
            "url": "https://blog.rust-lang.org/x",
            "score": 40,
            "comment_count": 12,
            "description": "",
            "comments_url": "https://lobste.rs/s/a/rust",
            "tags": ["rust"],
        }
    ]
    items = LobstersSource(spec("l", type="lobsters"), ctx.fetcher).parse(
        data, NOW - timedelta(days=1)
    )
    assert items[0].url == "https://blog.rust-lang.org/x" and items[0].meta["points"] == 40


def test_Should_SkipDraftsAndPrereleases_When_ParsingGitHubReleases(ctx):
    data = [
        {
            "name": "v1.0",
            "tag_name": "v1.0",
            "html_url": "https://github.com/o/r/releases/v1.0",
            "published_at": HOUR_AGO.isoformat(),
            "draft": False,
            "prerelease": False,
            "body": "notes",
        },
        {
            "name": "v1.1-rc",
            "html_url": "u",
            "published_at": HOUR_AGO.isoformat(),
            "draft": False,
            "prerelease": True,
        },
        {"name": "draft", "html_url": "u", "published_at": None, "draft": True},
    ]
    items = GitHubReleases(spec("g", type="github_releases"), ctx.fetcher).parse(
        "o/r", data, NOW - timedelta(days=1)
    )
    assert [i.title for i in items] == ["o/r v1.0"]


def test_Should_UseDomainAsOutletAndDropOld_When_ParsingGdelt(ctx):
    data = json.loads((FIXTURES / "community/gdelt.json").read_text(encoding="utf-8"))
    src = GdeltSource(
        spec("gd", type="gdelt", lang="pt-BR", options={"sourcecountry": "BR"}), ctx.fetcher
    )
    recorded_at = datetime(2026, 11, 29, 16, 0, tzinfo=UTC)  # fixture seendates are fixed
    items = src.parse(data, recorded_at - timedelta(hours=24))
    assert len(items) == 2
    assert items[0].source_name == "exemplo-noticias.com.br (GDELT)"


async def test_Should_BuildThemeQuery_When_FetchingGdelt(tmp_path):
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["q"] = request.url.params["query"]
        return httpx.Response(200, json={"articles": []})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    src = GdeltSource(
        spec(
            "gd",
            type="gdelt",
            options={"sourcecountry": "BR", "themes": ["ECON_INFLATION", "ELECTION"]},
        ),
        ctx.fetcher,
    )
    await src.fetch(NOW - timedelta(hours=24))
    assert captured["q"] == "sourcecountry:BR (theme:ECON_INFLATION OR theme:ELECTION)"


def _gdelt(id: str, fetcher) -> GdeltSource:
    return GdeltSource(spec(id, type="gdelt", options={"sourcecountry": "BR"}), fetcher)


@pytest.fixture
def sleeps(monkeypatch):
    """Record GDELT waits instead of sleeping."""
    recorded: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        recorded.append(seconds)

    monkeypatch.setattr(GdeltSource, "_sleep", staticmethod(fake_sleep))
    return recorded


async def test_Should_WaitRetryAfterAndRetry_When_GdeltReturns429(tmp_path, sleeps):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "17"}, text="slow down")
        return httpx.Response(200, json={"articles": []})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    assert await _gdelt("gd", ctx.fetcher).fetch(HOUR_AGO) == []
    assert len(calls) == 2
    assert 17 in sleeps


async def test_Should_GiveUp_When_GdeltRetryAfterExceedsTheCap(tmp_path, sleeps):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(429, headers={"Retry-After": "3600"})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    with pytest.raises(httpx.HTTPStatusError):
        await _gdelt("gd", ctx.fetcher).fetch(HOUR_AGO)
    assert len(calls) == 1
    assert 3600 not in sleeps


async def test_Should_StopAfterBoundedAttempts_When_GdeltKeepsTimingOut(tmp_path, sleeps):
    timeouts = []

    def handler(request: httpx.Request) -> httpx.Response:
        timeouts.append(request.extensions["timeout"]["read"])
        raise httpx.ReadTimeout("timed out", request=request)

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    with pytest.raises(httpx.TimeoutException):
        await _gdelt("gd", ctx.fetcher).fetch(HOUR_AGO)
    assert timeouts == [GdeltSource.TIMEOUT_S] * GdeltSource.ATTEMPTS


async def test_Should_SerializeAndSpaceRequests_When_SeveralGdeltSourcesRun(tmp_path, sleeps):
    in_flight = peak = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal in_flight, peak
        in_flight += 1
        peak = max(peak, in_flight)
        await asyncio.sleep(0.01)
        in_flight -= 1
        return httpx.Response(200, json={"articles": []})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    await asyncio.gather(*(_gdelt(f"gd{i}", ctx.fetcher).fetch(HOUR_AGO) for i in range(3)))
    assert peak == 1
    spacing = [s for s in sleeps if s > GdeltSource.INTERVAL_S - 1]
    assert len(spacing) == 2


async def test_Should_KeepEveryRequestFiveSecondsApart_When_AllGdeltSourcesRunWithRobots(
    tmp_path, monkeypatch
):
    """A fake GDELT that enforces its documented limit ("one every 5 seconds") on every request
    to its host, robots.txt included, on a virtual clock that GDELT's waits advance."""
    loop = asyncio.get_running_loop()
    skew = 0.0

    async def virtual_sleep(seconds: float) -> None:
        nonlocal skew
        skew += seconds

    monkeypatch.setattr(GdeltSource, "_sleep", staticmethod(virtual_sleep))
    hits: list[float] = []
    too_soon: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        now = loop.time() + skew
        early = bool(hits) and now - hits[-1] < 5.0
        hits.append(now)
        if early:
            too_soon.append(request.url.path)
            return httpx.Response(429, text="Please limit requests to one every 5 seconds")
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, json={"articles": []})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    ctx.fetcher.respect_robots = True
    example = load_config(Path(__file__).parent.parent / "config.example.json")
    catalog = [s for s in load_catalog(example) if s.type == "gdelt"]
    assert len(catalog) >= 2
    sources = [GdeltSource(s, ctx.fetcher) for s in catalog]
    got = await asyncio.gather(*(s.fetch(HOUR_AGO) for s in sources))
    assert got == [[]] * len(catalog)
    assert too_soon == []
    assert len(hits) == len(catalog) + 1  # one robots.txt, one request per source


async def test_Should_NotChargeQueueTimeToTheBudget_When_WaitingBehindAnotherGdeltSource(
    tmp_path, sleeps, monkeypatch
):
    monkeypatch.setattr(GdeltSource, "BUDGET_S", 0.3)

    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.2)  # each request fits the budget, both together do not
        return httpx.Response(200, json={"articles": []})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    got = await asyncio.gather(*(_gdelt(f"gd{i}", ctx.fetcher).fetch(HOUR_AGO) for i in range(2)))
    assert got == [[], []]


async def test_Should_NameTheLastError_When_GdeltBudgetRunsOut(tmp_path, sleeps, monkeypatch):
    monkeypatch.setattr(GdeltSource, "BUDGET_S", 0.1)
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "0"})
        await asyncio.sleep(1)
        return httpx.Response(200, json={"articles": []})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    with pytest.raises(TimeoutError, match=r"budget of 0s ran out during attempt 2 .*HTTP 429"):
        await _gdelt("gd", ctx.fetcher).fetch(HOUR_AGO)


async def test_Should_GiveUp_When_GdeltSlotIsNotFreeWithinTheQueueLimit(
    tmp_path, sleeps, monkeypatch
):
    monkeypatch.setattr(GdeltSource, "QUEUE_S", 0.05)

    async def handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.3)
        return httpx.Response(200, json={"articles": []})

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    first, second = await asyncio.gather(
        _gdelt("gd0", ctx.fetcher).fetch(HOUR_AGO),
        _gdelt("gd1", ctx.fetcher).fetch(HOUR_AGO),
        return_exceptions=True,
    )
    assert first == []
    assert isinstance(second, TimeoutError) and "request slot" in str(second)


def test_Should_FitEveryRetryInTheBudget_When_AllAttemptsTimeOutAndWaitTheMaxRetryAfter():
    g = GdeltSource
    worst = g.INTERVAL_S + g.ATTEMPTS * g.TIMEOUT_S + (g.ATTEMPTS - 1) * g.MAX_RETRY_AFTER_S
    assert worst <= g.BUDGET_S


def test_Should_ParseRetryAfterSecondsDecimalsAndHttpDate_When_GdeltSends429(ctx):
    src = _gdelt("gd", ctx.fetcher)
    later = (datetime.now(UTC) + timedelta(seconds=30)).strftime("%a, %d %b %Y %H:%M:%S GMT")

    def delay(value: str) -> float:
        return src._retry_delay(httpx.Response(429, headers={"Retry-After": value}), 1)

    assert delay("12") == 12
    assert delay("1.5") == 1.5
    assert 25 < delay(later) <= 30
    assert delay("garbage") == GdeltSource.INTERVAL_S


HTML = """
<ul class="news">
  <li><a href="/noticias/1">Resolução nova sobre fundos</a><span class="d">27/11/2026</span>
      <p>Resumo da norma.</p></li>
  <li><a href="https://outro.gov.br/n/2">Consulta pública aberta</a><span class="d">26/11/2026</span></li>
  <li><a href="/noticias/3">Notícia antiga</a><span class="d">01/01/2020</span></li>
  <li><span>sem link</span></li>
</ul>"""


def test_Should_ExtractListEntriesWithSelectors_When_ScrapingHtml(ctx):
    src = HtmlListSource(
        spec(
            "gov",
            type="html_list",
            options={
                "item": "ul.news li",
                "date": "span.d",
                "date_format": "%d/%m/%Y",
                "summary": "p",
            },
        ),
        ctx.fetcher,
    )
    items = src.parse(HTML, "https://www.gov.br/x/", datetime(2026, 11, 1, tzinfo=UTC))
    assert [i.url for i in items] == ["https://www.gov.br/noticias/1", "https://outro.gov.br/n/2"]
    assert (
        items[0].lede == "Resumo da norma."
        and items[0].published_at.astimezone(BRT).date().isoformat() == "2026-11-27"
    )


def test_Should_UseFetchTime_When_EntryHasNoDate(ctx):
    src = HtmlListSource(spec("gov", type="html_list", options={"item": "ul.news li"}), ctx.fetcher)
    items = src.parse(HTML, "https://www.gov.br/", datetime(2026, 11, 1, tzinfo=UTC))
    assert len(items) == 3 and all(i.meta["undated"] for i in items)


def test_Should_ParseMonthNameDates_When_ScrapingHtml():
    from herald.sources.html_list import parse_any_date

    assert parse_any_date("Nov 20, 2026", None).astimezone(BRT).date().isoformat() == "2026-11-20"
    named = parse_any_date(" November 29, 2026 ", "%B %d, %Y")
    assert named.astimezone(BRT).date().isoformat() == "2026-11-29"
    assert parse_any_date("Publicado em 27/11/2026 10:00", "%d/%m/%Y %H:%M").hour == 13
