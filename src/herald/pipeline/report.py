"""Run report: funnel, source health, AI usage and estimated cost."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from ..models import RunStats

FUNNEL = [
    "fetched",
    "normalized",
    "unseen",
    "prefiltered",
    "clusters",
    "scored",
    "merged",
    "selected",
    "enriched",
    "merged_late",
]


def duration(start: datetime, end: datetime | None) -> str:
    """`12m 05s` from start to finish; what a schedule's head start is measured with."""
    if end is None:
        return ""
    seconds = max(0, round((end - start).total_seconds()))
    return f"{seconds // 60}m {seconds % 60:02d}s"


def format_runs(rows: list[dict], tz: str) -> str:
    """`herald runs`: one readable line per run, newest first, in the briefing's time zone,
    ending with the categories it covered: an edition's or --profile's, or `all enabled`,
    every category that was on at the time (the run does not store which)."""
    out = [
        f"{'started (' + tz + ')':<26} {'took':>8}  {'status':<8} {'kind':<8} "
        f"{'run id':<28} categories"
    ]
    for row in rows:
        try:
            start = datetime.fromisoformat(row["started_at"])
            end = datetime.fromisoformat(row["finished_at"]) if row.get("finished_at") else None
        except (TypeError, ValueError):
            continue
        kind = {1: "dry run", 0: "run"}.get(row.get("dry_run"), "-")  # "-": an older run, no flag
        local = start.astimezone(ZoneInfo(tz)).strftime("%Y-%m-%d %H:%M")
        took, status = duration(start, end), row.get("status") or "?"
        cats = ",".join(row.get("profiles") or []) or "all enabled"
        out.append(f"{local:<26} {took:>8}  {status:<8} {kind:<8} {row['id']:<28} {cats}")
    return "\n".join(out)


def format_report(stats: RunStats, tz_label: str = "") -> str:
    took = duration(stats.started_at, stats.finished_at)
    lines = [
        f"Herald run {stats.run_id}  window={stats.window_hours}h  status={stats.status}"
        + (f"  took {took}" if took else "")
        + (f"  ({tz_label})" if tz_label else ""),
        "funnel  " + " → ".join(f"{k} {stats.funnel[k]:,}" for k in FUNNEL if k in stats.funnel),
    ]
    counts: dict[str, int] = {}
    for s in stats.sources:
        counts[s.status] = counts.get(s.status, 0) + 1
    lines.append("sources " + " · ".join(f"{v} {k}" for k, v in sorted(counts.items())))
    for name, u in stats.ai.items():
        cost = f"${u.cost_usd:.4f}" if u.cost_usd is not None else "$? (no price for model)"
        lines.append(
            f"ai      {name:<10} {u.model:<22} {u.calls:>3} calls {u.input_tokens:>9,} in "
            f"({u.cached_input_tokens:,} cached) / {u.output_tokens:,} out  {cost}"
        )
    if stats.languages:
        calls = stats.enrichment_calls_per_story
        per_story = f"  ({calls} enrichment call{'s' if calls != 1 else ''} per story)"
        lines.append(f"output  {', '.join(stats.languages)}{per_story if calls else ''}")
    total = stats.cost_usd
    lines.append(f"total   {f'${total:.4f}' if total is not None else 'unknown'}")
    if stats.deliveries:
        lines.append("delivered " + ", ".join(f"{k} {v}" for k, v in stats.deliveries.items()))
    elif stats.deliveries is not None:
        lines.append("delivered nothing (no channel enabled)")
    elif stats.dry_run:
        lines.append("delivered nothing (dry run)")
    for pid, dist in sorted(stats.spectrum.items()):
        lines.append(f"spectrum {pid}: " + ", ".join(f"{k}={v}" for k, v in sorted(dist.items())))
    errors = [s for s in stats.sources if s.status == "error"]
    if errors:
        lines.append("source errors:")
        lines += [f"  - {s.source_id}: {s.error}" for s in errors[:30]]
        if len(errors) > 30:
            lines.append(f"  ... {len(errors) - 30} more")
    skipped: dict[str, list[str]] = {}
    for s in stats.sources:
        if s.status == "skipped":
            skipped.setdefault(s.error or "no reason given", []).append(s.source_id)
    if skipped:
        lines.append("skipped sources (not errors):")
        for why, ids in skipped.items():
            more = f", ... {len(ids) - 5} more" if len(ids) > 5 else ""
            lines.append(f"  - {len(ids)}: {why} ({', '.join(ids[:5])}{more})")
    if stats.warnings:
        lines.append("warnings:")
        lines += [f"  - {w}" for w in stats.warnings]
    if stats.failures:
        lines.append("failures:")
        lines += [f"  - {f}" for f in stats.failures]
    return "\n".join(lines)
