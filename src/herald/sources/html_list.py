"""Generic HTML list scraper for official sites without feeds (CSS selectors in YAML).

options:
  list_url: page with the list (default: spec.site)
  item: CSS selector for each entry
  title: selector inside the entry (default: the link text)
  link: selector for the <a> (default: "a")
  date: selector for the date text (optional)
  date_format: strptime format, e.g. "%d/%m/%Y" (optional; ISO 8601 and RFC 822 are tried)
  date_attr: attribute holding the date instead of text, e.g. "datetime"
  summary: selector for a short description (optional)
  max_items: default 30
Entries without a parseable date get the fetch time and rely on history dedup.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from urllib.parse import urljoin
from zoneinfo import ZoneInfo

from selectolax.lexbor import LexborHTMLParser

from ..models import Item
from .base import Source, clean_text, day_end, day_only, english_months, parse_date, register

BRT = ZoneInfo("America/Sao_Paulo")


MONTH_FORMATS = ("%b %d, %Y", "%B %d, %Y", "%d %b %Y", "%d %B %Y")


def parse_any_date(text: str, fmt: str | None) -> datetime | None:
    """Parse with `fmt` (on the whole text, then on its numeric part), else ISO/RFC 822,
    else month-name formats such as "Nov 20, 2026" or "20 de novembro de 2026". Naive values
    are BRT; a date without a time of day stands for the whole day (`day_end`)."""
    text = " ".join(text.split())
    candidates = [text]
    if m := re.search(r"\d[\d/.\-: hT]*\d", text):
        candidates.append(m.group(0).strip())
    if (named := english_months(text)) != text:
        candidates.append(named)
    for fmt_ in ([fmt] if fmt else []) + list(MONTH_FORMATS):
        for value in candidates:
            try:
                dt = datetime.strptime(value, fmt_).replace(tzinfo=BRT)
            except ValueError:
                continue
            return day_end(dt) if day_only(value) else dt.astimezone(UTC)
    dt = parse_date(text, BRT) if not fmt else None
    return day_end(dt) if dt and day_only(text) else dt


@register
class HtmlListSource(Source):
    type = "html_list"

    async def fetch(self, since: datetime) -> list[Item]:
        url = self.spec.options.get("list_url") or self.spec.site
        resp = await self.fetcher.get(url)
        return self.parse(resp.text, str(resp.url), since)

    def parse(self, html: str, base_url: str, since: datetime) -> list[Item]:
        o = self.spec.options
        tree = LexborHTMLParser(html)
        now = datetime.now(UTC)
        out = []
        for node in tree.css(o["item"])[: int(o.get("max_items", 30))]:
            link = node if node.tag == "a" else node.css_first(o.get("link", "a"))
            if link is None or not link.attributes.get("href"):
                continue
            title_node = node.css_first(o["title"]) if o.get("title") else link
            title = clean_text(title_node.text() if title_node else "")
            if not title:
                continue
            published = None
            if o.get("date"):
                dn = node.css_first(o["date"])
                if dn is not None:
                    raw = dn.attributes.get(o["date_attr"]) if o.get("date_attr") else dn.text()
                    published = parse_any_date(raw or "", o.get("date_format"))
            if published is not None and published < since:
                continue
            summary = ""
            if o.get("summary") and (sn := node.css_first(o["summary"])) is not None:
                summary = clean_text(sn.text(), 600)
            out.append(
                self.item(
                    title=title,
                    url=urljoin(base_url, link.attributes["href"]),
                    published_at=published or now,
                    lede=summary,
                    meta={
                        "full_text": self.spec.full_text,
                        "undated": published is None,
                        "synthetic_date": published is None,
                    },
                )
            )
        return out
