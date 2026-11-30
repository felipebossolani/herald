"""Source validation: resolve feed URLs, check freshness, write status back to the
catalog, and generate docs/sources-report.md. Never drops an entry silently."""

from __future__ import annotations

import asyncio
import logging
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import httpx
import yaml
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .catalog import SourceSpec
from .http import Fetcher, RobotsDisallowed
from .sources import SOURCES
from .sources.rss import entry_date, parse_feed

log = logging.getLogger(__name__)

FRESH_DAYS = 30
COMMON_PATHS = [
    "feed",
    "feed/",
    "rss",
    "rss/",
    "rss.xml",
    "feed.xml",
    "atom.xml",
    "index.xml",
    "feeds/posts/default",
    "?feed=rss2",
]
FEED_TYPES = (
    "application/rss+xml",
    "application/atom+xml",
    "application/rdf+xml",
    "application/feed+json",
    "text/xml",
)


@dataclass
class Check:
    status: str
    feed_url: str | None = None
    last_item: date | None = None
    note: str | None = None


def discover_links(html: str, base: str) -> list[str]:
    """RSS autodiscovery plus anchors that look like feed links."""
    tree = HTMLParser(html)
    out: list[str] = []
    for node in tree.css("link[rel~=alternate]"):
        t = (node.attributes.get("type") or "").lower()
        href = node.attributes.get("href")
        if href and any(t.startswith(ft) for ft in FEED_TYPES):
            out.append(urljoin(base, href))
    for node in tree.css("a[href]"):
        href = node.attributes.get("href") or ""
        low = href.lower()
        if ("rss" in low or "/feed" in low or "atom" in low) and not low.startswith(
            ("javascript:", "mailto:")
        ):
            if (
                low.endswith((".xml", ".rss", "/feed", "/feed/", "/rss", "/rss/"))
                or "format=feed" in low
            ):
                out.append(urljoin(base, href))
    return list(dict.fromkeys(out))


def common_candidates(site: str) -> list[str]:
    """Common feed paths under the site URL (never the host root for section sites)."""
    return [site.rstrip("/") + "/" + p for p in COMMON_PATHS]


def in_scope(site: str | None, url: str) -> bool:
    """A section site (host + path) only accepts feeds under its own path or another host
    (dedicated feed hosts), never the host-wide feed of a shared domain like gov.br."""
    if not site:
        return True
    s, u = urlsplit(site), urlsplit(url)
    path = s.path.strip("/")
    if not path or u.netloc.removeprefix("www.") != s.netloc.removeprefix("www."):
        return True
    section = path.rsplit("/", 1)[-1].lower()
    return section in (u.path + "?" + u.query).lower()


async def check_feed(fetcher: Fetcher, url: str, now: datetime) -> Check:
    try:
        resp = await fetcher.get(url, retries=1)
    except RobotsDisallowed:
        return Check("blocked", url, note="robots.txt disallows this URL")
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code == 429:
            return Check("unchecked", url, note="rate limited (HTTP 429); retry later")
        return Check("blocked" if code in (401, 403) else "dead", url, note=f"HTTP {code}")
    except Exception as e:
        return Check("dead", url, note=f"{type(e).__name__}: {e}"[:160])
    feed = parse_feed(resp.content)
    if not feed.entries:
        return Check("no_feed", url, note="not a feed or empty")
    dates = [d for d in (entry_date(e) for e in feed.entries) if d]
    newest = max(dates) if dates else None
    if newest is None:
        return Check("ok", url, note="feed has no dates")
    if newest < now - timedelta(days=FRESH_DAYS):
        return Check("dead", url, newest.date(), f"stale feed: newest item {newest.date()}")
    return Check("ok", url, newest.date())


async def resolve_rss(fetcher: Fetcher, spec: SourceSpec, now: datetime) -> Check:
    tried: list[Check] = []
    explicit = [spec.feed_url] if spec.feed_url else []
    explicit += spec.options.get("feed_candidates", [])
    for url in dict.fromkeys(explicit):
        c = await check_feed(fetcher, url, now)
        if c.status == "ok":
            return c
        tried.append(c)

    site_note = None
    discovered: list[str] = []
    out_of_scope: list[str] = []
    if spec.site:
        try:
            resp = await fetcher.get(spec.site, retries=1)
            discovered = discover_links(resp.text, str(resp.url))
        except RobotsDisallowed:
            site_note = "robots.txt disallows the site page"
        except httpx.HTTPStatusError as e:
            site_note = f"site HTTP {e.response.status_code}"
        except Exception as e:
            site_note = f"site unreachable: {type(e).__name__}"
    out_of_scope = [u for u in discovered if not in_scope(spec.site, u)]
    discovered = [u for u in discovered if in_scope(spec.site, u)]
    for url in discovered[:6]:
        c = await check_feed(fetcher, url, now)
        if c.status == "ok":
            return c
        tried.append(c)
    if spec.site and not site_note:
        for url in common_candidates(spec.site):
            c = await check_feed(fetcher, url, now)
            if c.status == "ok":
                return c
            if (c.status == "dead" and c.last_item) or (
                c.status == "blocked" and "robots" in (c.note or "")
            ):
                tried.append(c)

    stale = [c for c in tried if c.last_item]
    if stale:
        best = max(stale, key=lambda c: c.last_item)
        return Check("dead", best.feed_url, best.last_item, best.note)
    blocked = [c for c in tried if c.status == "blocked"]
    if blocked:
        return Check("blocked", blocked[0].feed_url, note=blocked[0].note)
    if site_note and ("HTTP 403" in site_note or "robots" in site_note or "HTTP 401" in site_note):
        return Check("blocked", None, note=site_note)
    if site_note and "unreachable" in site_note:
        return Check("dead", None, note=site_note)
    status = "scrape_needed" if spec.official else "no_feed"
    note = site_note or "no RSS/Atom feed found"
    if out_of_scope:
        note += f"; only a site-wide feed exists ({out_of_scope[0]})"
    return Check(status, None, note=note)


async def check_plugin(fetcher: Fetcher, spec: SourceSpec, now: datetime) -> Check:
    cls = SOURCES.get(spec.type)
    if cls is None:  # keep a status set by hand (e.g. blocked) with its explanation
        if spec.status not in ("ok", "unchecked") and spec.note:
            return Check(spec.status, spec.feed_url, spec.last_item_at, spec.note)
        return Check("unchecked", spec.feed_url, note=f"no plugin for type '{spec.type}'")
    try:
        items = await asyncio.wait_for(
            cls(spec, fetcher).fetch(now - timedelta(days=FRESH_DAYS)), 180
        )
    except RobotsDisallowed as e:
        return Check("blocked", spec.feed_url, note=f"robots.txt disallows {e}"[:200])
    except httpx.HTTPStatusError as e:
        code = e.response.status_code
        if code == 429:
            return Check("unchecked", spec.feed_url, note="rate limited (HTTP 429); retry later")
        return Check(
            "blocked" if code in (401, 403) else "dead", spec.feed_url, note=f"HTTP {code}"
        )
    except ValueError as e:
        if "configur" in str(e):
            return Check("unchecked", spec.feed_url, note=str(e)[:200])
        return Check("dead", spec.feed_url, note=f"ValueError: {e}"[:200])
    except Exception as e:
        return Check("dead", spec.feed_url, note=f"{type(e).__name__}: {e}"[:200])
    if not items:
        return Check("dead", spec.feed_url, note="no items in the last 30 days")
    newest = max(i.published_at for i in items).date()
    return Check("ok", spec.feed_url, newest, f"{len(items)} items in 30 days")


async def validate_specs(
    specs: list[SourceSpec], fetcher: Fetcher, concurrency: int = 24
) -> dict[str, Check]:
    now = datetime.now(UTC)
    sem = asyncio.Semaphore(concurrency)
    results: dict[str, Check] = {}

    async def one(spec: SourceSpec) -> None:
        async with sem:
            if spec.type == "rss":
                c = await resolve_rss(fetcher, spec, now)
            else:
                c = await check_plugin(fetcher, spec, now)
            results[spec.id] = c
            log.info("%-40s %-13s %s", spec.id, c.status, c.feed_url or c.note or "")

    await asyncio.gather(*(one(s) for s in specs))
    return results


def apply_results(path: Path, results: dict[str, Check], today: date) -> None:
    """Write status/feed_url/checked_at back into one catalog file, keeping order."""
    entries = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    for e in entries:
        c = results.get(e["id"])
        if c is None:
            continue
        if e.get("pinned") and c.status != "ok":
            e["checked_at"] = today.isoformat()  # researched status stays
            continue
        e.pop("pinned", None)
        e["status"] = c.status
        if c.feed_url and e.get("type") == "rss":
            e["feed_url"] = c.feed_url
        e["checked_at"] = today.isoformat()
        e["last_item_at"] = c.last_item.isoformat() if c.last_item else None
        e["note"] = c.note
        if c.status == "ok" and e.get("type") == "rss":
            opts = e.get("options") or {}
            opts.pop("feed_candidates", None)
            if opts:
                e["options"] = opts
            else:
                e.pop("options", None)
        for k in ("last_item_at", "note"):
            if e.get(k) is None:
                e.pop(k, None)
    order = [
        "id",
        "name",
        "site",
        "type",
        "feed_url",
        "status",
        "tier",
        "paywall",
        "lang",
        "country",
        "state",
        "route",
        "spectrum",
        "official",
        "pinned",
        "max_items",
        "full_text",
        "enabled",
        "options",
        "checked_at",
        "last_item_at",
        "note",
    ]
    ordered = [
        {k: e[k] for k in order if k in e} | {k: v for k, v in e.items() if k not in order}
        for e in entries
    ]
    path.write_text(
        yaml.safe_dump(ordered, sort_keys=False, allow_unicode=True, width=120), encoding="utf-8"
    )


def render_report(specs: list[SourceSpec]) -> str:
    by_status = Counter(s.status for s in specs)
    by_tier = Counter((s.tier, s.status) for s in specs)
    checked = max((s.checked_at for s in specs if s.checked_at), default=None)
    lines = [
        "# Sources report",
        "",
        f"Generated by `herald sources validate` on {checked or 'n/a'}. "
        f"{len(specs)} catalog entries. Nothing is dropped: every seed entry is listed with its "
        "status.",
        "",
        "| Status | Meaning |",
        "|---|---|",
        "| `ok` | Feed or API returned items published in the last 30 days |",
        "| `no_feed` | Site reachable, no RSS/Atom feed or API found |",
        "| `scrape_needed` | Official site without a feed; needs the `html_list` plugin "
        "with CSS selectors |",
        "| `dead` | Feed stale (newest item older than 30 days), unreachable, or erroring |",
        "| `blocked` | robots.txt or the server (HTTP 401/403) refuses automated access; "
        "Herald does not work around it |",
        "| `unchecked` | Not validated: credentials not configured, or rate-limited during the check |",
        "",
        "## Summary",
        "",
        "| Status | Count | Tier 1 | Tier 2 | Tier 3 |",
        "|---|---:|---:|---:|---:|",
    ]
    for st in ("ok", "no_feed", "scrape_needed", "dead", "blocked", "unchecked"):
        if by_status[st]:
            lines.append(
                f"| `{st}` | {by_status[st]} | {by_tier[(1, st)]} | {by_tier[(2, st)]} | "
                f"{by_tier[(3, st)]} |"
            )
    lines += [
        "",
        "Paywalled sources (`paywall: yes`) are used for headline, lede and metadata only; "
        "Herald never fetches their article pages.",
        "",
        "Politics `spectrum` labels are editorial approximations used to check balance "
        "(left, center-left, center, center-right, right, official). They are not "
        "endorsements; tune them in the catalog.",
        "",
    ]
    files: dict[str, list[SourceSpec]] = {}
    for s in specs:
        files.setdefault(s.file, []).append(s)
    for file, group in files.items():
        lines += [
            f"## `sources/{file}`",
            "",
            "| Source | Type | Tier | Paywall | Status | Feed / endpoint | Newest | Note |",
            "|---|---|---:|---|---|---|---|---|",
        ]
        for s in group:
            feed = f"<{s.feed_url}>" if s.feed_url else "—"
            name = f"[{s.name}]({s.site})" if s.site else s.name
            spec_label = f" ({s.spectrum})" if s.spectrum else ""
            note = (s.note or "").replace("|", "\\|")
            lines.append(
                f"| {name}{spec_label} | {s.type} | {s.tier} | {'yes' if s.paywall else 'no'} | "
                f"`{s.status}` | {feed} | {s.last_item_at or '—'} | {note} |"
            )
        lines.append("")
    return "\n".join(lines)
