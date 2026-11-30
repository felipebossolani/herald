"""Central-bank and ONS calendar providers against config and a recorded ONS response."""

import json
from datetime import date

import httpx
import pytest

from herald.calendar import upcoming_events
from herald.calendar.providers import CENTRAL_BANKS, ONS, CentralBanks
from tests.conftest import FIXTURES, make_ctx


def ons_fixture() -> dict:
    return json.loads((FIXTURES / "calendar/ons_releases.json").read_text(encoding="utf-8"))


async def test_Should_EmitRateDecisions_When_CentralBankDatesConfigured(ctx):
    ctx.cfg.calendars.central_bank_dates = {"boe": ["2027-02-04"], "banxico": ["2027-02-11"]}
    events = await CentralBanks(ctx).upcoming(date(2027, 2, 1), 14)
    by_title = {e.title: e for e in events}
    assert set(by_title) == {"Bank of England: rate decision", "Banxico: rate decision"}
    boe = by_title["Bank of England: rate decision"]
    assert (boe.date, boe.country, boe.tz, boe.time) == (
        date(2027, 2, 4),
        "GB",
        "Europe/London",
        None,
    )
    assert boe.source_url.startswith("https://www.bankofengland.co.uk/")


async def test_Should_ReturnNothing_When_NoCentralBankDatesConfigured(ctx):
    assert await CentralBanks(ctx).upcoming(date(2027, 2, 1), 14) == []


async def test_Should_Fail_When_CentralBankIdIsUnknown(ctx):
    ctx.cfg.calendars.central_bank_dates = {"ecbx": ["2027-02-04"]}
    with pytest.raises(ValueError, match="ecbx"):
        await CentralBanks(ctx).upcoming(date(2027, 2, 1), 14)


def test_Should_LinkEveryCentralBankToAnOfficialHttpsPage():
    assert len(CENTRAL_BANKS) == 15
    for name, country, tz, url in CENTRAL_BANKS.values():
        assert name and len(country) == 2 and "/" in tz
        assert url.startswith("https://")


def test_Should_KeepHeadlineReleases_When_ParsingOnsCalendar(ctx):
    events = ONS(ctx).parse(ons_fixture())
    titles = [e.title for e in events]
    assert "ONS: Consumer price inflation, UK: November 2026" in titles
    assert "ONS: GDP monthly estimate, UK: October 2026" in titles
    assert "ONS: GDP quarterly national accounts, UK: July to September 2026" in titles
    assert not any("time series" in t or "timeseries" in t for t in titles)
    assert not any("Deaths registered" in t or "Producer price" in t for t in titles)
    cpi = next(e for e in events if e.kind == "cpi")
    assert (cpi.date, cpi.time, cpi.tz, cpi.country) == (
        date(2026, 12, 16),
        "07:00",
        "Europe/London",
        "GB",
    )
    assert cpi.source_url.startswith("https://www.ons.gov.uk/releases/")


def test_Should_ConvertUtcToLondonTime_When_ReleaseFallsInSummer(ctx):
    data = {
        "releases": [
            {
                "uri": "/releases/consumerpriceinflationukjune2027",
                "description": {
                    "title": "Consumer price inflation, UK: June 2027",
                    "release_date": "2027-07-14T06:00:00.000Z",
                    "cancelled": False,
                },
            },
            {
                "uri": "/releases/gdpmonthlyestimateukmay2027",
                "description": {
                    "title": "GDP monthly estimate, UK: May 2027",
                    "release_date": "2027-07-10T06:00:00.000Z",
                    "cancelled": True,
                },
            },
        ]
    }
    events = ONS(ctx).parse(data)
    assert [(e.date, e.time, e.kind) for e in events] == [(date(2027, 7, 14), "07:00", "cpi")]


async def test_Should_QueryUpcomingWindow_When_FetchingOnsCalendar(tmp_path):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return httpx.Response(200, json=ons_fixture())

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    ctx.cfg.calendars.enabled = ["ons"]
    ctx.cfg.calendars.days_ahead = 7
    events = await upcoming_events(ctx, date(2026, 12, 10))
    assert seen and seen[0].host == "api.beta.ons.gov.uk"
    assert seen[0].params["release-type"] == "type-upcoming"
    assert seen[0].params["fromDate"] == "2026-12-10"
    assert seen[0].params["toDate"] == "2026-12-17"
    assert {e.title for e in events} >= {
        "ONS: GDP monthly estimate, UK: October 2026",
        "ONS: Consumer price inflation, UK: November 2026",
    }
    assert all(date(2026, 12, 10) <= e.date <= date(2026, 12, 17) for e in events)
