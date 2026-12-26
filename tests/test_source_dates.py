"""Dates that follow no standard, in feeds and pages recorded on 2026-12-24 (first entries only)."""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
import yaml

from herald.catalog import SourceSpec
from herald.sources.base import day_end, day_only, parse_date
from herald.sources.html_list import HtmlListSource, parse_any_date
from herald.sources.rss import RSSSource
from herald.validate import check_feed
from tests.conftest import fixture_bytes, make_ctx

LONG_AGO = datetime(2000, 1, 1, tzinfo=UTC)
SOURCES = Path(__file__).parent.parent / "sources"


def catalog(file: str, id: str) -> SourceSpec:
    """The source's own catalog entry, so its options are tested as shipped."""
    entries = yaml.safe_load((SOURCES / file).read_text(encoding="utf-8"))
    return next(SourceSpec(**e) for e in entries if e["id"] == id)


def serve(body: bytes) -> httpx.MockTransport:
    return httpx.MockTransport(lambda r: httpx.Response(200, content=body))


async def fetch_rss(tmp_path, file: str, id: str):
    ctx = make_ctx(tmp_path, serve(fixture_bytes(f"dates/{id}.xml")))
    return await RSSSource(catalog(file, id), ctx.fetcher).fetch(LONG_AGO)


@pytest.mark.parametrize(
    ("file", "id", "newest"),
    [
        # "Qui, 24 Dez 2026 13:43:27 -0200"
        ("br-markets.yaml", "uol-economia", datetime(2026, 12, 24, 15, 43, 27, tzinfo=UTC)),
        # "24th Dec 26, 12:12pm", Auckland
        ("oceania.yaml", "interest-co-nz", datetime(2026, 12, 23, 23, 12, tzinfo=UTC)),
        # "20:29 | 25-12-2026", Algiers
        ("north-africa.yaml", "el-khabar", datetime(2026, 12, 25, 19, 29, tzinfo=UTC)),
        # "25 Déc 2026 08:00:42 +0000"
        ("africa.yaml", "mongabay-fr", datetime(2026, 12, 25, 8, 0, 42, tzinfo=UTC)),
    ],
)
async def test_Should_ReadDates_When_FeedFollowsNoStandard(tmp_path, file, id, newest):
    items = await fetch_rss(tmp_path, file, id)
    assert len(items) == 3
    assert max(it.published_at for it in items) == newest


async def test_Should_CountUntilTheEndOfTheDay_When_FeedFillsInMidnight(tmp_path):
    items = await fetch_rss(tmp_path, "europe-southeast.yaml", "cbbh")
    by_url = {it.url.rsplit("/", 1)[-1]: it.published_at for it in items}
    assert by_url["1833"] == datetime(2026, 12, 16, 22, 59, 59, tzinfo=UTC)  # "16.12.2026 00:00:00"


async def test_Should_ReadTheDateInTheLink_When_FeedHasNone(tmp_path):
    items = await fetch_rss(tmp_path, "europe-fr-it.yaml", "le-parisien")
    assert len(items) == 3
    paris = ZoneInfo("Europe/Paris")
    assert {it.published_at.astimezone(paris).date() for it in items} == {date(2026, 12, 24)}


async def test_Should_KeepTheLink_When_AnEmptyOneFollowsIt(tmp_path):
    items = await fetch_rss(tmp_path, "sports-world.yaml", "sportsnet")
    assert any(it.url.startswith("https://www.sportsnet.ca/nba/article/raptors") for it in items)


@pytest.mark.parametrize(
    ("file", "id", "first_day", "zone"),
    [
        ("topics.yaml", "agencia-fapesp", date(2026, 12, 22), "America/Sao_Paulo"),
        ("us-policy.yaml", "fdic-news", date(2026, 12, 10), "America/Sao_Paulo"),
    ],
)
def test_Should_ListReleases_When_TheSiteHasNoUsableFeed(ctx, file, id, first_day, zone):
    src = HtmlListSource(catalog(file, id), ctx.fetcher)
    page = fixture_bytes(f"dates/{id}.html").decode()
    items = src.parse(page, src.spec.options["list_url"], LONG_AGO)
    assert len(items) == 3
    assert all(it.title and it.url.startswith("https://") for it in items)
    assert items[0].published_at.astimezone(ZoneInfo(zone)).date() == first_day


def test_Should_StayInTheNextDailyWindow_When_AStoryIsDatedOnlyByDay():
    """Posted in the afternoon and dated "10/12/2026", read by the run of the next morning."""
    next_run = datetime(2026, 12, 11, 9, 15, tzinfo=UTC)
    published = parse_any_date("10/12/2026", "%d/%m/%Y")
    assert next_run - timedelta(hours=24) < published < next_run


def test_Should_NotDateInTheFuture_When_TheDayIsNotOver():
    midnight = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    assert midnight <= day_end(midnight) <= datetime.now(UTC)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("2026-12-10", True),
        ("Thu, 10 Dec 2026 00:00:00 +0000", True),
        ("2026-12-10T00:00:00Z", True),
        ("Thu, 10 Dec 2026 14:05:00 +00:00", False),
        ("2026-12-10T10:00:00+00:00", False),
        ("2026-12-10T14:00:00-03:00", False),
    ],
)
def test_Should_TellADayFromAMoment_When_ReadingADate(raw, expected):
    assert day_only(raw) is expected


def test_Should_ReadPortugueseMonths_When_ParsingRfc822():
    assert parse_date("Ter, 01 Set 2026 10:00:00 -0300") == datetime(2026, 9, 1, 13, tzinfo=UTC)


async def test_Should_MarkNoFeed_When_NoDateCanBeRead(tmp_path):
    ctx = make_ctx(tmp_path, serve(fixture_bytes("dates/hankyoreh-english.xml")))
    url = "https://english.hani.co.kr/rss/english_edition/"
    now = datetime(2026, 12, 24, 18, tzinfo=UTC)
    undated = await check_feed(ctx.fetcher, url, now, {})
    assert (undated.status, undated.note) == ("no_feed", "feed has no readable dates")
    assert (await check_feed(ctx.fetcher, url, now, {"allow_undated": True})).status == "ok"
