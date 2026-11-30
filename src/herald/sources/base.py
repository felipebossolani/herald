"""Source plugin protocol, registry and shared helpers."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime, tzinfo
from email.utils import parsedate_to_datetime
from typing import ClassVar

from ..catalog import SourceSpec
from ..config import Watchlists
from ..http import Fetcher
from ..models import Item


class Source:
    """Base class for plugins. Subclasses set `type` and implement `fetch`."""

    type: ClassVar[str]
    # wall-clock budget the fetch stage gives one source; None lets the plugin bound itself
    fetch_timeout_s: ClassVar[float | None] = 120

    def __init__(
        self, spec: SourceSpec, fetcher: Fetcher, watchlists: Watchlists | None = None
    ) -> None:
        self.spec = spec
        self.fetcher = fetcher
        self.watchlists = watchlists or Watchlists()

    async def fetch(self, since: datetime) -> list[Item]:
        raise NotImplementedError

    def item(self, *, title: str, url: str, published_at: datetime, **kw) -> Item:
        """Build an Item pre-filled with the spec's metadata."""
        return Item(
            source_id=self.spec.id,
            source_name=self.spec.name,
            source_type=self.type,
            title=clean_text(title),
            url=url,
            published_at=published_at,
            lang=kw.pop("lang", None) or self.spec.lang,
            tier=self.spec.tier,
            paywall=self.spec.paywall,
            spectrum=self.spec.spectrum,
            **kw,
        )


SOURCES: dict[str, type[Source]] = {}


def register(cls: type[Source]) -> type[Source]:
    SOURCES[cls.type] = cls
    return cls


_TAGS = re.compile(r"<[^>]+>")
_WS = re.compile(r"\s+")
_BOILERPLATE = re.compile(
    r"(The post .{1,300}? appeared first on .{1,120}?\.?\s*$"
    r"|O post .{1,300}? apareceu primeiro em .{1,120}?\.?\s*$"
    r"|(Continue|Read more|Leia mais|Saiba mais)\W*$"
    r"|\[(…|\.\.\.)\]\s*$)",
    re.I,
)


def clean_text(text: str | None, limit: int | None = None) -> str:
    """Strip HTML tags/entities and collapse whitespace."""
    if not text:
        return ""
    text = _WS.sub(" ", _TAGS.sub(" ", html.unescape(text))).strip()
    text = _BOILERPLATE.sub("", text).strip()
    if limit and len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0] + "…"
    return text


def parse_date(value: str | int | float | None, default_tz: tzinfo = UTC) -> datetime | None:
    """Parse RFC 822, ISO 8601 or a unix timestamp into an aware UTC datetime.
    Naive values are interpreted in `default_tz`."""
    if value is None or value == "":
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, tz=UTC)
    try:
        dt = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=default_tz)
    return dt.astimezone(UTC)
