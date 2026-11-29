"""Google News query feeds, per locale. Headline + outlet only (no article fetch)."""

from __future__ import annotations

from datetime import datetime

from ..models import Item
from .base import Source, register
from .rss import entry_date, parse_feed

BASE = "https://news.google.com/rss/search"


@register
class GoogleNewsSource(Source):
    """options: queries: [..], hl: pt-BR, gl: BR, ceid: BR:pt-419, when: 1d"""

    type = "google_news"

    async def fetch(self, since: datetime) -> list[Item]:
        o = self.spec.options
        hl, gl = o.get("hl", "en-US"), o.get("gl", "US")
        ceid = o.get("ceid", f"{gl}:{hl.split('-')[0]}")
        when = o.get("when", "1d")
        items: list[Item] = []
        for q in o.get("queries", []):
            resp = await self.fetcher.get(
                BASE, params={"q": f"{q} when:{when}", "hl": hl, "gl": gl, "ceid": ceid}
            )
            items += self.parse(resp.content, since, q)
        return items

    def parse(self, content: bytes, since: datetime, query: str = "") -> list[Item]:
        out = []
        for e in parse_feed(content).entries:
            published = entry_date(e)
            if not e.get("link") or published is None or published < since:
                continue
            outlet = (e.get("source") or {}).get("title", "")
            title = e.get("title", "")
            if outlet and title.endswith(f" - {outlet}"):
                title = title[: -len(outlet) - 3]
            it = self.item(
                title=title,
                url=e["link"],
                published_at=published,
                lede="",
                meta={
                    "outlet": outlet,
                    "outlet_url": (e.get("source") or {}).get("href"),
                    "query": query,
                    "full_text": False,
                },
            )
            if outlet:
                it.source_name = f"{outlet} (Google News)"
            out.append(it)
        return out
