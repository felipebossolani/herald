"""Community and aggregator sources: Reddit (official API), Lobsters, GitHub, GDELT."""

from __future__ import annotations

import asyncio
import logging
import os
import re
from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin

import httpx
from selectolax.lexbor import LexborHTMLParser

from ..http import Fetcher, RobotsDisallowed
from ..models import Item
from .base import Source, clean_text, parse_date, register

log = logging.getLogger(__name__)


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
        cid, secret = os.environ.get("REDDIT_CLIENT_ID"), os.environ.get("REDDIT_CLIENT_SECRET")
        if not (cid and secret):  # optional: without them the run skips Reddit, one log line
            raise ValueError("missing configuration: REDDIT_CLIENT_ID/REDDIT_CLIENT_SECRET not set")
        resp = await self.fetcher.post(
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
    codes), keywords, max_records.

    GDELT asks for at most one request every 5 seconds, so every gdelt source in a run shares
    one request slot: requests are serialized and spaced INTERVAL_S apart (the robots.txt check
    is a request to the same host and takes its own turn), a 429 waits for its Retry-After
    before a bounded retry, and a source's BUDGET_S starts once it holds the slot (queueing
    behind the other gdelt sources does not count against it, but a source gives up after
    QUEUE_S without the slot, so the fetch stage stays bounded)."""

    type = "gdelt"
    API = "https://api.gdeltproject.org/api/v2/doc/doc"
    INTERVAL_S = 6.0
    TIMEOUT_S = 40.0  # GDELT is slow on broad queries
    ATTEMPTS = 3
    MAX_RETRY_AFTER_S = 20.0  # a longer Retry-After gives up instead of waiting
    # worst case INTERVAL_S + ATTEMPTS * TIMEOUT_S + (ATTEMPTS - 1) * MAX_RETRY_AFTER_S = 166 s
    BUDGET_S = 180.0
    QUEUE_S = 240.0
    fetch_timeout_s = None  # bounded by QUEUE_S + BUDGET_S instead
    _lock: asyncio.Lock | None = None
    _loop: asyncio.AbstractEventLoop | None = None
    _last = 0.0
    _robots_for: Fetcher | None = None  # the fetcher whose robots.txt check took its turn
    _sleep = staticmethod(asyncio.sleep)

    @staticmethod
    def _slot() -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        if GdeltSource._lock is None or GdeltSource._loop is not loop:
            GdeltSource._lock, GdeltSource._loop, GdeltSource._last = asyncio.Lock(), loop, 0.0
            GdeltSource._robots_for = None
        return GdeltSource._lock

    async def _robots_turn(self) -> None:
        """Fetch robots.txt as a paced request of its own, not milliseconds before the API call
        (two requests inside GDELT's 5-second limit). Later requests read the cached copy."""
        if not self.fetcher.respect_robots or GdeltSource._robots_for is self.fetcher:
            return
        GdeltSource._robots_for = self.fetcher
        allowed = await self.fetcher.allowed(self.API)
        GdeltSource._last = asyncio.get_running_loop().time()
        if not allowed:
            raise RobotsDisallowed(self.API)

    def _retry_delay(self, resp: httpx.Response, attempt: int) -> float:
        """Retry-After as seconds (decimals allowed) or an HTTP-date; else a linear backoff."""
        ra = resp.headers.get("Retry-After", "").strip()
        if re.fullmatch(r"\d+(\.\d+)?", ra):
            return float(ra)
        try:
            when = parsedate_to_datetime(ra)
        except (TypeError, ValueError):
            return self.INTERVAL_S * attempt
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        return max(0.0, (when - datetime.now(UTC)).total_seconds())

    async def _paced_get(self, params: dict) -> httpx.Response:
        lock = self._slot()
        try:
            async with asyncio.timeout(self.QUEUE_S):
                await lock.acquire()
        except TimeoutError:
            raise TimeoutError(
                f"gave up after {self.QUEUE_S:.0f}s waiting for the shared GDELT request slot"
            ) from None
        try:
            await self._robots_turn()
            return await self._attempts(params)
        finally:
            lock.release()

    async def _attempts(self, params: dict) -> httpx.Response:
        loop = asyncio.get_running_loop()
        attempt, last, delay = 0, "none", 0.0
        try:
            async with asyncio.timeout(self.BUDGET_S):
                while True:
                    wait = max(delay, GdeltSource._last + self.INTERVAL_S - loop.time())
                    if wait > 0:
                        await self._sleep(wait)
                    attempt += 1
                    try:
                        return await self.fetcher.get(
                            self.API, params=params, retries=0, timeout=self.TIMEOUT_S
                        )
                    except httpx.HTTPStatusError as e:
                        last = f"HTTP {e.response.status_code}"
                        delay = self._retry_delay(e.response, attempt)
                        if (
                            e.response.status_code != 429
                            or attempt >= self.ATTEMPTS
                            or delay > self.MAX_RETRY_AFTER_S
                        ):
                            raise
                    except httpx.TimeoutException as e:
                        last = type(e).__name__
                        if attempt >= self.ATTEMPTS:
                            raise
                        delay = 0.0
                    finally:
                        GdeltSource._last = loop.time()
                    log.info("gdelt %s: %s, retry in %.0fs", self.spec.id, last, delay)
        except TimeoutError:
            raise TimeoutError(
                f"GDELT budget of {self.BUDGET_S:.0f}s ran out during attempt {attempt}"
                f" (last error: {last})"
            ) from None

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
        resp = await self._paced_get(params)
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
