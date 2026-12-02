"""Run report: funnel, source health, AI usage and estimated cost."""

from __future__ import annotations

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
]


def duration(stats: RunStats) -> str:
    """`12m 05s` from start to finish; what a schedule's head start is measured with."""
    if stats.finished_at is None:
        return ""
    seconds = max(0, round((stats.finished_at - stats.started_at).total_seconds()))
    return f"{seconds // 60}m {seconds % 60:02d}s"


def format_report(stats: RunStats, tz_label: str = "") -> str:
    took = duration(stats)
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
    for pid, dist in sorted(stats.spectrum.items()):
        lines.append(f"spectrum {pid}: " + ", ".join(f"{k}={v}" for k, v in sorted(dist.items())))
    errors = [s for s in stats.sources if s.status == "error"]
    if errors:
        lines.append("source errors:")
        lines += [f"  - {s.source_id}: {s.error}" for s in errors[:30]]
        if len(errors) > 30:
            lines.append(f"  ... {len(errors) - 30} more")
    if stats.warnings:
        lines.append("warnings:")
        lines += [f"  - {w}" for w in stats.warnings]
    if stats.failures:
        lines.append("failures:")
        lines += [f"  - {f}" for f in stats.failures]
    return "\n".join(lines)
