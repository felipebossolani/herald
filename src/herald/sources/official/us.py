"""US official data: SEC EDGAR 8-K, FRED series, Federal Register, Congress.gov."""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta

from ...config import require
from ...models import Item
from ..base import Source, clean_text, parse_date, register

EDGAR_TICKERS = "https://www.sec.gov/files/company_tickers.json"
EDGAR_SUBMISSIONS = "https://data.sec.gov/submissions/CIK{cik:010d}.json"
FRED = "https://api.stlouisfed.org/fred"
FEDREG = "https://www.federalregister.gov/api/v1/documents.json"
CONGRESS = "https://api.congress.gov/v3/bill"

# 8-K item codes worth a headline
ITEMS_8K = {
    "1.01": "material agreement",
    "1.03": "bankruptcy",
    "2.01": "acquisition or disposition",
    "2.02": "results of operations",
    "2.05": "restructuring costs",
    "2.06": "impairment",
    "3.01": "delisting notice",
    "4.02": "non-reliance on financials",
    "5.01": "change in control",
    "5.02": "executive or director change",
    "7.01": "Regulation FD disclosure",
    "8.01": "other events",
}


def sec_headers() -> dict[str, str]:
    """SEC requires a User-Agent with contact details (name + email)."""
    return {"User-Agent": require(os.environ.get("SEC_USER_AGENT"), "SEC_USER_AGENT env var")}


@register
class SecEdgar8K(Source):
    """8-K filings for watchlist tickers (options.tickers or watchlists.us)."""

    type = "sec_edgar"

    async def fetch(self, since: datetime) -> list[Item]:
        tickers = [t.upper() for t in self.spec.options.get("tickers") or self.watchlists.us]
        if not tickers and not self.spec.options.get("ciks"):
            raise ValueError("no watchlist tickers configured (watchlists.us)")
        ciks: dict[str, int] = {
            k.upper(): int(v) for k, v in self.spec.options.get("ciks", {}).items()
        }
        missing = [t for t in tickers if t not in ciks]
        if missing:
            table = await self.fetcher.get_json(EDGAR_TICKERS, headers=sec_headers())
            for row in table.values():
                if row["ticker"].upper() in missing:
                    ciks[row["ticker"].upper()] = int(row["cik_str"])
        items = []
        for ticker, cik in ciks.items():
            data = await self.fetcher.get_json(
                EDGAR_SUBMISSIONS.format(cik=cik), headers=sec_headers()
            )
            items += self.parse(ticker, data, since)
        return items

    def parse(self, ticker: str, data: dict, since: datetime) -> list[Item]:
        recent = data.get("filings", {}).get("recent", {})
        name = data.get("name", ticker)
        cik = int(data.get("cik", 0))
        out = []
        for i, form in enumerate(recent.get("form", [])):
            if form not in ("8-K", "8-K/A"):
                continue
            accepted = parse_date(recent["acceptanceDateTime"][i])
            if accepted is None or accepted < since:
                continue
            codes = [
                c.strip() for c in recent.get("items", [""] * (i + 1))[i].split(",") if c.strip()
            ]
            labels = [ITEMS_8K[c] for c in codes if c in ITEMS_8K] or ["filing"]
            acc = recent["accessionNumber"][i].replace("-", "")
            doc = recent["primaryDocument"][i]
            out.append(
                self.item(
                    title=f"{name} ({ticker}) 8-K: {', '.join(labels)}",
                    url=f"https://www.sec.gov/Archives/edgar/data/{cik}/{acc}/{doc}",
                    published_at=accepted,
                    lede=f"{name} filed a Form {form} with the SEC (items {', '.join(codes) or 'n/a'}).",
                    meta={"full_text": False, "ticker": ticker, "items": codes},
                )
            )
        return out


@register
class FredSeries(Source):
    """New observations of key FRED series. Needs FRED_API_KEY (options.api_key)."""

    type = "fred"
    DEFAULT = [
        {"id": "CPIAUCSL", "name": "US CPI (index)"},
        {"id": "UNRATE", "name": "US unemployment rate", "unit": "%"},
        {"id": "PAYEMS", "name": "US nonfarm payrolls (thousands)"},
        {"id": "PCEPI", "name": "US PCE price index"},
        {"id": "GDPC1", "name": "US real GDP (billions, chained 2017 $)"},
    ]

    async def fetch(self, since: datetime) -> list[Item]:
        key = require(
            self.spec.options.get("api_key") or os.environ.get("FRED_API_KEY"), "FRED_API_KEY"
        )
        items = []
        for s in self.spec.options.get("series", self.DEFAULT):
            meta = await self.fetcher.get_json(
                f"{FRED}/series", params={"series_id": s["id"], "api_key": key, "file_type": "json"}
            )
            obs = await self.fetcher.get_json(
                f"{FRED}/series/observations",
                params={
                    "series_id": s["id"],
                    "api_key": key,
                    "file_type": "json",
                    "sort_order": "desc",
                    "limit": 2,
                },
            )
            items += self.parse(s, meta, obs, since)
        return items

    def parse(self, s: dict, meta: dict, obs: dict, since: datetime) -> list[Item]:
        info = (meta.get("seriess") or [{}])[0]
        # FRED format: "2026-11-13 07:44:02-06"
        raw = re.sub(r"([+-]\d\d)$", r"\1:00", info.get("last_updated", "").replace(" ", "T", 1))
        updated = parse_date(raw)
        rows = [o for o in obs.get("observations", []) if o.get("value") not in (".", None)]
        if not rows or updated is None or updated < since:
            return []
        unit = s.get("unit", "")
        last = rows[0]
        lede = f"{s['name']}: {last['value']}{unit} for {last['date']}"
        if len(rows) > 1:
            lede += f" (previous {rows[1]['value']}{unit} for {rows[1]['date']})"
        return [
            self.item(
                title=f"{s['name']}: {last['value']}{unit} ({last['date'][:7]})",
                url=f"https://fred.stlouisfed.org/series/{s['id']}?obs={last['date']}",
                published_at=updated,
                lede=lede + ".",
                meta={"full_text": False, "series": s["id"]},
            )
        ]


@register
class FederalRegister(Source):
    """Rules and proposed rules from financial regulators."""

    type = "federal_register"
    DEFAULT_AGENCIES = [
        "securities-and-exchange-commission",
        "consumer-financial-protection-bureau",
        "federal-reserve-system",
        "comptroller-of-the-currency",
        "federal-deposit-insurance-corporation",
        "commodity-futures-trading-commission",
        "treasury-department",
    ]

    async def fetch(self, since: datetime) -> list[Item]:
        params: list[tuple[str, str]] = [
            ("per_page", "100"),
            ("order", "newest"),
            ("conditions[publication_date][gte]", since.date().isoformat()),
            ("conditions[type][]", "RULE"),
            ("conditions[type][]", "PRORULE"),
        ]
        for a in self.spec.options.get("agencies", self.DEFAULT_AGENCIES):
            params.append(("conditions[agencies][]", a))
        resp = await self.fetcher.get(FEDREG, params=params)
        return self.parse(resp.json(), since)

    def parse(self, data: dict, since: datetime) -> list[Item]:
        out = []
        for r in data.get("results", []):
            published = parse_date(r.get("publication_date", "") + "T10:00:00+00:00")
            if published is None or published.date() < since.date():
                continue
            agencies = ", ".join(a.get("name", "") for a in r.get("agencies", []) if a.get("name"))
            kind = {"Rule": "Final rule", "Proposed Rule": "Proposed rule"}.get(
                r.get("type"), r.get("type")
            )
            out.append(
                self.item(
                    title=f"{kind}: {r['title']}",
                    url=r["html_url"],
                    published_at=published,
                    lede=clean_text(f"{agencies}. {r.get('abstract') or ''}", 1000),
                    meta={"full_text": False, "agencies": agencies},
                )
            )
        return out


@register
class CongressBills(Source):
    """Bills with recent actions matching keywords. Needs CONGRESS_API_KEY."""

    type = "congress"
    DEFAULT_KEYWORDS = [
        "bank",
        "financial",
        "stablecoin",
        "digital asset",
        "crypto",
        "payment",
        "securities",
        "artificial intelligence",
        "privacy",
        "tax",
        "tariff",
        "appropriations",
        "debt limit",
    ]

    async def fetch(self, since: datetime) -> list[Item]:
        key = require(
            self.spec.options.get("api_key") or os.environ.get("CONGRESS_API_KEY"),
            "CONGRESS_API_KEY",
        )
        data = await self.fetcher.get_json(
            CONGRESS,
            params={
                "api_key": key,
                "format": "json",
                "limit": 250,
                "sort": "updateDate+desc",
                "fromDateTime": (since - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ"),
            },
        )
        return self.parse(data, since)

    def parse(self, data: dict, since: datetime) -> list[Item]:
        kws = [k.lower() for k in self.spec.options.get("keywords", self.DEFAULT_KEYWORDS)]
        out = []
        for b in data.get("bills", []):
            action = b.get("latestAction") or {}
            title = b.get("title", "")
            when = parse_date((action.get("actionDate") or "") + "T20:00:00+00:00")
            if (
                when is None
                or when.date() < since.date()
                or not any(k in title.lower() for k in kws)
            ):
                continue
            num = f"{b.get('type', '')} {b.get('number', '')}".strip()
            congress = b.get("congress")
            out.append(
                self.item(
                    title=f"{num}: {title[:160]} — {action.get('text', '')[:80]}",
                    url=f"https://www.congress.gov/bill/{congress}th-congress/"
                    f"{'house' if b.get('type', '').startswith('H') else 'senate'}-bill/{b.get('number')}",
                    published_at=when,
                    lede=clean_text(
                        f"{title}. Latest action ({action.get('actionDate')}): {action.get('text', '')}"
                    ),
                    meta={"full_text": False},
                )
            )
        return out
