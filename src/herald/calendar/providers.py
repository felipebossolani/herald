"""Calendar providers for the 'Upcoming' section. Missing data is omitted, never guessed."""

from __future__ import annotations

import os
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from selectolax.lexbor import LexborHTMLParser

from ..models import CalendarEvent
from . import CalendarProvider, is_business_day, next_business_day, register

IBGE_CAL = "https://servicodados.ibge.gov.br/api/v3/calendario/"
FOMC_PAGE = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
FRED_RELEASE_DATES = "https://api.stlouisfed.org/fred/releases/dates"
ONS_RELEASES = "https://api.beta.ons.gov.uk/v1/search/releases"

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
