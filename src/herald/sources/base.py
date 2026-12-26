"""Source plugin protocol, registry and shared helpers."""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime, timedelta, tzinfo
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
    r"((?:\[(?:…|\.\.\.)\]\s*)?(?:"  # WordPress signs each feed item in the site's language
    r"The post .{1,300}? (?:appeared first|first appeared) on"
    r"|O post .{1,300}? apareceu primeiro em"
    r"|L.article .{1,300}? est apparu en premier sur"
    r"|ظهرت المقالة .{1,300}? أولاً على"
    r"|הפוסט .{1,300}? הופיע לראשונה ב"
    r") ?.{0,120}?\.?\s*$"
    r"|(Continue|Read more|Leia mais|Saiba mais)\W*$"
    r"|\[(…|\.\.\.)\]\s*$)",
    re.I,
)


MAX_WORD = 40  # characters given up to end a cut text at a word boundary


def clean_text(text: str | None, limit: int | None = None) -> str:
    """Strip HTML tags/entities and collapse whitespace."""
    if not text:
        return ""
    text = _WS.sub(" ", _TAGS.sub(" ", html.unescape(text))).strip()
    text = _BOILERPLATE.sub("", text).strip()
    if limit and len(text) > limit:
        text = text[: limit - 1]
        # back to the last space, unless it is far: Chinese, Japanese and Thai have few or none
        space = text.rfind(" ")
        text = (text[:space] if limit - space < MAX_WORD else text) + "…"
    return text


# Portuguese, the Indonesian ones that differ from both, then the French ones
_MONTHS = dict(
    zip(
        "jan fev mar abr mai jun jul ago set out nov dez mei agu okt des".split(),
        "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec May Aug Oct Dec".split(),
        strict=True,
    )
) | {"fév": "Feb", "avr": "Apr", "juin": "Jun", "juil": "Jul", "aoû": "Aug", "déc": "Dec"}  # French
_MONTH = re.compile(rf"\b({'|'.join(_MONTHS)})[a-zç]*\b\.?", re.I)


def english_months(text: str) -> str:
    """A date with its Portuguese, Indonesian or French month name in English:
    `22 de dezembro de 2026` and `22 déc. 2026` -> `22 Dec 2026`."""
    text = re.sub(r"\bde\s+", "", text, flags=re.I)
    return _MONTH.sub(lambda m: _MONTHS[m[1].lower()], text)


_CLOCK = re.compile(r"\d:\d\d")
_MIDNIGHT = re.compile(r"(?<![\d:+-])00:00(?::00(?:\.0+)?)?(?![\d:])")  # not a +00:00 offset


def day_only(raw: str) -> bool:
    """The date names a day, not a moment: no time of day, or the 00:00 sites fill in."""
    return not _CLOCK.search(raw) or bool(_MIDNIGHT.search(raw))


def day_end(midnight: datetime) -> datetime:
    """When a story dated only by day may have come out at the latest: the end of that day, or
    now. Kept at midnight, one posted after the daily run would already be out of the next
    run's window and never be seen."""
    end = midnight + timedelta(days=1) - timedelta(seconds=1)
    return min(end.astimezone(UTC), max(datetime.now(UTC), midnight.astimezone(UTC)))


MIN_YEAR = 1900  # an earlier year is another calendar (Hijri 1448), not a date Herald can read
# Arabic-Indic and Persian digits, in dates that parsers expect in ASCII
ASCII_DIGITS = {ord(c): str(i % 10) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹")}


# Year first: ISO 8601 and the East Asian forms, `2026/12/25 9:00`, `2026.12.25`, `2026年12月25日`
_YEAR_FIRST = re.compile(
    r"\s*(\d{4})\s*[-./年]\s*(\d{1,2})\s*[-./月]\s*(\d{1,2})日?"
    r"(?:[T\s]+(\d{1,2}:\d\d(?::\d\d)?)(?:\.\d+)?\s*(Z|GMT|UTC|[+-]\d\d(?::?\d\d)?)?)?\s*"
)
# `+07:00`, `+07` and `GMT+7` for +0700: the RFC 822 parser drops the first and reads the others as
# seven minutes or as nothing
_OFFSET = re.compile(r"(?<=\d)\s+(?:GMT|UTC)?([+-])(\d{1,2})(?::(\d\d))?\s*$")
_ZONES = {"JST": "+0900", "KST": "+0900", "HKT": "+0800", "SGT": "+0800", "WIB": "+0700"}
_ZONE = re.compile(rf"\b({'|'.join(_ZONES)})\s*$")


def _year_first(value: str) -> datetime | None:
    m = _YEAR_FIRST.fullmatch(value)
    if not m:
        return None
    y, mon, d, clock, tz = m.groups()
    text = f"{y}-{mon:0>2}-{d:0>2}T{(clock or '0:00').rjust(5 if len(clock or '') < 6 else 8, '0')}"
    return datetime.fromisoformat(text + ("+00:00" if tz in ("Z", "GMT", "UTC") else tz or ""))


def parse_date(value: str | int | float | None, default_tz: tzinfo = UTC) -> datetime | None:
    """Parse RFC 822 (English, Portuguese, Indonesian or French month names), ISO 8601, a
    year-first date or a unix timestamp into an aware UTC datetime. Naive values are interpreted in
    `default_tz`. None for a year of another calendar."""
    if value is None or value == "":
        return None
    if isinstance(value, int | float):
        return datetime.fromtimestamp(value, tz=UTC)
    value = value.translate(ASCII_DIGITS)
    value = _OFFSET.sub(lambda m: f" {m[1]}{m[2]:0>2}{m[3] or '00'}", value)
    value = _ZONE.sub(lambda m: _ZONES[m[1]], value)
    try:
        dt = _year_first(value) or parsedate_to_datetime(english_months(value))
    except (TypeError, ValueError):
        try:
            dt = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if dt.year < MIN_YEAR:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=default_tz)
    return dt.astimezone(UTC)
