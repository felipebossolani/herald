"""Calendar providers for the 'Upcoming' section. Missing data is omitted, never guessed."""

from __future__ import annotations

import os
import re
from datetime import date, datetime, timedelta
from typing import ClassVar
from zoneinfo import ZoneInfo

from selectolax.lexbor import LexborHTMLParser

from ..models import CalendarEvent
from . import CalendarProvider, is_business_day, next_business_day, register

IBGE_CAL = "https://servicodados.ibge.gov.br/api/v3/calendario/"
FOMC_PAGE = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FRED_RELEASE_DATES = "https://api.stlouisfed.org/fred/releases/dates"
ONS_RELEASES = "https://api.beta.ons.gov.uk/v1/search/releases"
STATCAN_KEY_INDICATORS = (
    "https://www150.statcan.gc.ca/n1/dai-quo/ssi/homepage/schedule-key_indicators-eng.json"
)
INE_ES_ICS = "https://www.ine.es/dynt3/Calendario/en/calendario.ics"
CZSO_ICS = "https://csu.gov.cz/pdi-ws/external/ics/ri"
INE_PT_ICS = "https://www.ine.pt/ine/calendario_ics.jsp?lang=EN"

MONTHS = {
    m: i
    for i, m in enumerate(
        [
            "january",
            "february",
            "march",
            "april",
            "may",
            "june",
            "july",
            "august",
            "september",
            "october",
            "november",
            "december",
        ],
        1,
    )
}
MONTHS.update({k[:3]: v for k, v in list(MONTHS.items())})


def _manual(ctx, kind: str) -> list[CalendarEvent]:
    out = []
    for e in ctx.cfg.calendars.manual:
        if e.get("kind") == kind:
            out.append(CalendarEvent.model_validate(e))
    return out


@register
class Copom(CalendarProvider):
    """Copom meeting dates from config (calendars.copom_dates: ["2027-01-27", ...],
    the decision day). BCB publishes the annual schedule; it has no public JSON."""

    name = "copom"

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        out = _manual(self.ctx, "copom")
        for d in self.ctx.cfg.calendars.copom_dates:
            out.append(
                CalendarEvent(
                    date=date.fromisoformat(d),
                    time="18:30",
                    country="BR",
                    kind="copom",
                    title="Copom: decisão da Selic",
                    source_url="https://www.bcb.gov.br/controleinflacao/calendarioreunioescopom",
                )
            )
        return out


# bank id -> (name, country, tz, official page that publishes the decision schedule).
# None of these banks publishes its schedule in a machine-readable format (several of the pages
# block automated clients), so the dates come from config, copied from these pages, as for Copom.
CENTRAL_BANKS: dict[str, tuple[str, str, str, str]] = {
    "banxico": (
        "Banxico",
        "MX",
        "America/Mexico_City",
        "https://www.banxico.org.mx/publicaciones-y-prensa/"
        "anuncios-de-las-decisiones-de-politica-monetaria/anuncios-politica-monetaria-t.html",
    ),
    "bcch": (
        "BCCh",
        "CL",
        "America/Santiago",
        "https://www.bcentral.cl/web/banco-central/noticias-y-publicaciones/prensa/"
        "calendario-de-politica-monetaria-y-financiera",
    ),
    "banrep": (
        "BanRep",
        "CO",
        "America/Bogota",
        "https://www.banrep.gov.co/es/calendario-junta-directiva",
    ),
    "bcrp": ("BCRP", "PE", "America/Lima", "https://www.bcrp.gob.pe/"),
    "boc": (
        "Bank of Canada",
        "CA",
        "America/Toronto",
        "https://www.bankofcanada.ca/core-functions/monetary-policy/key-interest-rate/",
    ),
    "rba": (
        "RBA",
        "AU",
        "Australia/Sydney",
        "https://www.rba.gov.au/schedules-events/board-meeting-schedules.html",
    ),
    "rbnz": (
        "RBNZ",
        "NZ",
        "Pacific/Auckland",
        "https://www.rbnz.govt.nz/news-and-events/how-we-release-information/"
        "ocr-decision-dates-and-financial-stability-report-dates-to-feb-2028",
    ),
    "boe": (
        "Bank of England",
        "GB",
        "Europe/London",
        "https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates",
    ),
    "riksbank": (
        "Riksbank",
        "SE",
        "Europe/Stockholm",
        "https://www.riksbank.se/en-gb/press-and-published/calendar/",
    ),
    "norges_bank": (
        "Norges Bank",
        "NO",
        "Europe/Oslo",
        "https://www.norges-bank.no/en/topics/Monetary-policy/Monetary-policy-meetings/",
    ),
    "snb": (
        "SNB",
        "CH",
        "Europe/Zurich",
        "https://www.snb.ch/en/services-events/digital-services/event-schedule",
    ),
    "nbp": (
        "NBP",
        "PL",
        "Europe/Warsaw",
        "https://nbp.pl/en/monetary-policy/schedule-of-mpc-meetings",
    ),
    "cnb": ("CNB", "CZ", "Europe/Prague", "https://www.cnb.cz/en/about_cnb/bank-board/"),
    "mnb": (
        "MNB",
        "HU",
        "Europe/Budapest",
        "https://www.mnb.hu/en/monetary-policy/the-monetary-council",
    ),
    "bnr": (
        "BNR",
        "RO",
        "Europe/Bucharest",
        "https://www.bnr.ro/en/2528-nbr-board-meetings-calendar",
    ),
    # euro area: the ECB sets the rates for every national central bank that has the euro
    "ecb": (
        "ECB",
        "EU",
        "Europe/Berlin",
        "https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html",
    ),
    "cbi": (
        "Central Bank of Iceland",
        "IS",
        "Atlantic/Reykjavik",
        "https://www.cb.is/monetary-policy/monetary-policy-committee",
    ),
    "nbu": ("NBU", "UA", "Europe/Kyiv", "https://bank.gov.ua/en/monetary/schedule"),
    "bccr": (
        "BCCR",
        "CR",
        "America/Costa_Rica",
        "https://www.bccr.fi.cr/cr/es/politica-monetaria/informes-y-comunicados-sobre-politica-"
        "monetaria/calendario-politica-monetaria.html",
    ),
}


@register
class CentralBanks(CalendarProvider):
    """Rate decisions of other central banks, from calendars.central_bank_dates
    ({"boe": ["2027-02-04", ...]}), copied from each bank's official calendar page."""

    name = "central_banks"

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        configured = self.ctx.cfg.calendars.central_bank_dates
        unknown = sorted(set(configured) - set(CENTRAL_BANKS))
        if unknown:
            raise ValueError(f"unknown central bank id(s): {', '.join(unknown)}")
        out = []
        for bank, dates in configured.items():
            name, country, tz, url = CENTRAL_BANKS[bank]
            for d in dates:
                out.append(
                    CalendarEvent(
                        date=date.fromisoformat(d),
                        tz=tz,
                        country=country,
                        kind="rate_decision",
                        title=f"{name}: rate decision",
                        source_url=url,
                    )
                )
        return out


@register
class Focus(CalendarProvider):
    """Boletim Focus: every Monday 08:25 BRT (next business day when Monday is a holiday)."""

    name = "focus"

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        out = []
        d = start
        while d <= start + timedelta(days=days):
            if d.weekday() == 0:
                pub = d if is_business_day(d, "B3") else next_business_day(d, "B3")
                out.append(
                    CalendarEvent(
                        date=pub,
                        time="08:25",
                        country="BR",
                        kind="focus",
                        title="Boletim Focus (BCB)",
                        source_url="https://www.bcb.gov.br/publicacoes/focus",
                    )
                )
            d += timedelta(days=1)
        return out


@register
class IBGE(CalendarProvider):
    """IBGE release calendar, filtered to market-moving indicators."""

    name = "ibge"
    KEYWORDS = (
        "IPCA",
        "INPC",
        "Contas Nacionais",
        "PNAD Contínua",
        "Produção Industrial",
        "Pesquisa Mensal de Comércio",
        "Pesquisa Mensal de Serviços",
    )

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        end = start + timedelta(days=days)
        data = await self.ctx.fetcher.get_json(
            IBGE_CAL,
            params={
                "de": start.strftime("%m-%d-%Y"),
                "ate": end.strftime("%m-%d-%Y"),
                "qtd": 200,
            },
        )
        return self.parse(data)

    def parse(self, data: dict) -> list[CalendarEvent]:
        out = []
        for r in data.get("items", []):
            title = r.get("nome_produto") or r.get("titulo", "")
            if not any(k.lower() in title.lower() for k in self.KEYWORDS):
                continue
            when = datetime.strptime(r["data_divulgacao"], "%d/%m/%Y %H:%M:%S")
            ref = ""
            if r.get("mes_referencia_fim"):
                ref = f" ({r['mes_referencia_fim']:02d}/{r['ano_referencia_fim']})"
            out.append(
                CalendarEvent(
                    date=when.date(),
                    time=when.strftime("%H:%M"),
                    country="BR",
                    kind="ibge",
                    title=f"IBGE: {title}{ref}",
                    source_url="https://www.ibge.gov.br/calendario-de-divulgacao.html",
                )
            )
        return out


@register
class FOMC(CalendarProvider):
    name = "fomc"

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        resp = await self.ctx.fetcher.get(FOMC_PAGE)
        return self.parse(resp.text)

    @staticmethod
    def parse(html: str) -> list[CalendarEvent]:
        tree = LexborHTMLParser(html)
        out = []
        year = None
        for node in tree.css("div.panel-heading, div.fomc-meeting"):
            classes = node.attributes.get("class") or ""
            if "panel-heading" in classes:
                m = re.search(r"(\d{4}) FOMC Meetings", node.text())
                year = int(m.group(1)) if m else None
                continue
            month_node = node.css_first(".fomc-meeting__month")
            date_node = node.css_first(".fomc-meeting__date")
            if year is None or not month_node or not date_node:
                continue
            month_txt = month_node.text(strip=True).lower().split("/")[-1]
            days_txt = re.sub(r"[^\d-]", "", date_node.text(strip=True))
            if month_txt not in MONTHS or not days_txt:
                continue
            last_day = int(days_txt.split("-")[-1])
            out.append(
                CalendarEvent(
                    date=date(year, MONTHS[month_txt], last_day),
                    time="14:00",
                    tz="America/New_York",
                    country="US",
                    kind="fomc",
                    title="FOMC: rate decision",
                    source_url=FOMC_PAGE,
                )
            )
        return out


@register
class ONS(CalendarProvider):
    """UK release calendar from the ONS API (official, keyless JSON), filtered to CPI, GDP,
    the labour market and retail sales. Cancelled releases and time-series companions are
    dropped."""

    name = "ons"
    LONDON = ZoneInfo("Europe/London")
    PREFIXES = (
        ("Consumer price inflation, UK:", "cpi"),
        ("GDP monthly estimate, UK:", "gdp"),
        ("GDP first quarterly estimate, UK:", "gdp"),
        ("GDP quarterly national accounts, UK:", "gdp"),
        ("UK Labour Market:", "jobs"),
        ("Retail sales, Great Britain:", "retail"),
    )

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        data = await self.ctx.fetcher.get_json(
            ONS_RELEASES,
            params={
                "release-type": "type-upcoming",
                "fromDate": start.isoformat(),
                "toDate": (start + timedelta(days=days)).isoformat(),
                "sort": "release_date_asc",
                "limit": 100,
            },
        )
        return self.parse(data)

    def parse(self, data: dict) -> list[CalendarEvent]:
        out = []
        for r in data.get("releases") or []:
            desc = r.get("description") or {}
            title = (desc.get("title") or "").strip()
            if desc.get("cancelled") or re.search(r"time ?series", title):
                continue
            kind = next((k for p, k in self.PREFIXES if title.startswith(p)), None)
            if not kind or not desc.get("release_date"):
                continue
            when = datetime.fromisoformat(desc["release_date"].replace("Z", "+00:00"))
            local = when.astimezone(self.LONDON)
            out.append(
                CalendarEvent(
                    date=local.date(),
                    time=local.strftime("%H:%M"),
                    tz="Europe/London",
                    country="GB",
                    kind=kind,
                    title=f"ONS: {title}",
                    source_url=f"https://www.ons.gov.uk{r['uri']}" if r.get("uri") else None,
                )
            )
        return out


@register
class StatCan(CalendarProvider):
    """Canadian release dates from Statistics Canada's key-indicator schedule (official, keyless
    JSON behind The Daily's calendar), filtered to CPI, GDP, the Labour Force Survey and retail
    trade. The Daily publishes at 08:30 Eastern; the feed's times only order a day's releases."""

    name = "statcan"
    TITLES = {
        "Consumer Price Index": "cpi",
        "Gross domestic product, income and expenditure": "gdp",
        "Gross domestic product by industry": "gdp",
        "Labour Force Survey": "jobs",
        "Retail trade": "retail",
    }

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        return self.parse(await self.ctx.fetcher.get_json(STATCAN_KEY_INDICATORS))

    def parse(self, data: list) -> list[CalendarEvent]:
        out = []
        for r in data:
            title = (r.get("title") or "").strip()
            kind = self.TITLES.get(title)
            if not kind or not r.get("date"):
                continue
            ref = (r.get("description") or "").strip()
            url = r.get("url") or ""
            out.append(
                CalendarEvent(
                    date=date.fromisoformat(r["date"][:10]),
                    time="08:30",
                    tz="America/Toronto",
                    country="CA",
                    kind=kind,
                    title=f"StatCan: {title}" + (f" ({ref})" if ref else ""),
                    source_url=(
                        f"https://www150.statcan.gc.ca/n1{url}"
                        if url.startswith("/")
                        else "https://www150.statcan.gc.ca/n1/dai-quo/cal2-eng.htm"
                    ),
                )
            )
        return out


def _ics_unescape(value: str) -> str:
    return re.sub(r"\\([\\,;nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), value)


def _ics_events(text: str, tz: ZoneInfo) -> list[tuple[datetime | date, str, str]]:
    """(start, summary, description) of each VEVENT in an iCalendar file. Timed starts are
    converted to `tz` (floating times are read as `tz`); all-day starts stay dates."""
    text = re.sub(r"\r?\n[ \t]", "", text)  # unfold continuation lines
    out: list[tuple[datetime | date, str, str]] = []
    for block in text.split("BEGIN:VEVENT")[1:]:
        props: dict[str, tuple[str, str]] = {}
        for line in block.split("END:VEVENT")[0].splitlines():
            name, sep, value = line.partition(":")
            if sep:
                key, _, params = name.partition(";")
                props.setdefault(key.upper(), (params, value.strip()))
        params, value = props.get("DTSTART", ("", ""))
        m = re.fullmatch(r"(\d{8})(?:T(\d{6})(Z?))?", value)
        if not m:
            continue
        if not m.group(2):
            start: datetime | date = datetime.strptime(m.group(1), "%Y%m%d").date()
        else:
            when = datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S")
            tzid = re.search(r"TZID=([^;]+)", params)
            src = ZoneInfo("UTC") if m.group(3) else ZoneInfo(tzid.group(1)) if tzid else tz
            start = when.replace(tzinfo=src).astimezone(tz)
        summary = _ics_unescape(props.get("SUMMARY", ("", ""))[1]).strip()
        out.append((start, summary, _ics_unescape(props.get("DESCRIPTION", ("", ""))[1])))
    return out


class _IcsReleases(CalendarProvider):
    """Release calendar published by a statistics office as an iCalendar file, filtered to
    headline releases by title prefix (`PREFIXES`: (prefix, kind)). Titles containing any of
    `SKIP` are dropped."""

    URL: ClassVar[str]
    TZ: ClassVar[str]
    COUNTRY: ClassVar[str]
    LABEL: ClassVar[str]
    CALENDAR_PAGE: ClassVar[str]
    PREFIXES: ClassVar[tuple[tuple[str, str], ...]]
    SKIP: ClassVar[tuple[str, ...]] = ()

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        return self.parse((await self.ctx.fetcher.get(self.URL)).text)

    def title(self, summary: str, description: str) -> str:
        return summary

    def link(self, description: str) -> str:
        return self.CALENDAR_PAGE

    def parse(self, text: str) -> list[CalendarEvent]:
        out = []
        for start, summary, description in _ics_events(text, ZoneInfo(self.TZ)):
            title = self.title(summary, description)
            if any(s in title for s in self.SKIP):
                continue
            kind = next((k for p, k in self.PREFIXES if title.startswith(p)), None)
            if not kind:
                continue
            timed = isinstance(start, datetime)
            out.append(
                CalendarEvent(
                    date=start.date() if timed else start,
                    time=start.strftime("%H:%M") if timed else None,
                    tz=self.TZ,
                    country=self.COUNTRY,
                    kind=kind,
                    title=f"{self.LABEL}: {title}",
                    source_url=self.link(description),
                )
            )
        return out


@register
class INESpain(_IcsReleases):
    """Spanish release dates from INE's official iCalendar (English edition): CPI (flash and
    final), quarterly national accounts, the labour force survey (EPA) and retail trade."""

    name = "ine_es"
    URL = INE_ES_ICS
    TZ = "Europe/Madrid"
    COUNTRY = "ES"
    LABEL = "INE"
    CALENDAR_PAGE = "https://www.ine.es/en/daco/daco41/calen_ics_en.htm"
    PREFIXES = (
        ("Consumer Price Index.", "cpi"),
        ("Quarterly Spanish National Accounts.", "gdp"),
        ("Economically Active Population Survey.", "jobs"),
        ("Retail Trade Indices.", "retail"),
    )
    SKIP = ("Annual averages", "Weightings")

    def link(self, description: str) -> str:
        m = re.search(r"https://www\.ine\.es/\S+", description)
        return m.group(0) if m else self.CALENDAR_PAGE


@register
class CZSO(_IcsReleases):
    """Czech release dates from the CZSO news-release iCalendar (official, keyless), titled
    with the English names it carries: CPI (flash and final), GDP, employment and retail."""

    name = "czso"
    URL = CZSO_ICS
    TZ = "Europe/Prague"
    COUNTRY = "CZ"
    LABEL = "CZSO"
    CALENDAR_PAGE = "https://csu.gov.cz/kalendar-vsech-produktu-csu-v-ical"
    PREFIXES = (
        ("Consumer price indices", "cpi"),
        ("Flash estimate of CPI", "cpi"),
        ("GDP Preliminary Estimate", "gdp"),
        ("GDP Resources and Uses", "gdp"),
        ("Rates of employment", "jobs"),
        ("Retail trade", "retail"),
    )

    def title(self, summary: str, description: str) -> str:
        m = re.search(r"Name: (.+)", description)
        return m.group(1).strip() if m else summary

    def link(self, description: str) -> str:
        # the English URL follows the English name; the Czech one comes first
        urls = re.findall(r"URL: (https://csu\.gov\.cz/\S+)", description)
        return urls[-1] if urls else self.CALENDAR_PAGE


@register
class INEPortugal(_IcsReleases):
    """Portuguese release dates from INE's official iCalendar (English edition): CPI (flash and
    final), quarterly national accounts, monthly employment estimates and trade turnover
    (retail). Summaries read "Title - Period|Note"; the note becomes a parenthetical."""

    name = "ine_pt"
    URL = INE_PT_ICS
    TZ = "Europe/Lisbon"
    COUNTRY = "PT"
    LABEL = "INE Portugal"
    CALENDAR_PAGE = "https://www.ine.pt/xportal/xmain?xpid=INE&xpgid=ics_feeds&xlang=EN"
    PREFIXES = (
        ("Consumer price index", "cpi"),
        ("Quarterly National Accounts", "gdp"),
        ("Monthly Employment and Unemployment Estimates", "jobs"),
        ("Trade Turnover, Employment", "retail"),
    )

    def title(self, summary: str, description: str) -> str:
        name, _, note = summary.partition("|")
        name = " ".join(name.split())
        return f"{name} ({note.strip()})" if note.strip() else name


class _FredReleases(CalendarProvider):
    """Release dates from FRED (BLS/BEA sites block automated clients). Needs FRED_API_KEY."""

    RELEASES: dict[int, tuple[str, str]] = {}

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        key = self.ctx.cfg.calendars.fred_api_key or os.environ.get("FRED_API_KEY")
        if not key or "${" in key:
            return []
        data = await self.ctx.fetcher.get_json(
            FRED_RELEASE_DATES,
            params={
                "api_key": key,
                "file_type": "json",
                "realtime_start": start.isoformat(),
                "realtime_end": (start + timedelta(days=days)).isoformat(),
                "include_release_dates_with_no_data": "true",
                "limit": 1000,
            },
        )
        return self.parse(data)

    def parse(self, data: dict) -> list[CalendarEvent]:
        out = []
        for r in data.get("release_dates", []):
            rid = int(r.get("release_id", 0))
            if rid in self.RELEASES:
                title, time = self.RELEASES[rid]
                out.append(
                    CalendarEvent(
                        date=date.fromisoformat(r["date"]),
                        time=time,
                        tz="America/New_York",
                        country="US",
                        kind=self.name,
                        title=title,
                        source_url=f"https://fred.stlouisfed.org/releases/{rid}",
                    )
                )
        return out


@register
class BLS(_FredReleases):
    name = "bls"
    RELEASES = {
        10: ("BLS: Consumer Price Index (CPI)", "08:30"),
        50: ("BLS: Employment Situation (payrolls)", "08:30"),
        46: ("BLS: Producer Price Index (PPI)", "08:30"),
        192: ("BLS: JOLTS", "10:00"),
    }


@register
class BEA(_FredReleases):
    name = "bea"
    RELEASES = {
        53: ("BEA: Gross Domestic Product (GDP)", "08:30"),
        54: ("BEA: Personal Income and Outlays (PCE)", "08:30"),
    }


@register
class Earnings(CalendarProvider):
    """Earnings dates for watchlist companies from calendars.manual (kind: earnings).
    No free, reliable public API exists for B3 and US earnings dates."""

    name = "earnings"

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        return _manual(self.ctx, "earnings")
