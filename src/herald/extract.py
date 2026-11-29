"""Full-text extraction for non-paywalled articles."""

from __future__ import annotations

import asyncio
import logging

import trafilatura

from .http import Fetcher
from .models import Item

log = logging.getLogger(__name__)


async def extract_text(fetcher: Fetcher, url: str, max_chars: int = 12000) -> str | None:
    try:
        resp = await fetcher.get(url, retries=1)
    except Exception as e:  # network, robots, HTTP errors: just no full text
        log.debug("extract %s failed: %s", url, e)
        return None
    text = await asyncio.to_thread(
        trafilatura.extract, resp.text, url=url, include_comments=False, favor_precision=True
    )
    return text[:max_chars] if text else None


async def fill_text(fetcher: Fetcher, items: list[Item], concurrency: int = 8) -> None:
    """Fetch full text for items that allow it. Paywalled items are never fetched."""
    sem = asyncio.Semaphore(concurrency)

    async def one(item: Item) -> None:
        if item.paywall or item.text or not item.meta.get("full_text", True):
            return
        async with sem:
            item.text = await extract_text(fetcher, item.url)

    await asyncio.gather(*(one(i) for i in items))
