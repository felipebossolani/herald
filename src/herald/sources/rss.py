"""RSS/Atom feeds (any number of feed URLs per source)."""

from __future__ import annotations

import calendar
from datetime import UTC, datetime, tzinfo
from zoneinfo import ZoneInfo

import feedparser

from ..models import Item
from .base import Source, clean_text, parse_date, register


def entry_date(entry: dict, naive_tz: tzinfo = UTC) -> datetime | None:
    """Entry timestamp in UTC. `naive_tz` applies to raw dates without an offset
    (feedparser's *_parsed values are already UTC)."""
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        st = entry.get(key)
        if st:
            return datetime.fromtimestamp(calendar.timegm(st), tz=UTC)
    for key in ("published", "updated", "dc_date"):
        if entry.get(key):
            return parse_date(entry[key], naive_tz)
    return None


def parse_feed(content: bytes) -> feedparser.FeedParserDict:
    return feedparser.parse(content)


@register
class RSSSource(Source):
    type = "rss"

    def feed_urls(self) -> list[str]:
        urls = [self.spec.feed_url] if self.spec.feed_url else []
        urls += self.spec.options.get("feeds", [])
        return urls

    async def fetch(self, since: datetime) -> list[Item]:
        items: list[Item] = []
        for url in self.feed_urls():
            resp = await self.fetcher.get(url)
            items += self.parse(resp.content, since)
        return items

    def parse(self, content: bytes, since: datetime) -> list[Item]:
        feed = parse_feed(content)
        if feed.bozo and not feed.entries:
            raise ValueError(f"unparseable feed: {feed.get('bozo_exception')}")
        naive_tz = (
            ZoneInfo(self.spec.options["timezone"]) if self.spec.options.get("timezone") else UTC
        )
        out = []
        for e in feed.entries:
            link = e.get("link")
            title = e.get("title")
            published = entry_date(e, naive_tz)
            synthetic = False
            if published is None and self.spec.options.get("allow_undated"):
                published, synthetic = datetime.now(UTC), True  # e.g. RSS 1.0 without dc:date
            if not link or not title or published is None or published < since:
                continue
            summary = e.get("summary") or ""
            if not summary and e.get("content"):
                summary = e["content"][0].get("value", "")
            full = ""
            if e.get("content") and not self.spec.paywall:
                full = clean_text(e["content"][0].get("value", ""))
            out.append(
                self.item(
                    title=title,
                    url=link,
                    published_at=published,
                    author=clean_text(e.get("author")) or None,
                    lede=clean_text(summary, 1000),
                    text=full if len(full) > 1500 else None,
                    meta={
                        "full_text": self.spec.full_text,
                        "synthetic_date": synthetic,
                        "tags": [t.get("term") for t in e.get("tags", []) if t.get("term")][:8],
                    },
                )
            )
        return out
