"""Polite HTTP: descriptive User-Agent, robots.txt, per-host rate limits, retries."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import random
import re
import time
from collections import defaultdict
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

import httpx

from .config import RateLimit
from .text.charset import page_charset

log = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}

_SECRET_QS = re.compile(
    r"([?&](?:api_key|apikey|key|token|access_token|secret|sig)=)[^&\s'\"]+", re.I
)
_BOT_PATH = re.compile(r"/bot[^/\s]+/")


def redact(text: str) -> str:
    """Remove API keys and bot tokens from URLs embedded in error messages."""
    return _BOT_PATH.sub("/bot***/", _SECRET_QS.sub(r"\1***", text))


def safe_for_token(url: str) -> bool:
    """True when a bearer token may be sent to `url`: https anywhere, plain http only to
    localhost, loopback, private or link-local addresses, `.local` / `.internal` names and
    single-label hosts (Docker service names), never in cleartext over the internet."""
    parts = urlsplit(url)
    host = parts.hostname or ""
    if parts.scheme == "https":
        return bool(host)
    if parts.scheme != "http" or not host:
        return False
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return "." not in host
    return ip.is_private or ip.is_loopback or ip.is_link_local


class RobotsDisallowed(Exception):
    pass


class Fetcher:
    """Polite HTTP client for source plugins (calendars and notifiers get their own instance).

    At most `limits.max_concurrency` requests are in flight, and the connection pool has the
    same size, so a request never waits in httpx's pool and fails with `PoolTimeout`.
    """

    def __init__(
        self,
        user_agent: str,
        limits: RateLimit | None = None,
        client: httpx.AsyncClient | None = None,
        respect_robots: bool = True,
    ) -> None:
        self.user_agent = user_agent
        self.limits = limits or RateLimit()
        self.respect_robots = respect_robots
        self.client = client or httpx.AsyncClient(
            timeout=self.limits.timeout_s,
            limits=httpx.Limits(
                max_connections=self.limits.max_concurrency,
                max_keepalive_connections=min(20, self.limits.max_concurrency),
            ),
            follow_redirects=True,
            # no Accept-Language: some sites redirect it to stale localized editions
            headers={"User-Agent": user_agent},
            default_encoding=page_charset,
        )
        self._sems: dict[str, asyncio.Semaphore] = defaultdict(
            lambda: asyncio.Semaphore(self.limits.per_host_concurrency)
        )
        self._last: dict[str, float] = defaultdict(float)
        self._host_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._robots: dict[str, RobotFileParser | None] = {}
        self._slots = asyncio.Semaphore(self.limits.max_concurrency)

    async def _send(self, url: str, method: str = "GET", **kw) -> httpx.Response:
        """One request holding a connection slot, so the pool is never oversubscribed."""
        async with self._slots:
            return await self.client.request(method, url, **kw)

    async def post(self, url: str, **kw) -> httpx.Response:
        """POST to an official API endpoint (no robots.txt check, no retries), in a slot."""
        return await self._send(url, "POST", **kw)

    async def __aenter__(self) -> Fetcher:
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.client.aclose()

    async def allowed(self, url: str) -> bool:
        if not self.respect_robots:
            return True
        parts = urlsplit(url)
        origin = f"{parts.scheme}://{parts.netloc}"
        if origin not in self._robots:
            parser: RobotFileParser | None = RobotFileParser()
            try:
                resp = await self._send(f"{origin}/robots.txt", timeout=10)
                if resp.status_code >= 400:
                    parser = None  # no robots.txt: everything allowed
                else:
                    parser.parse(resp.text.splitlines())
            except httpx.HTTPError:
                parser = None
            self._robots[origin] = parser
        parser = self._robots[origin]
        return parser is None or parser.can_fetch(self.user_agent, url)

    async def _pace(self, host: str) -> None:
        async with self._host_locks[host]:
            wait = self._last[host] + self.limits.per_host_interval_s - time.monotonic()
            if wait > 0:
                await asyncio.sleep(wait)
            self._last[host] = time.monotonic()

    async def get(
        self,
        url: str,
        *,
        params: dict | None = None,
        headers: dict | None = None,
        retries: int = 2,
        check_robots: bool = True,
        timeout: float | None = None,
    ) -> httpx.Response:
        """GET with robots.txt check, per-host pacing and retries on 429/5xx."""
        if check_robots and not await self.allowed(url):
            raise RobotsDisallowed(url)
        host = urlsplit(url).netloc
        hdrs = dict(headers or {})
        attempt = 0
        while True:
            async with self._sems[host]:
                await self._pace(host)
                try:
                    resp = await self._get_following(url, params, hdrs, check_robots, timeout)
                except (httpx.TransportError, httpx.TimeoutException):
                    if attempt >= retries:
                        raise
                    resp = None
            if resp is not None and resp.status_code not in RETRY_STATUS:
                break
            if attempt >= retries:
                assert resp is not None
                break
            attempt += 1
            delay = 2**attempt + random.random()
            if resp is not None and (ra := resp.headers.get("Retry-After", "")).isdigit():
                delay = min(int(ra), 60)
            log.debug("retry %s in %.1fs", url, delay)
            await asyncio.sleep(delay)
        resp.raise_for_status()
        return resp

    async def _get_following(
        self,
        url: str,
        params: dict | None,
        headers: dict,
        check_robots: bool,
        timeout: float | None = None,
    ) -> httpx.Response:
        """Follow redirects by hand so every hop is checked against its own robots.txt."""
        kw = {"timeout": timeout} if timeout else {}
        resp = await self._send(url, params=params, headers=headers, follow_redirects=False, **kw)
        for _ in range(5):
            if not resp.is_redirect:
                return resp
            nxt = (
                str(resp.next_request.url)
                if resp.next_request
                else urljoin(str(resp.url), resp.headers.get("location", ""))
            )
            if check_robots and not await self.allowed(nxt):
                raise RobotsDisallowed(nxt)
            resp = await self._send(nxt, headers=headers, follow_redirects=False, **kw)
        return resp

    async def get_json(self, url: str, **kw) -> dict | list:
        return (await self.get(url, **kw)).json()
