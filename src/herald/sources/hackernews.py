"""Hacker News stories via the public Algolia search API."""

from __future__ import annotations

from datetime import datetime

from ..models import Item
from .base import Source, clean_text, parse_date, register

API = "https://hn.algolia.com/api/v1/search_by_date"


@register
class HackerNewsSource(Source):
    type = "hackernews"

    async def fetch(self, since: datetime) -> list[Item]:
        min_points = int(self.spec.options.get("min_points", 100))
        params = {
            "tags": "story",
            "numericFilters": f"created_at_i>{int(since.timestamp())},points>={min_points}",
            "hitsPerPage": int(self.spec.options.get("limit", 100)),
        }
        data = await self.fetcher.get_json(API, params=params)
        return self.parse(data)

    def parse(self, data: dict) -> list[Item]:
        out = []
        for h in data.get("hits", []):
            hn_url = f"https://news.ycombinator.com/item?id={h['objectID']}"
            published = parse_date(h.get("created_at")) or parse_date(h.get("created_at_i"))
            if not h.get("title") or published is None:
                continue
            out.append(
                self.item(
                    title=h["title"],
                    url=h.get("url") or hn_url,
                    published_at=published,
                    author=h.get("author"),
                    lede=clean_text(h.get("story_text"), 1000),
                    meta={
                        "points": h.get("points", 0),
                        "comments": h.get("num_comments", 0),
                        "discussion_url": hn_url,
                    },
                )
            )
        return out
