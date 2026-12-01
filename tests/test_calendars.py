"""Central-bank and statistics-office calendar providers against config and recorded
responses (ONS, StatCan, INE Spain, CZSO, INE Portugal)."""

import json
from datetime import date, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest

from herald.calendar import upcoming_events
from herald.calendar.providers import (
    CENTRAL_BANKS,
    CZSO,
    ONS,
    CentralBanks,
    INEPortugal,
    INESpain,
    StatCan,
)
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
    assert len(CENTRAL_BANKS) == 19
    for name, country, tz, url in CENTRAL_BANKS.values():
        assert name and len(country) == 2 and "/" in tz
        ZoneInfo(tz)
        assert url.startswith("https://")


async def test_Should_CoverEuroAreaBanks_When_EcbDatesConfigured(ctx):
    ctx.cfg.calendars.central_bank_dates = {"ecb": ["2027-02-04"], "nbu": ["2027-01-29"]}
    events = await CentralBanks(ctx).upcoming(date(2027, 1, 25), 14)
    by_title = {e.title: e for e in events}
    assert set(by_title) == {"ECB: rate decision", "NBU: rate decision"}
    ecb = by_title["ECB: rate decision"]
    assert (ecb.country, ecb.tz) == ("EU", "Europe/Berlin")
    assert ecb.source_url.startswith("https://www.ecb.europa.eu/")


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


def fixture_text(name: str) -> str:
    return (FIXTURES / "calendar" / name).read_text(encoding="utf-8")


def test_Should_KeepHeadlineReleases_When_ParsingStatCanSchedule(ctx):
    events = StatCan(ctx).parse(json.loads(fixture_text("statcan_key_indicators.json")))
    titles = {e.title for e in events}
    assert "StatCan: Consumer Price Index (November 2026)" in titles
    assert "StatCan: Labour Force Survey (November 2026)" in titles
    assert "StatCan: Gross domestic product, income and expenditure (Third quarter 2026)" in titles
    assert not any("Building permits" in t or "Wholesale" in t for t in titles)
    cpi = next(e for e in events if e.kind == "cpi")
    assert (cpi.date, cpi.time, cpi.tz, cpi.country) == (
        date(2026, 12, 14),
        "08:30",
        "America/Toronto",
        "CA",
    )
    gdp = next(e for e in events if e.date == date(2026, 11, 30) and e.kind == "gdp")
    assert gdp.source_url.startswith("https://www150.statcan.gc.ca/n1/daily-quotidien/261130/")
    assert cpi.source_url == "https://www150.statcan.gc.ca/n1/dai-quo/cal2-eng.htm"


def test_Should_KeepHeadlineReleases_When_ParsingIneSpainIcs(ctx):
    events = INESpain(ctx).parse(fixture_text("ine_es_calendar.ics"))
    got = {(e.date, e.time, e.kind, e.title) for e in events}
    assert (
        date(2026, 12, 30),
        "09:00",
        "cpi",
        "INE: Consumer Price Index. Avance. Diciembre 2026",
    ) in got
    assert (
        date(2027, 1, 29),
        "09:00",
        "gdp",
        "INE: Quarterly Spanish National Accounts. Avance. Trimestre 4/2026",
    ) in got
    assert (
        date(2027, 1, 29),
        "09:00",
        "jobs",
        "INE: Economically Active Population Survey. Quarter 4/2026",
    ) in got
    titles = {e.title for e in events}
    assert not any("Annual averages" in t or "Harmonized" in t or "Flows" in t for t in titles)
    assert all(e.country == "ES" and e.tz == "Europe/Madrid" for e in events)
    assert all(e.source_url.startswith("https://www.ine.es/") for e in events)


def test_Should_UseEnglishNamesAndLinks_When_ParsingCzsoIcs(ctx):
    events = CZSO(ctx).parse(fixture_text("czso_news_releases.ics"))
    by_title = {e.title: e for e in events}
    assert {e.kind for e in events} == {"cpi", "gdp", "jobs", "retail"}
    cpi = by_title["CZSO: Consumer price indices - inflation - November 2026"]
    assert (cpi.date, cpi.time, cpi.tz, cpi.country) == (
        date(2026, 12, 10),
        "09:00",
        "Europe/Prague",
        "CZ",
    )
    assert cpi.source_url.startswith("https://csu.gov.cz/rychle-informace/consumer-price")
    assert any(t.startswith("CZSO: Rates of employment, unemployment") for t in by_title)
    assert not any("Industry" in t or "Producer price" in t for t in by_title)


def test_Should_KeepHeadlineReleases_When_ParsingInePortugalIcs(ctx):
    events = INEPortugal(ctx).parse(fixture_text("ine_pt_calendar.ics"))
    got = [(e.date, e.time, e.kind, e.title) for e in events]
    assert got == [
        (date(2026, 12, 14), "11:00", "cpi", "INE Portugal: Consumer price index - November 2026"),
        (
            date(2026, 12, 28),
            "11:00",
            "retail",
            "INE Portugal: Trade Turnover, Employment, Wages and Salaries and Hours worked "
            "Indexes - November 2026",
        ),
        (
            date(2026, 12, 31),
            "11:00",
            "cpi",
            "INE Portugal: Consumer price index - December 2026 (Flash Estimate)",
        ),
        (
            date(2027, 1, 6),
            "11:00",
            "jobs",
            "INE Portugal: Monthly Employment and Unemployment Estimates - November 2026",
        ),
        (date(2027, 1, 13), "11:00", "cpi", "INE Portugal: Consumer price index - December 2026"),
    ]
    assert all(e.country == "PT" and e.tz == "Europe/Lisbon" for e in events)
    assert all(e.source_url.startswith("https://www.ine.pt/") for e in events)


def test_Should_ConvertToOfficeTime_When_IcsStartIsUtcOrAllDay(ctx):
    ics = (
        "BEGIN:VCALENDAR\r\nBEGIN:VEVENT\r\nDTSTART:20270714T070000Z\r\n"
        "SUMMARY:Retail Trade Indices. May\r\n  2027\r\nEND:VEVENT\r\n"
        "BEGIN:VEVENT\r\nDTSTART;VALUE=DATE:20270715\r\n"
        "SUMMARY:Consumer Price Index. June 2027\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    events = INESpain(ctx).parse(ics)
    assert [(e.date, e.time, e.title) for e in events] == [
        (date(2027, 7, 14), "09:00", "INE: Retail Trade Indices. May 2027"),
        (date(2027, 7, 15), None, "INE: Consumer Price Index. June 2027"),
    ]


@pytest.mark.parametrize(
    ("provider", "host", "fixture"),
    [
        ("statcan", "www150.statcan.gc.ca", "statcan_key_indicators.json"),
        ("ine_es", "www.ine.es", "ine_es_calendar.ics"),
        ("czso", "csu.gov.cz", "czso_news_releases.ics"),
        ("ine_pt", "www.ine.pt", "ine_pt_calendar.ics"),
    ],
)
async def test_Should_KeepOnlyTheWindow_When_FetchingStatisticsCalendars(
    tmp_path, provider, host, fixture
):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.host)
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        return httpx.Response(200, text=fixture_text(fixture))

    ctx = make_ctx(tmp_path, httpx.MockTransport(handler))
    ctx.cfg.calendars.enabled = [provider]
    ctx.cfg.calendars.days_ahead = 7
    start = {"ine_es": date(2026, 12, 28), "ine_pt": date(2026, 12, 10)}.get(
        provider, date(2026, 12, 1)
    )
    events = await upcoming_events(ctx, start)
    assert seen and set(seen) == {host}
    assert events
    assert all(start <= e.date <= start + timedelta(days=7) for e in events)
