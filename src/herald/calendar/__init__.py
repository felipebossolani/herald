"""Business-day calendars and the 'Upcoming' section providers."""

from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta
from functools import lru_cache
from typing import TYPE_CHECKING, ClassVar

import holidays

from ..http import redact
from ..models import CalendarEvent

if TYPE_CHECKING:
    from ..pipeline.context import RunContext

log = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def _market_holidays(market: str, year: int) -> holidays.HolidayBase:
    if market == "B3":
        return holidays.financial_holidays("BVMF", years=year)
    return holidays.financial_holidays("NYSE", years=year)


def is_business_day(d: date, market: str = "B3") -> bool:
    return d.weekday() < 5 and d not in _market_holidays(market, d.year)


def next_business_day(d: date, market: str = "B3") -> date:
    while not is_business_day(d, market):
        d += timedelta(days=1)
    return d


class CalendarProvider:
    name: ClassVar[str]

    def __init__(self, ctx: RunContext) -> None:
        self.ctx = ctx

    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]:
        raise NotImplementedError


PROVIDERS: dict[str, type[CalendarProvider]] = {}


def register(cls: type[CalendarProvider]) -> type[CalendarProvider]:
    PROVIDERS[cls.name] = cls
    return cls


def _load_plugins() -> None:
    import importlib
    import pkgutil

    for mod in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{mod.name}")


async def upcoming_events(ctx: RunContext, start: date) -> list[CalendarEvent]:
    _load_plugins()
    days = ctx.cfg.calendars.days_ahead
    if days <= 0:
        return []
    providers = [PROVIDERS[n](ctx) for n in ctx.cfg.calendars.enabled if n in PROVIDERS]

    async def one(p: CalendarProvider) -> list[CalendarEvent]:
        try:
            return await p.upcoming(start, days)
        except Exception as e:
            msg = redact(f"{type(e).__name__}: {e}")
            log.warning("calendar %s failed: %s", p.name, msg)
            ctx.stats.failures.append(f"calendar {p.name}: {msg}"[:300])
            return []

    events = [e for batch in await asyncio.gather(*(one(p) for p in providers)) for e in batch]
    end = start + timedelta(days=days)
    seen, out = set(), []
    for e in sorted(events, key=lambda e: (e.date, e.time or "", e.title)):
        key = (e.date, e.kind, e.title)
        if start <= e.date <= end and key not in seen:
            seen.add(key)
            out.append(e)
    return out
