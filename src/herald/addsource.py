"""`herald sources add <url>`: find a site's feed, let the AI fill in the catalog entry,
confirm, append it to sources/*.yaml.

The fetching is deterministic (feed discovery, robots.txt, sample items); the model only
proposes the fields that need judgment: name, country, tier, paywall, route and the file.
Without an AI provider the entry gets plain defaults to edit by hand.
"""

from __future__ import annotations

import asyncio
import glob
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from .ai.base import LLM, NoLLM, make_llm, parse_json
from .catalog import SourceSpec, load_catalog
from .config import Config
from .http import Fetcher
from .onboarding import all_categories
from .sources.rss import parse_feed
from .validate import resolve_rss

SAMPLE = 15
SYSTEM = """You add news outlets to the source catalog of a daily news briefing.
Given an outlet's feed and a sample of its latest headlines, reply with one JSON object:
{"id": "kebab-case-slug", "name": "Outlet name as readers know it", "country": "ISO-3166 alpha-2 or null",
 "lang": "BCP-47 such as pt-BR or en", "tier": 1|2|3, "paywall": true|false,
 "route": "auto" or ["category-id", ...], "file": "one of the catalog files", "reason": "one short sentence, under 20 words"}
Rules:
- tier 1: major national or reference outlet; 2: solid specialised or regional outlet; 3: niche, low volume or low signal.
- route "auto" for general-interest outlets whose stories span many categories; otherwise list only
  the category ids (from the list given) that the sample headlines clearly belong to.
- paywall true only if the outlet is known to put most articles behind a subscription.
- file: the catalog file whose region/topic fits the outlet best.
Reply with the JSON object only."""


@dataclass
class Proposal:
    url: str
    entry: dict[str, Any] = field(default_factory=dict)
    file: str = ""
    reason: str = ""
    error: str | None = None


def catalog_files(cfg: Config) -> list[Path]:
    return [
        Path(p)
        for pattern in cfg.sources.catalog
        for p in sorted(glob.glob(str(cfg.path(pattern))))
    ]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "source"


def _origin(url: str) -> str:
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


def _same_site(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    ua, ub = urlsplit(a), urlsplit(b)
    host = lambda u: u.netloc.removeprefix("www.").lower()  # noqa: E731
    return host(ua) == host(ub) and ua.path.rstrip("/") == ub.path.rstrip("/")


def find_duplicate(specs: list[SourceSpec], site: str, feed_url: str | None) -> SourceSpec | None:
    for s in specs:
        if (feed_url and s.feed_url == feed_url) or _same_site(s.site, site):
            return s
    return None


def _user_prompt(cfg: Config, url: str, feed: Any, files: list[Path]) -> str:
    cats = all_categories(cfg)
    cat_lines = "\n".join(
        f"- {cid} ({p.category or 'global'}): {p.names.get('en') or cid}. {p.description.strip()[:160]}"
        for cid, p in cats.items()
    )
    heads = "\n".join(f"- {e.get('title', '').strip()}" for e in feed.entries[:SAMPLE])
    return (
        f"Site: {url}\nFeed title: {feed.feed.get('title', '')}\n"
        f"Feed language: {feed.feed.get('language', '')}\n\n"
        f"Catalog files: {', '.join(f.name for f in files)}\n\n"
        f"Categories:\n{cat_lines}\n\nLatest headlines:\n{heads}"
    )


def _clean(raw: dict, cfg: Config, files: list[Path], taken: set[str]) -> tuple[dict, str, str]:
    """Keep only valid values from the model reply; fall back to safe defaults."""
    cats = set(all_categories(cfg))
    route = raw.get("route", "auto")
    if isinstance(route, list):
        route = [r for r in route if r in cats] or "auto"
    elif route != "auto":
        route = route if route in cats else "auto"
    tier = raw.get("tier") if raw.get("tier") in (1, 2, 3) else 2
    country = raw.get("country")
    country = country.upper() if isinstance(country, str) and len(country) == 2 else None
    names = [f.name for f in files]
    file = raw.get("file") if raw.get("file") in names else ""
    base = _slug(str(raw.get("id") or raw.get("name") or ""))
    sid, n = base, 2
    while sid in taken:
        sid, n = f"{base}-{n}", n + 1
    entry = {
        "id": sid,
        "name": str(raw.get("name") or sid)[:80],
        "tier": tier,
        "paywall": bool(raw.get("paywall", False)),
        "lang": str(raw.get("lang") or "en")[:10],
        "country": country,
        "route": route,
    }
    return entry, file, str(raw.get("reason", ""))[:200]


def _default_file(files: list[Path], country: str | None) -> str:
    names = [f.name for f in files]
    by_country = {"BR": "br-news.yaml", "US": "us-news.yaml"}
    want = by_country.get(country or "", "europe.yaml" if country else "global.yaml")
    return want if want in names else (names[-1] if names else "sources.yaml")


async def propose(cfg: Config, url: str, fetcher: Fetcher, llm: LLM) -> Proposal:
    if not re.match(r"https?://", url):
        url = "https://" + url
    specs = load_catalog(cfg)
    dup = find_duplicate(specs, url, url)
    if dup:
        return Proposal(url, error=f"already in the catalog as '{dup.id}' ({dup.file})")
    probe = SourceSpec(id="new", name="new", type="rss", site=url, feed_url=url)
    check = await resolve_rss(fetcher, probe, datetime.now(UTC))
    if check.status != "ok" or not check.feed_url:
        return Proposal(url, error=f"{check.status}: {check.note or 'no usable feed'}")
    dup = find_duplicate(specs, url, check.feed_url)
    if dup:
        return Proposal(url, error=f"already in the catalog as '{dup.id}' ({dup.file})")
    resp = await fetcher.get(check.feed_url, retries=1)
    feed = parse_feed(resp.content, resp.headers.get("content-type", ""))
    files = catalog_files(cfg)
    taken = {s.id for s in specs}

    raw: dict = {
        "name": feed.feed.get("title") or urlsplit(url).netloc,
        "lang": feed.feed.get("language"),
    }
    reason = "no AI provider: defaults, edit before saving"
    if not isinstance(llm, NoLLM):
        c = await llm.complete(
            SYSTEM, _user_prompt(cfg, url, feed, files), json_schema={"type": "object"}
        )
        reply = parse_json(c.text)
        if isinstance(reply, dict):
            raw = reply
    entry, file, why = _clean(raw, cfg, files, taken)
    site = url if url != check.feed_url else _origin(url)
    entry = {
        "id": entry["id"],
        "name": entry["name"],
        "site": site,
        "type": "rss",
        "feed_url": check.feed_url,
        "status": "ok",
        **{k: entry[k] for k in ("tier", "paywall", "lang", "country", "route")},
        "checked_at": date.today().isoformat(),
    }
    if check.last_item:
        entry["last_item_at"] = check.last_item.isoformat()
    if entry["paywall"]:
        entry["note"] = "paywall flag suggested by AI; verify"
    if entry["country"] is None:
        del entry["country"]
    return Proposal(url, entry, file or _default_file(files, entry.get("country")), why or reason)


def append_entry(path: Path, entry: dict) -> None:
    """Append as text so the file's existing formatting and comments stay untouched."""
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if not yaml.safe_load(text):  # empty file or a literal `[]`: keep only the comments
        text = "".join(ln for ln in text.splitlines(keepends=True) if ln.lstrip().startswith("#"))
    if text and not text.endswith("\n"):
        text += "\n"
    block = yaml.safe_dump([entry], sort_keys=False, allow_unicode=True, width=120)
    path.write_text(text + block, encoding="utf-8")


def add_command(
    cfg: Config,
    urls: list[str],
    *,
    yes: bool = False,
    file: str | None = None,
    ask: Callable[[str], str] = input,
    say: Callable[[str], None] = print,
    fetcher: Fetcher | None = None,
    llm: LLM | None = None,
) -> int:
    if not urls:
        raise ValueError("give at least one site or feed URL")
    llm = llm or make_llm(cfg.ai.scoring)
    files = {f.name: f for f in catalog_files(cfg)}
    if file and file not in files:
        raise ValueError(f"unknown catalog file {file!r}; one of: {', '.join(files)}")

    async def go() -> list[Proposal]:
        if fetcher is not None:
            return [await propose(cfg, u, fetcher, llm) for u in urls]
        async with Fetcher(cfg.sources.user_agent, cfg.sources.rate_limit) as f:
            return [await propose(cfg, u, f, llm) for u in urls]

    added = failed = 0
    for p in asyncio.run(go()):
        if p.error:
            say(f"✗ {p.url}: {p.error}")
            failed += 1
            continue
        target = file or p.file
        say(f"\n{p.url} → sources/{target}  ({p.reason})")
        say(yaml.safe_dump([p.entry], sort_keys=False, allow_unicode=True, width=120).rstrip())
        if not yes and ask("add it? [y/N] ").strip().lower() not in ("y", "yes", "s", "sim"):
            say("skipped")
            continue
        SourceSpec.model_validate(p.entry)
        path = files.get(target) or cfg.path(cfg.sources.catalog[0]).parent / target
        append_entry(path, p.entry)
        say(f"added '{p.entry['id']}' to {path.name}")
        added += 1
    say(f"\n{added} added, {failed} failed")
    return 0 if not failed else 1
