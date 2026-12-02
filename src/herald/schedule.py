"""`herald run --scheduled`: per-category start times from `schedule` in config.json.

A fixed cron line calls it every 15 minutes. Each distinct start time is one edition: the
enabled categories that use it, run together. A slot is due from its time until `WINDOW` later,
once a day: the `state` table keeps the day it last started, so a missed call catches up at the
next one and a slot near midnight works across the date change. A lock file in the data dir
keeps one scheduled run at a time.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from .config import parse_clock

if TYPE_CHECKING:
    from .config import Config
    from .store import Store

WINDOW = timedelta(hours=3)
LOCK_FILE = "schedule.lock"
QUIET_KEY = "schedule:not-due"  # the hour of the last `not due` log line


@dataclass(frozen=True)
class Edition:
    time: str  # HH:MM in the config's time zone
    profiles: list[str]
    default: bool  # at `schedule.time`: keeps the <date>.<lang>.md file name
    calendars: bool  # carries the Upcoming section


def editions(cfg: Config) -> list[Edition]:
    """The enabled categories grouped by start time, in time order. The default edition
    carries the calendars; with no category at the default time, the earliest edition does."""
    from .onboarding import all_categories, enabled_ids

    sched = cfg.schedule
    if not sched.time:
        raise ValueError(
            "no default time in `schedule`: set it with `herald schedule set HH:MM` first"
        )
    by_time: dict[str, list[str]] = {}
    for cid in enabled_ids(cfg, all_categories(cfg)):
        by_time.setdefault(sched.categories.get(cid, sched.time), []).append(cid)
    times = sorted(by_time)
    carrier = sched.time if sched.time in by_time else times[0] if times else None
    return [Edition(t, by_time[t], t == sched.time, t == carrier) for t in times]


def state_key(at: str) -> str:
    """The `state` row holding the day the slot at `at` last started."""
    return f"schedule:{at}"


def pending(now: datetime, at: str, days: set[int] | None, last: str | None) -> date | None:
    """The day whose slot at `at` is due at `now` (aware, in the config's zone), or None.

    A slot is due from its start until `WINDOW` later, on one of `days` (ISO weekdays, None for
    every day), unless it already started that day: `last` is the ISO day it last started."""
    clock = parse_clock(at)
    for day in (now.date(), now.date() - timedelta(days=1)):
        start = datetime.combine(day, clock, now.tzinfo)
        late = now.astimezone(UTC) - start.astimezone(UTC)  # elapsed time, across DST changes
        if (
            timedelta(0) <= late < WINDOW
            and (days is None or day.isoweekday() in days)
            and (last is None or last < day.isoformat())
        ):
            return day
    return None


def next_start(now: datetime, times: list[str], days: set[int] | None) -> datetime | None:
    """The first slot start after `now`, for the `not due` log line."""
    for offset in range(8):
        day = now.date() + timedelta(days=offset)
        if days is not None and day.isoweekday() not in days:
            continue
        for at in sorted(times):
            start = datetime.combine(day, parse_clock(at), now.tzinfo)
            if start > now:
                return start
    return None


def quiet_hour(store: Store, now: datetime) -> bool:
    """True on the first call of each clock hour: a call with nothing due logs at most one
    `not due` line an hour, so the cron log shows cron is alive without a line per call."""
    hour = now.strftime("%Y-%m-%dT%H")
    if store.get_state(QUIET_KEY) == hour:
        return False
    store.set_state(QUIET_KEY, hour)
    return True


@contextlib.contextmanager
def lock(path: Path) -> Iterator[bool]:
    """An exclusive lock on `path`, without waiting: yields False while another process holds
    it. The system releases it when the process ends, so a crash never leaves it stuck."""
    import fcntl  # POSIX only, like cron

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
            return
        try:
            yield True
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)
