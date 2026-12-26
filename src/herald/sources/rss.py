"""RSS/Atom feeds (any number of feed URLs per source).

options:
  feeds: extra feed URLs for the same source
  timezone: for dates without an offset (default: UTC)
  date_format: strptime format of a feed whose dates follow no standard, e.g. "%d.%m.%Y %H:%M"
  url_date: for a feed without dates, a regex whose first group is the date in the item's link,
    read with date_format
  allow_undated: keep items without a date as if they came out now
"""

from __future__ import annotations

import calendar
import re
from datetime import UTC, datetime, tzinfo
from zoneinfo import ZoneInfo

import feedparser

from ..models import Item
from ..text.charset import repair_feed
from .base import MIN_YEAR, Source, clean_text, day_end, day_only, parse_date, register

RAW_DATES = ("published", "updated", "dc_date")


def entry_date(entry: dict, naive_tz: tzinfo = UTC) -> datetime | None:
    """Entry timestamp in UTC. `naive_tz` applies to dates without an offset.

    The text of the date comes first: feedparser's own reading takes a date without an offset for
    UTC, and `2026/12/25` or `2026.12.25` for the first of the month."""
    for key in RAW_DATES:
        if entry.get(key) and (dt := parse_date(entry[key], naive_tz)):
            return dt
    for key in ("published_parsed", "updated_parsed", "created_parsed"):
        st = entry.get(key)
        if st and st.tm_year >= MIN_YEAR:
            return datetime.fromtimestamp(calendar.timegm(st), tz=UTC)
    return None


def item_date(entry: dict, options: dict) -> datetime | None:
    """`entry_date` with the source's date options. A date without a time of day stands for the
    whole day (`day_end`)."""
    tz = ZoneInfo(options["timezone"]) if options.get("timezone") else UTC
    raw = next((entry[k] for k in RAW_DATES if entry.get(k)), "")
    if pattern := options.get("url_date"):
        m = re.search(pattern, item_link(entry) or "")
        raw = m[1] if m else ""
    if fmt := options.get("date_format"):
        try:
            # "24th Dec" -> "24 Dec": strptime has no ordinals. .NET puts a narrow no-break space
            # before AM/PM
            text = " ".join(re.sub(r"(\d)(?:st|nd|rd|th)\b", r"\1", raw).split())
            dt = datetime.strptime(text, fmt)
        except ValueError:
            return None
        dt = dt if dt.tzinfo else dt.replace(tzinfo=tz)
    else:
        dt = entry_date(entry, tz)
    if dt is None:
        return None
    return day_end(dt) if raw and day_only(raw) else dt.astimezone(UTC)


def item_link(entry: dict) -> str | None:
    """The entry's link; the first one with an address when a later empty <link> hides it."""
    return entry.get("link") or next(
        (
            ln["href"]
            for ln in entry.get("links", [])
            if ln.get("href") and ln.get("rel", "alternate") == "alternate"
        ),
        None,
    )


_XML_ENCODING = re.compile(rb"""<\?xml[^>]{0,200}?encoding\s*=\s*["']([\w.:-]+)""", re.I)
_HTTP_CHARSET = re.compile(r"charset\s*=\s*[\"']?([\w.:-]+)", re.I)


def feed_charset(content: bytes, content_type: str = "") -> str | None:
    """The charset of a feed that mislabels itself; None when feedparser finds it alone.

    A single-byte code page decodes any bytes without an error, so a wrong label gives a feed of
    garbage and no failure. Text that is valid UTF-8 is UTF-8 whatever the declaration says
    (common in feeds that moved from windows-1256 or windows-1254). When it is not, and the XML
    names no charset or a false UTF-8, the HTTP header is the only place that has it."""
    declared = m[1].decode("ascii").lower() if (m := _XML_ENCODING.search(content[:300])) else ""
    try:
        content.decode("utf-8")
    except UnicodeDecodeError:
        header = m[1].lower() if (m := _HTTP_CHARSET.search(content_type)) else ""
        return header if declared in ("", "utf-8", "utf8") and header else None
    return "utf-8" if declared and not content.isascii() else None


def parse_feed(content: bytes, content_type: str = "") -> feedparser.FeedParserDict:
    """`content_type` is the response's header, for feeds that name their charset only there."""
    content = repair_feed(content)
    charset = feed_charset(content, content_type)
    headers = {"content-type": f"application/xml; charset={charset}"} if charset else None
    return feedparser.parse(content, response_headers=headers)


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
            items += self.parse(resp.content, since, resp.headers.get("content-type", ""))
        return items

    def parse(self, content: bytes, since: datetime, content_type: str = "") -> list[Item]:
        feed = parse_feed(content, content_type)
        if feed.bozo and not feed.entries:
            raise ValueError(f"unparseable feed: {feed.get('bozo_exception')}")
        out = []
        for e in feed.entries:
            link = item_link(e)
            title = e.get("title")
            published = item_date(e, self.spec.options)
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
