"""Command line entry point."""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import logging
import re
import sys
from datetime import datetime, time, timedelta
from importlib.metadata import version
from zoneinfo import ZoneInfo

from .config import herald_command, load_config, parse_clock, parse_weekdays
from .i18n import LANGUAGES


def _positive(value: str) -> int:
    n = int(value)
    if n <= 0:
        raise argparse.ArgumentTypeError("must be > 0")
    return n


def _clock(value: str) -> time:
    try:
        return parse_clock(value)
    except ValueError:
        raise argparse.ArgumentTypeError("use HH:MM, such as 06:15") from None


def _weekdays(value: str) -> set[int]:
    """Cron's day-of-week field: `*`, `1-5`, `0,6` (0 and 7 are Sunday) -> ISO weekdays."""
    try:
        return parse_weekdays(value)
    except ValueError as e:
        hint = str(e)
        if not re.fullmatch(r"[\d,\s*-]*", value):  # a file name: the shell expanded a bare *
            hint += (
                f" (got {value!r}: the shell expanded an unquoted *; for every day leave"
                ' --days out, it is the default, or quote it: --days "*")'
            )
        raise argparse.ArgumentTypeError(hint) from None


class LogFormatter(logging.Formatter):
    """Log times carry their UTC offset and, once the config is read, use the briefing's time
    zone: on a server in UTC the log then reads the same clock as the run report."""

    zone: ZoneInfo | None = None

    def formatTime(self, record: logging.LogRecord, datefmt: str | None = None) -> str:
        return (
            datetime.fromtimestamp(record.created).astimezone(self.zone).isoformat(" ", "seconds")
        )


LOG_FORMAT = LogFormatter("%(asctime)s %(levelname)s %(name)s: %(message)s")


def due(now: datetime, at: time, days: set[int] | None = None) -> bool:
    """`now` (in the briefing's time zone) is in the hour that starts at `at`, on one of `days`
    (ISO weekdays, None for every day). With an hourly cron entry exactly one run a day is due,
    whatever the machine's zone and through daylight saving changes."""
    start = now.replace(hour=at.hour, minute=at.minute, second=0, microsecond=0)
    in_hour = timedelta(0) <= now - start < timedelta(hours=1)
    return in_hour and (days is None or now.isoweekday() in days)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="herald", description="AI-curated daily briefing")
    p.add_argument("--version", action="version", version=f"herald {version('herald')}")
    p.add_argument("--config", default="config.json", help="path to config.json")
    p.add_argument("--data-dir", help="override data_dir (SQLite, briefings, reports)")
    p.add_argument("--log-level", default="INFO", choices=["DEBUG", "INFO", "WARNING", "ERROR"])
    sub = p.add_subparsers(dest="command")

    run = sub.add_parser("run", help="run the pipeline (default)")
    run.add_argument("--hours", type=_positive, help="time window in hours (default from config)")
    run.add_argument(
        "--profile", action="append", dest="profiles", help="restrict to this profile (repeatable)"
    )
    run.add_argument(
        "--dry-run", action="store_true", help="write files only: no delivery, no history update"
    )
    run.add_argument(
        "--at",
        type=_clock,
        metavar="HH:MM",
        help="for an hourly cron entry: run only in the hour from HH:MM in the config's time "
        "zone, else exit 0 at once (DST-safe whatever the machine's zone)",
    )
    run.add_argument(
        "--days",
        type=_weekdays,
        metavar="DAYS",
        help="with --at: cron weekdays in the config's time zone (1-5 = Mon-Fri, 0 or 7 = Sun, "
        "* = every day; default *)",
    )
    run.add_argument(
        "--scheduled",
        action="store_true",
        help="for a cron entry every 15 minutes: run the editions that are due by `schedule` "
        f"in config.json (see `{herald_command()} schedule`), else exit 0 at once",
    )

    hist = sub.add_parser("history", help="search published stories")
    hist.add_argument("query")
    hist.add_argument("--days", type=_positive, default=30)
    hist.add_argument("--profile")

    runs = sub.add_parser("runs", help="list recent runs")
    runs.add_argument("--json", action="store_true", help="one JSON object per run")

    subs = sub.add_parser("subscribers", help="manage the email list (LGPD: opt-in, export, erase)")
    subs.add_argument(
        "action", choices=["add", "confirm", "unsubscribe", "list", "export", "delete", "prune"]
    )
    subs.add_argument(
        "value", nargs="?", help="email address or token, or telegram:<chat_id> for bot subscribers"
    )
    subs.add_argument("--lang", default="pt-BR", choices=LANGUAGES)
    subs.add_argument("--source", default="cli", help="where consent was collected")
    subs.add_argument(
        "--confirmed",
        action="store_true",
        help="consent already confirmed elsewhere (double opt-in done)",
    )

    bot = sub.add_parser("bot", help="interactive chat bot: subscribe, follow, /today")
    bot.add_argument("channel", choices=["telegram"])

    ntf = sub.add_parser(
        "notify", help="preview what the channels would send (offline), or send it for real"
    )
    ntf.add_argument(
        "action", choices=["preview", "send"], help="send: deliver for real (release checks)"
    )
    ntf.add_argument("--channel", help="only this notifier type (runs even when disabled)")
    ntf.add_argument("--date", help="stored briefing date, YYYY-MM-DD (default: the latest)")
    ntf.add_argument("--lang", choices=LANGUAGES, help="only this language")
    ntf.add_argument(
        "--sample",
        action="store_true",
        help="bundled sample briefing (preview also uses sample subscribers; send never does)",
    )
    ntf.add_argument("--alert", action="store_true", help="preview the failed-run alert instead")

    ini = sub.add_parser("init", help="onboarding: pick the AI provider and categories")
    ini.add_argument("--provider", help="skip the question: AI provider")
    ini.add_argument(
        "--categories",
        nargs="+",
        help="skip the question: ids, numbers or groups "
        "(br latam us eu apac oceania mea ca topics sports all)",
    )

    cat = sub.add_parser("categories", help="list or change the categories you follow")
    cat.add_argument("action", choices=["list", "set", "add", "remove"])
    cat.add_argument(
        "values",
        nargs="*",
        help="category ids, numbers or groups (br latam us eu apac oceania mea ca topics sports all)",
    )
    cat.add_argument("--lang", default="pt-BR", choices=LANGUAGES)

    sch = sub.add_parser(
        "schedule", help="show or set the delivery times of `run --scheduled`, per category"
    )
    sch.add_argument("action", nargs="?", default="list", choices=["list", "set", "reset", "days"])
    sch.add_argument(
        "values",
        nargs="*",
        help="set: [categories] HH:MM (no categories: the default time); reset: categories, "
        "back to the default time; days: cron weekdays such as 1-5, or all. Categories are "
        "ids, numbers or groups, as in `categories`",
    )

    conf = sub.add_parser(
        "config",
        help="set the briefing languages, the channels or the time zone in config.json, "
        "or the AI provider in .env",
    )
    conf.add_argument("action", choices=["set"])
    conf.add_argument("key", choices=["languages", "channels", "timezone", "provider"])
    conf.add_argument(
        "values",
        nargs="+",
        metavar="VALUE",
        help=f"languages: codes, the first is the primary ({' '.join(LANGUAGES)}); "
        "channels: notifier types to turn on, the rest go off (or none); "
        "timezone: an IANA name such as America/Sao_Paulo; "
        "provider: anthropic, openai, ..., none (HERALD_AI_PROVIDER in .env)",
    )

    src = sub.add_parser("sources", help="add sources, validate the catalog and write the report")
    src.add_argument("action", choices=["add", "validate", "report", "health"])
    src.add_argument("urls", nargs="*", help="add: site or feed URLs")
    src.add_argument("--yes", action="store_true", help="add: save without asking")
    src.add_argument("--file", help="add: catalog file to append to (default: AI suggestion)")
    src.add_argument("--runs", type=_positive, default=14, help="health: runs to look back")
    src.add_argument(
        "--apply", action="store_true", help="health: mark dead sources as `dead` in the catalog"
    )
    src.add_argument(
        "--only",
        action="append",
        help="validate only these source ids (comma-separated, repeatable)",
    )
    src.add_argument("--status", action="append", help="validate only entries with this status")
    src.add_argument("--report", default="docs/sources-report.md")

    dev = sub.add_parser("dev", help="developer tools")
    dev.add_argument("action", choices=["sink"], help="sink: local webhook receiver")
    dev.add_argument("--host", default="127.0.0.1")
    dev.add_argument("--port", type=int, default=8787)
    dev.add_argument("--secret", help="require a valid X-Herald-Signature (HMAC)")
    dev.add_argument("--token", help="require Authorization: Bearer <token>")
    dev.add_argument(
        "--standard-webhooks-secret",
        help="require a valid Standard Webhooks signature (whsec_ secret)",
    )
    dev.add_argument("--out", default="herald-sink", help="directory for received events")
    return p


def subscribers_command(cfg, args) -> int:
    from .pipeline.run import open_store

    store = open_store(cfg)
    needs_value = {"add", "confirm", "unsubscribe", "export", "delete"}
    if args.action in needs_value and not args.value:
        print(f"'{args.action}' needs an email or token")
        return 2
    chat = _chat_key(args.value) if args.action in ("unsubscribe", "export", "delete") else None
    if chat:
        if args.action == "unsubscribe":
            print("unsubscribed" if store.unsubscribe_chat(*chat) else "not found")
        elif args.action == "export":
            print(json.dumps(store.chat_subscriber(*chat), indent=2))
        else:
            print("deleted" if store.delete_chat_subscriber(*chat) else "not found")
        return 0
    if args.action == "add":
        token = store.add_subscriber(args.value, args.lang, args.source, args.confirmed)
        if args.confirmed:
            print(f"{args.value}: active")
            return 0
        conf = next((n for n in cfg.notifiers if n.get("type") == "email"), None)
        if conf is None:
            print(
                f"{args.value}: pending; no email notifier configured, confirm with token {token}"
            )
            return 0
        from .notify.email import EmailNotifier

        EmailNotifier(conf, None).send_confirmation(args.value, token, args.lang)  # type: ignore[arg-type]
        print(f"{args.value}: pending, confirmation email sent")
        return 0
    if args.action == "confirm":
        print("confirmed" if store.confirm_subscriber(args.value) else "unknown or already active")
    elif args.action == "unsubscribe":
        print("unsubscribed" if store.unsubscribe(args.value) else "not found")
    elif args.action == "list":
        for row in store.subscribers() + store.chat_subscribers():
            print(json.dumps(row))
    elif args.action == "export":
        print(json.dumps(store.export_subscriber(args.value), indent=2))
    elif args.action == "delete":
        print("deleted" if store.delete_subscriber(args.value) else "not found")
    elif args.action == "prune":
        print(f"pruned {store.prune_subscribers()} records")
    return 0


def _chat_key(value: str | None) -> tuple[str, str] | None:
    """`telegram:12345` -> ("telegram", "12345") for bot subscribers."""
    channel, sep, chat_id = (value or "").partition(":")
    return (channel, chat_id) if sep and channel == "telegram" and chat_id else None


def bot_command(cfg, args) -> int:
    from .bot.telegram import serve
    from .pipeline.run import open_store

    store = open_store(cfg)
    try:
        asyncio.run(serve(cfg, store))
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    finally:
        store.close()
    return 0


def notify_command(cfg, args) -> int:
    from datetime import date

    from .preview import preview

    try:
        day = date.fromisoformat(args.date) if args.date else None
        opts = {"channel": args.channel, "lang": args.lang, "sample": args.sample}
        live = args.action == "send"
        recorder = asyncio.run(preview(cfg, day=day, alert=args.alert, live=live, **opts))
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    from .notify import reached_nobody

    # a failed channel, or one that reaches nobody in any of its languages (no subscribers
    # yet), is an error to scripts; a language nobody subscribed to while others have is not
    channels: dict[str, list] = {}
    for r in recorder.results:
        channels.setdefault(r.notifier, []).append(r)
    failed = any(not r.ok for r in recorder.results)
    return 1 if failed or any(map(reached_nobody, channels.values())) else 0


def sources_command(cfg, args) -> int:
    from datetime import date
    from pathlib import Path

    from .catalog import load_catalog
    from .http import Fetcher
    from .validate import apply_results, render_report, validate_specs

    if args.action == "add":
        from .addsource import add_command

        try:
            return add_command(cfg, args.urls, yes=args.yes, file=args.file)
        except (ValueError, EOFError, KeyboardInterrupt) as e:
            print(f"error: {e}" if str(e) else "aborted", file=sys.stderr)
            return 2
    if args.action == "health":
        from .health import dead_sources, mark_dead, render_health, source_health
        from .pipeline.run import open_store

        store = open_store(cfg)
        health = source_health(store.recent_run_stats(args.runs))
        store.close()
        if not health:
            print("no runs recorded yet")
            return 0
        print(render_health(health, args.runs))
        if args.apply:
            changed = mark_dead(cfg, dead_sources(health), date.today())
            print(f"marked dead: {', '.join(changed) or 'none'}")
        return 0
    specs = load_catalog(cfg)
    if args.action == "validate":
        only = [i.strip() for raw in args.only or [] for i in raw.split(",") if i.strip()]
        if args.only and not only:
            print("error: --only needs at least one source id", file=sys.stderr)
            return 2
        unknown = sorted(set(only) - {s.id for s in specs})
        if unknown:
            ids = "ids" if len(unknown) > 1 else "id"
            print(f"error: unknown source {ids}: {', '.join(unknown)}", file=sys.stderr)
            return 2
        todo = [
            s
            for s in specs
            if (not only or s.id in only) and (not args.status or s.status in args.status)
        ]

        async def go():
            async with Fetcher(cfg.sources.user_agent, cfg.sources.rate_limit) as fetcher:
                return await validate_specs(todo, fetcher)

        results = asyncio.run(go())
        pinned_ok: list[str] = []
        for file in {s.file for s in todo}:
            for pattern in cfg.sources.catalog:
                path = cfg.path(pattern).parent / file
                if path.exists():
                    try:
                        pinned_ok += apply_results(path, results, date.today())
                    except OSError as e:  # read-only catalog, e.g. /app/sources in the image
                        print(f"results not saved to {path} ({e.strerror or e})", file=sys.stderr)
                    break
        if pinned_ok:
            print(
                "pinned but now validating ok (review the note, then remove `pinned`): "
                + ", ".join(sorted(pinned_ok))
            )
        specs = load_catalog(cfg)
    try:
        Path(args.report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.report).write_text(render_report(specs) + "\n", encoding="utf-8")
    except OSError as e:
        print(f"report not saved to {args.report} ({e.strerror or e})", file=sys.stderr)
        return 0
    print(f"report written to {args.report}")
    return 0


COMMANDS = (
    "run", "history", "runs", "sources", "subscribers", "bot", "notify", "init", "categories",
    "schedule", "config", "dev",
)  # fmt: skip


def parse_args(argv: list[str]) -> argparse.Namespace:
    """Parse a command line the way `herald` does, default command included."""
    # `herald --hours 12` is shorthand for `herald run --hours 12`
    if not any(a in (*COMMANDS, "-h", "--help", "--version") for a in argv):
        argv = _insert_run(argv)
    return build_parser().parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    handler = logging.StreamHandler()
    handler.setFormatter(LOG_FORMAT)
    logging.basicConfig(level=args.log_level, handlers=[handler])
    logging.getLogger("httpx").setLevel(logging.WARNING)
    if args.command == "dev":
        from pathlib import Path

        from .devsink import serve

        return serve(
            args.host,
            args.port,
            args.secret,
            args.token,
            Path(args.out),
            sw_secret=args.standard_webhooks_secret,
        )
    if args.command in ("init", "categories", "schedule", "config"):
        from pathlib import Path

        from .onboarding import categories_command, config_command, init, schedule_command

        try:
            if args.command == "init":
                return init(Path(args.config), categories=args.categories, provider=args.provider)
            if args.command == "config":
                return config_command(Path(args.config), args.key, args.values)
            if args.command == "schedule":
                return schedule_command(Path(args.config), args.action, args.values)
            return categories_command(Path(args.config), args.action, args.values, args.lang)
        except PermissionError as e:  # a mounted config.json or .env owned by another uid
            print(
                f"error: permission denied on {e.filename or e}; with Docker, run the container "
                'as the file\'s owner: --user "$(id -u):$(id -g)"',
                file=sys.stderr,
            )
            return 2
        except (ValueError, EOFError, KeyboardInterrupt) as e:
            print(f"error: {e}" if str(e) else "aborted", file=sys.stderr)
            return 2
    cfg = load_config(args.config)
    with contextlib.suppress(KeyError, ValueError):  # a bad zone is reported where it's used
        LOG_FORMAT.zone = ZoneInfo(cfg.timezone)
    if args.data_dir:
        cfg.data_dir = args.data_dir

    from .pipeline.run import open_store

    if args.command == "history":
        store = open_store(cfg)
        for row in store.search_history(args.query, args.days, args.profile):
            print(json.dumps(row, ensure_ascii=False))
        return 0
    if args.command == "sources":
        return sources_command(cfg, args)
    if args.command == "subscribers":
        return subscribers_command(cfg, args)
    if args.command == "bot":
        return bot_command(cfg, args)
    if args.command == "notify":
        return notify_command(cfg, args)
    if args.command == "runs":
        rows = open_store(cfg).list_runs()
        if args.json:
            for row in rows:
                print(json.dumps(row))
        else:
            from .pipeline.report import format_runs

            print(format_runs(rows, cfg.timezone))
        return 0

    if args.scheduled:
        if args.at or args.days is not None or args.profiles:
            print(
                "error: --scheduled reads the times, days and categories from config.json "
                f"(`{herald_command()} schedule`); leave out --at, --days and --profile",
                file=sys.stderr,
            )
            return 2
        if args.dry_run:
            print(
                "error: --scheduled does not take --dry-run; to test one edition, run "
                f"`{herald_command()} run --dry-run --profile <category>` "
                "(repeat --profile per category)",
                file=sys.stderr,
            )
            return 2
        return run_scheduled(cfg, hours=args.hours)
    if args.days is not None and not args.at:
        print("error: --days needs --at", file=sys.stderr)
        return 2
    if args.at and not due(datetime.now(ZoneInfo(cfg.timezone)), args.at, args.days):
        # one line per hourly call, so the cron log shows the schedule is alive
        days = "" if args.days in (None, set(range(1, 8))) else " on " + _day_names(args.days)
        logging.getLogger("herald").info(
            "not due: runs at %s %s%s; nothing to do", f"{args.at:%H:%M}", cfg.timezone, days
        )
        return 0
    return run_once(cfg, hours=args.hours, only_profiles=args.profiles, dry_run=args.dry_run)


def run_once(cfg, **kwargs) -> int:
    """One pipeline run (see pipeline.run.run): its report on stdout, the exit code back."""
    from .pipeline.run import run

    try:
        result = asyncio.run(run(cfg, **kwargs))
    except Exception as e:
        logging.getLogger("herald").error("run failed: %s", e)
        return 1
    print(result.report)
    for lang, path in result.paths.items():
        print(f"briefing {lang}: {path}")
    return 0 if result.stats.status in ("ok", "partial", "skipped") else 1


def run_scheduled(cfg, hours: int | None = None, now: datetime | None = None) -> int:
    """`run --scheduled`: every edition that is due, one after the other (see schedule.py),
    with only its categories that have not run that day. They count as done once the run
    succeeds; a failed run is tried once more at a later call, and then counts as done."""
    from . import schedule as s
    from .pipeline.run import open_store

    log = logging.getLogger("herald")
    try:
        eds = s.editions(cfg)
    except ValueError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    tz = ZoneInfo(cfg.timezone)
    days = cfg.schedule.weekdays()
    everything = {c for ed in eds for c in ed.profiles}
    with s.lock(cfg.path(cfg.data_dir) / s.LOCK_FILE) as held:
        if not held:
            log.info(
                "busy: another scheduled run is still going; what is due runs at the next call"
            )
            return 0
        now = (now or datetime.now(tz)).astimezone(tz)
        store = open_store(cfg)
        try:
            due_now = []
            for ed in eds:
                day = s.open_day(now, ed.time, days)
                todo = [c for c in ed.profiles if day and not s.done(store, c, day)]
                if day and todo:
                    due_now.append((day, ed.time, ed, todo))
            if not due_now:
                if s.quiet_hour(store, now):
                    nxt = s.next_start(now, [ed.time for ed in eds], days)
                    when = f"{nxt:%a %Y-%m-%d %H:%M} {cfg.timezone}" if nxt else "none"
                    log.info("not due: next edition %s; nothing to do", when)
                return 0
            code = 0
            for day, at, ed, todo in sorted(due_now, key=lambda d: (d[0], d[1])):
                calendars = ed.calendars and not s.done(store, s.CALENDARS, day)
                keys = todo + ([s.CALENDARS] if calendars else [])
                retry = s.last_attempt(store, keys, day)
                s.mark_done(store, retry, day)  # the retry is the last attempt that day
                label = s.edition_label(cfg, day, ed, now)
                log.info("edition %s (%s): %s", at, day, ", ".join(todo))
                result = run_once(
                    cfg,
                    hours=hours,
                    # every enabled category at once: a plain run, as before
                    only_profiles=None if set(todo) == everything else todo,
                    edition=label,
                    calendars=calendars,
                    day=day,
                )
                if result == 0:
                    s.mark_done(store, keys, day)
                elif retry:
                    log.warning("edition %s failed again: skipped until tomorrow", at)
                else:
                    log.warning("edition %s failed: tried once more at the next call", at)
                code = max(code, result)
            return code
        finally:
            store.close()


def _day_names(days: set[int]) -> str:
    return " ".join(("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")[d - 1] for d in sorted(days))


def _insert_run(argv: list[str]) -> list[str]:
    """Place 'run' after the global options."""
    out, i = [], 0
    globals_with_value = {"--config", "--data-dir", "--log-level"}
    while i < len(argv):
        a = argv[i]
        if a in globals_with_value:
            out += argv[i : i + 2]
            i += 2
        elif any(a.startswith(g + "=") for g in globals_with_value):
            out.append(a)
            i += 1
        else:
            break
    return out + ["run"] + argv[i:]


if __name__ == "__main__":
    raise SystemExit(main())
