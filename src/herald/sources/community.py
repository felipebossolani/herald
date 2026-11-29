"""Community and aggregator sources: Reddit (official API), Lobsters, GitHub, GDELT."""

from __future__ import annotations

import asyncio
import os
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import urljoin

import httpx
from selectolax.lexbor import LexborHTMLParser

from ..config import require
from ..models import Item
from .base import Source, clean_text, parse_date, register


@register
class RedditSource(Source):
    """Top posts of a subreddit via Reddit's OAuth API (application-only).

    www.reddit.com disallows crawling in robots.txt, so Herald only uses the official API.
    Needs REDDIT_CLIENT_ID and REDDIT_CLIENT_SECRET (a free "script" app). options:
    subreddit, min_score, limit.
    """

    type = "reddit"
    _token: str | None = None

    async def _auth(self) -> str:
        if RedditSource._token:
            return RedditSource._token
        cid = require(os.environ.get("REDDIT_CLIENT_ID"), "REDDIT_CLIENT_ID")
        secret = require(os.environ.get("REDDIT_CLIENT_SECRET"), "REDDIT_CLIENT_SECRET")
        resp = await self.fetcher.client.post(
            "https://www.reddit.com/api/v1/access_token",
            data={"grant_type": "client_credentials"},
            auth=httpx.BasicAuth(cid, secret),
        )
        resp.raise_for_status()
        RedditSource._token = resp.json()["access_token"]
        return RedditSource._token

    async def fetch(self, since: datetime) -> list[Item]:
        token = await self._auth()
        sub = self.spec.options["subreddit"]
        data = await self.fetcher.get_json(
            f"https://oauth.reddit.com/r/{sub}/top",
            params={"t": "day", "limit": int(self.spec.options.get("limit", 50))},
            headers={"Authorization": f"Bearer {token}"},
            check_robots=False,  # official API; robots.txt governs crawling of www pages
        )
        return self.parse(data, since)

    def parse(self, data: dict, since: datetime) -> list[Item]:
        min_score = int(self.spec.options.get("min_score", 50))
        out = []
        for child in data.get("data", {}).get("children", []):
            p = child.get("data", {})
            published = parse_date(p.get("created_utc"))
            if published is None or published < since or p.get("score", 0) < min_score:
                continue
            if p.get("stickied") or p.get("over_18"):
                continue
            permalink = "https://www.reddit.com" + p.get("permalink", "")
            external = p.get("url_overridden_by_dest") or ""
            url = (
                external
                if external.startswith("http") and "reddit.com" not in external
                else permalink
            )
            out.append(
                self.item(
                    title=p.get("title", ""),
                    url=url,
                    published_at=published,
                    author=p.get("author"),
                    lede=clean_text(p.get("selftext"), 800),
                    meta={
                        "points": p.get("score", 0),
                        "comments": p.get("num_comments", 0),
                        "discussion_url": permalink,
                        "full_text": url != permalink,
                    },
                )
            )
        return out


@register
class LobstersSource(Source):
    """Lobsters hottest stories (JSON). Note: lobste.rs robots.txt disallows generic agents;
    the shared fetcher honors that, so this source reports 'blocked' unless that changes."""

    type = "lobsters"

    async def fetch(self, since: datetime) -> list[Item]:
        data = await self.fetcher.get_json("https://lobste.rs/hottest.json")
        return self.parse(data, since)

    def parse(self, data: list[dict], since: datetime) -> list[Item]:
        min_score = int(self.spec.options.get("min_score", 10))
        out = []
        for s in data:
            published = parse_date(s.get("created_at"))
            if published is None or published < since or s.get("score", 0) < min_score:
                continue
            out.append(
                self.item(
                    title=s["title"],
                    url=s.get("url") or s["short_id_url"],
                    published_at=published,
                    lede=clean_text(s.get("description"), 600),
                    meta={
                        "points": s.get("score"),
                        "comments": s.get("comment_count"),
                        "discussion_url": s.get("comments_url"),
                        "tags": s.get("tags", []),
                    },
                )
            )
        return out


@register
class GitHubTrending(Source):
    """github.com/trending (daily). options: languages: ["", "python", ...], min_stars_today."""

    type = "github_trending"

    async def fetch(self, since: datetime) -> list[Item]:
        items: list[Item] = []
        for lang in self.spec.options.get("languages", [""]):
            url = "https://github.com/trending" + (f"/{lang}" if lang else "")
            resp = await self.fetcher.get(url, params={"since": "daily"})
            items += self.parse(resp.text)
        return items

    def parse(self, html: str) -> list[Item]:
        min_today = int(self.spec.options.get("min_stars_today", 100))
        now = datetime.now(UTC)
        out = []
        for row in LexborHTMLParser(html).css("article.Box-row"):
            link = row.css_first("h2 a")
            if not link:
                continue
            repo = re.sub(r"\s+", "", link.text())
            desc = row.css_first("p")
            today = row.css_first("span.d-inline-block.float-sm-right")
            stars_today = int(re.sub(r"\D", "", today.text()) or 0) if today else 0
            if stars_today < min_today:
                continue
            out.append(
                self.item(
                    title=f"{repo}: {clean_text(desc.text()) if desc else 'trending repository'}"[
                        :200
                    ],
                    url=urljoin("https://github.com", link.attributes.get("href", "")),
                    published_at=now - timedelta(hours=1),
                    lede=clean_text(desc.text()) if desc else "",
                    meta={"points": stars_today, "full_text": False, "synthetic_date": True},
                )
            )
        return out


@register
class GitHubReleases(Source):
    """Releases of selected repositories. options: repos: ["owner/name", ...].
    GITHUB_TOKEN raises the API rate limit (optional)."""

    type = "github_releases"

    async def fetch(self, since: datetime) -> list[Item]:
        headers = {"Accept": "application/vnd.github+json"}
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        items: list[Item] = []
        for repo in self.spec.options.get("repos", []):
            data = await self.fetcher.get_json(
                f"https://api.github.com/repos/{repo}/releases",
                params={"per_page": 5},
                headers=headers,
            )
            items += self.parse(repo, data, since)
        return items

    def parse(self, repo: str, data: list[dict], since: datetime) -> list[Item]:
        out = []
        for r in data:
            published = parse_date(r.get("published_at"))
            if r.get("draft") or published is None or published < since:
                continue
            if r.get("prerelease") and not self.spec.options.get("prereleases"):
                continue
            name = r.get("name") or r.get("tag_name")
            out.append(
                self.item(
                    title=f"{repo} {name}",
                    url=r["html_url"],
                    published_at=published,
                    lede=clean_text(r.get("body"), 800),
                    meta={"full_text": False},
                )
            )
        return out


@register
class GdeltSource(Source):
    """GDELT DOC 2.0 article search. options: sourcecountry, themes (exact GDELT theme
    codes), keywords, max_records. GDELT allows one request every 5 seconds."""

    type = "gdelt"
    API = "https://api.gdeltproject.org/api/v2/doc/doc"
    INTERVAL_S = 6
    _lock: asyncio.Lock | None = None
    _last = 0.0

    async def _paced_get(self, params: dict) -> httpx.Response:
        """All GDELT sources share one request slot every INTERVAL_S seconds."""
        if GdeltSource._lock is None:
            GdeltSource._lock = asyncio.Lock()
        async with GdeltSource._lock:
            wait = GdeltSource._last + self.INTERVAL_S - asyncio.get_running_loop().time()
            if wait > 0:
                await asyncio.sleep(wait)
            try:
                return await self.fetcher.get(self.API, params=params, retries=0)
            finally:
                GdeltSource._last = asyncio.get_running_loop().time()

    async def fetch(self, since: datetime) -> list[Item]:
        o = self.spec.options
        terms = [f"theme:{t}" for t in o.get("themes", [])] + [
            f'"{k}"' for k in o.get("keywords", [])
        ]
        query = f"sourcecountry:{o['sourcecountry']}"
        if terms:
            query += " (" + " OR ".join(terms) + ")" if len(terms) > 1 else f" {terms[0]}"
        hours = max(1, int((datetime.now(UTC) - since).total_seconds() // 3600))
        params = {
            "query": query,
            "mode": "ArtList",
            "format": "json",
            "sort": "DateDesc",
            "maxrecords": int(o.get("max_records", 75)),
            "timespan": f"{min(hours, 72)}h",
        }
        for attempt in range(3):
            try:
                resp = await self._paced_get(params)
                break
            except httpx.HTTPStatusError as e:
                if e.response.status_code != 429 or attempt == 2:
                    raise
                await asyncio.sleep(self.INTERVAL_S * (attempt + 1))
        text = resp.text.strip()
        return self.parse(resp.json() if text.startswith("{") else {}, since)

    def parse(self, data: dict, since: datetime) -> list[Item]:
        out = []
        for a in data.get("articles", []):
            published = None
            if a.get("seendate"):
                published = datetime.strptime(a["seendate"], "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
            if published is None or published < since:
                continue
            it = self.item(
                title=a.get("title", ""),
                url=a["url"],
                published_at=published,
                lang="pt-BR" if a.get("language") == "Portuguese" else self.spec.lang,
                meta={"outlet": a.get("domain"), "full_text": False},
            )
            if a.get("domain"):
                it.source_name = f"{a['domain']} (GDELT)"
            out.append(it)
        return out
