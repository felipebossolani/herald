"""`herald run --scheduled`: per-category start times from `schedule` in config.json.

A fixed cron line calls it every 15 minutes. Each distinct start time is one edition: the
enabled categories that use it, run together. A slot is open from its time until `WINDOW` later
and due while one of its categories has not run that day: the `state` table keeps, per category,
the day it last ran, so a missed call catches up at the next one, a slot near midnight works
across the date change, and changing a time never runs a category twice in a day. A failed run
is retried once. A lock file in the data dir keeps one scheduled run at a time.
"""

from __future__ import annotations

import contextlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING

from .config import herald_command, parse_clock

if TYPE_CHECKING:
    from .config import Config
    from .store import Store

WINDOW = timedelta(hours=3)
LOCK_FILE = "schedule.lock"
QUIET_KEY = "schedule:not-due"  # the hour of the last `not due` log line
CALENDARS = "@calendars"  # done/tried marker of the Upcoming section, beside category ids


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
            "no default time in `schedule`: set it with "
            f"`{herald_command()} schedule set HH:MM` first"
        )
    by_time: dict[str, list[str]] = {}
    for cid in enabled_ids(cfg, all_categories(cfg)):
        by_time.setdefault(sched.categories.get(cid, sched.time), []).append(cid)
    times = sorted(by_time)
    carrier = sched.time if sched.time in by_time else times[0] if times else None
    return [Edition(t, by_time[t], t == sched.time, t == carrier) for t in times]


def open_day(now: datetime, at: str, days: set[int] | None) -> date | None:
    """The day whose slot at `at` is open at `now` (aware, in the config's zone), or None: from
    its start until `WINDOW` later, on one of `days` (ISO weekdays, None for every day)."""
    clock = parse_clock(at)
    for day in (now.date(), now.date() - timedelta(days=1)):
        start = datetime.combine(day, clock, now.tzinfo)
        late = now.astimezone(UTC) - start.astimezone(UTC)  # elapsed time, across DST changes
        if timedelta(0) <= late < WINDOW and (days is None or day.isoweekday() in days):
            return day
    return None


def done(store: Store, key: str, day: date) -> bool:
    """`key` (a category id, or `CALENDARS`) already ran for `day`. Kept per category, so a
    time changed after its category ran does not run it again that day."""
    return (store.get_state(f"schedule:done:{key}") or "") >= day.isoformat()


def mark_done(store: Store, keys: list[str], day: date) -> None:
    for key in keys:
        store.set_state(f"schedule:done:{key}", day.isoformat())


def last_attempt(store: Store, keys: list[str], day: date) -> list[str]:
    """Record an attempt for `day` and return the keys already tried that day: a failed run
    is retried once, and the retry is the last, whatever happens (even a killed process)."""
    again = []
    for key in keys:
        if store.get_state(f"schedule:tried:{key}") == day.isoformat():
            again.append(key)
        else:
            store.set_state(f"schedule:tried:{key}", day.isoformat())
    return again


def edition_label(cfg: Config, day: date, ed: Edition, now: datetime) -> str | None:
    """The edition's name in its file and title: None for the default edition, else its time.
    When that briefing already exists for the day (a category moved into a slot that already
    ran), the current time instead, so one edition never overwrites another."""
    from .pipeline.render import briefing_name

    out = cfg.path(cfg.data_dir) / "briefings"
    label, clock = (None if ed.default else ed.time), now
    while (out / briefing_name(day, cfg.output.primary, label)).exists():
        label, clock = f"{clock:%H:%M}", clock + timedelta(minutes=1)
    return label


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
