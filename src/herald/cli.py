"""Command line entry point."""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys

from .config import load_config


def _positive(value: str) -> int:
    n = int(value)
    if n <= 0:
        raise argparse.ArgumentTypeError("must be > 0")
    return n


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="herald", description="AI-curated daily briefing")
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

    hist = sub.add_parser("history", help="search published stories")
    hist.add_argument("query")
    hist.add_argument("--days", type=_positive, default=30)
    hist.add_argument("--profile")

    sub.add_parser("runs", help="list recent runs")
    return p


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()
    # `herald --hours 12` is shorthand for `herald run --hours 12`
    if not any(a in ("run", "history", "runs", "-h", "--help") for a in argv):
        argv = _insert_run(argv)
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=args.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cfg = load_config(args.config)
    if args.data_dir:
        cfg.data_dir = args.data_dir

    from .pipeline.run import open_store, run

    if args.command == "history":
        store = open_store(cfg)
        for row in store.search_history(args.query, args.days, args.profile):
            print(json.dumps(row, ensure_ascii=False))
        return 0
    if args.command == "runs":
        for row in open_store(cfg).list_runs():
            print(json.dumps(row))
        return 0

    try:
        result = asyncio.run(
            run(cfg, hours=args.hours, only_profiles=args.profiles, dry_run=args.dry_run)
        )
    except Exception as e:
        logging.getLogger("herald").error("run failed: %s", e)
        return 1
    print(result.report)
    for lang, path in result.paths.items():
        print(f"briefing {lang}: {path}")
    return 0 if result.stats.status in ("ok", "partial", "skipped") else 1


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
