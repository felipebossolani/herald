"""Source validation: resolve feed URLs, check freshness, write status back to the
catalog, and generate docs/sources-report.md. Never drops an entry silently."""

from __future__ import annotations

import asyncio
import copy
import logging
import re
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
import yaml
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from .catalog import SourceSpec
from .http import Fetcher, RobotsDisallowed
from .sources import SOURCES
from .sources.rss import item_date, parse_feed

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


async def check_feed(fetcher: Fetcher, url: str, now: datetime, options: dict) -> Check:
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
    feed = parse_feed(resp.content, resp.headers.get("content-type", ""))
    if not feed.entries:
        return Check("no_feed", url, note="not a feed or empty")
    dates = [d for d in (item_date(e, options) for e in feed.entries) if d]
    newest = max(dates) if dates else None
    if newest is None:
        if options.get("allow_undated"):
            return Check("ok", url, note="feed has no dates")
        # a run would drop every item: nothing tells today's stories from old ones
        return Check("no_feed", url, note="feed has no readable dates")
    if newest < now - timedelta(days=FRESH_DAYS):
        return Check("dead", url, newest.date(), f"stale feed: newest item {newest.date()}")
    return Check("ok", url, newest.date())


async def resolve_rss(fetcher: Fetcher, spec: SourceSpec, now: datetime) -> Check:
    tried: list[Check] = []
    explicit = [spec.feed_url] if spec.feed_url else []
    explicit += spec.options.get("feed_candidates", [])
    for url in dict.fromkeys(explicit):
        c = await check_feed(fetcher, url, now, spec.options)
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
        c = await check_feed(fetcher, url, now, spec.options)
        if c.status == "ok":
            return c
        tried.append(c)
    if spec.site and not site_note:
        for url in common_candidates(spec.site):
            c = await check_feed(fetcher, url, now, spec.options)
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
    undated = next((c for c in tried if c.note == "feed has no readable dates"), None)
    if undated:
        return undated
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


DROP = object()  # marks a key apply_results removes from an entry
KEY_LINE = re.compile(r"^(- |  )([A-Za-z_][\w-]*):(?:\s|$)")
# Canonical key order; only used to place a key an entry does not have yet.
KEY_ORDER = [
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


def check_fields(entry: dict, c: Check, today: date) -> dict[str, Any]:
    """The fields validate owns, as they should read after this check (DROP removes one).

    The note is the validator's only when the status changes or the entry has none: a note on
    an entry whose status did not move is kept, so hand-written notes survive re-checks."""
    new: dict[str, Any] = {
        "status": c.status,
        "checked_at": today.isoformat(),
        "last_item_at": c.last_item.isoformat() if c.last_item else DROP,
    }
    if c.feed_url and entry.get("type") == "rss":
        new["feed_url"] = c.feed_url
    if c.status != entry.get("status") or not entry.get("note"):
        new["note"] = c.note or DROP
    opts = entry.get("options") or {}
    if c.status == "ok" and entry.get("type") == "rss" and "feed_candidates" in opts:
        rest = {k: v for k, v in opts.items() if k != "feed_candidates"}
        new["options"] = rest or DROP
    return new


def apply_results(path: Path, results: dict[str, Check], today: date) -> list[str]:
    """Write validation results into one catalog file in place.

    Only the changed validator-owned keys of checked entries are rewritten; comments, key
    order, quoting and every other line stay byte for byte. Pinned entries keep their
    researched status and note (only `checked_at` moves). Returns the ids of pinned entries
    that now validate ok, for a human to review and unpin."""
    text = path.read_text(encoding="utf-8")
    entries = yaml.safe_load(text) or []
    updates: dict[int, dict[str, Any]] = {}
    pinned_ok: list[str] = []
    for n, e in enumerate(entries):
        c = results.get(e["id"])
        if c is None:
            continue
        if e.get("pinned"):
            if c.status == "ok":
                pinned_ok.append(e["id"])
            new = {"checked_at": today.isoformat()}
        else:
            new = check_fields(e, c, today)
        changed = {k: v for k, v in new.items() if e.get(k, DROP) != v}
        if changed:
            updates[n] = changed
    if updates:
        out = edit_entries(text, updates)
        expected = copy.deepcopy(entries)
        for n, changed in updates.items():
            for k, v in changed.items():
                if v is DROP:
                    expected[n].pop(k, None)
                else:
                    expected[n][k] = v
        if yaml.safe_load(out) != expected:
            raise ValueError(f"{path}: layout not recognized, results not saved")
        path.write_text(out, encoding="utf-8")
    return pinned_ok


def edit_entries(text: str, updates: dict[int, dict[str, Any]]) -> str:
    """Set or drop top-level keys of list entries by editing only their lines.

    Expects the catalog layout (`- id: ...` at column 0, keys indented two spaces); new
    values are rendered the way the catalog is written (yaml.safe_dump, width 120)."""
    lines = text.split("\n")
    starts = [i for i, line in enumerate(lines) if line.startswith("- ")]
    if max(updates) >= len(starts):
        raise ValueError("layout not recognized: fewer `- ` lines than entries")
    for n in sorted(updates, reverse=True):  # bottom-up keeps earlier line numbers valid
        start = starts[n]
        end = starts[n + 1] if n + 1 < len(starts) else len(lines)
        while end > start + 1 and (not lines[end - 1].strip() or lines[end - 1][0] == "#"):
            end -= 1  # blank lines and column-0 comments before the next entry stay outside
        for key, value in updates[n].items():
            blocks = key_blocks(lines, start, end)
            new = [] if value is DROP else render_key(key, value)
            if key in blocks:
                a, b = blocks[key]
                if a == start:
                    if not new:
                        raise ValueError(f"cannot drop {key!r}, the first key of an entry")
                    new[0] = "- " + new[0][2:]
            else:
                later = [blocks[k][0] for k in KEY_ORDER[KEY_ORDER.index(key) + 1 :] if k in blocks]
                a = b = min(later, default=end)
                if a == start:
                    a = b = start + 1  # never insert above the entry's `- ` line
            lines[a:b] = new
            end += len(new) - (b - a)
    return "\n".join(lines)


def key_blocks(lines: list[str], start: int, end: int) -> dict[str, tuple[int, int]]:
    """Line range [a, b) of each top-level key of the entry in lines[start:end]."""
    blocks: dict[str, tuple[int, int]] = {}
    key = None
    for i in range(start, end):
        line = lines[i]
        m = KEY_LINE.match(line)
        if m:
            key = m.group(2)
            blocks[key] = (i, i + 1)
        elif key and (line.startswith("   ") or line.startswith("  - ")):
            blocks[key] = (blocks[key][0], i + 1)  # nested value or wrapped scalar
        else:
            key = None
    return blocks


def render_key(key: str, value: Any) -> list[str]:
    """One key as it would appear inside a list entry (same wrapping as a whole-file dump)."""
    text = yaml.safe_dump([{key: value}], sort_keys=False, allow_unicode=True, width=120)
    return ("  " + text[2:].rstrip("\n")).split("\n")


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
