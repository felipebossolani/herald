"""Source health across runs: which sources fail now and then, which are dead.

Reads the per-source outcomes that every run already stores (`runs.stats_json`). One bad
day is noise (429s, timeouts); a source that errors on every recent run is dead and should
leave the catalog until `herald sources validate` finds it alive again.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

from .http import redact

DEAD_STREAK = 5  # consecutive runs with an error
SILENT_RUNS = 7  # runs with neither items nor errors before a source counts as silent


@dataclass
class SourceHealth:
    source_id: str
    runs: int = 0
    ok: int = 0
    empty: int = 0
    error: int = 0
    error_streak: int = 0  # consecutive errors up to the latest run
    last_ok: str | None = None  # started_at of the latest run with items
    last_error: str | None = None
    history: list[str] = field(default_factory=list)  # oldest → newest status letters

    @property
    def verdict(self) -> str:
        if self.error_streak >= DEAD_STREAK:
            return "dead"
        if self.ok == 0 and self.error == 0 and self.runs >= SILENT_RUNS:
            return "silent"
        if self.error:
            return "flaky"
        return "healthy"


def source_health(runs: list[dict[str, Any]]) -> dict[str, SourceHealth]:
    """`runs`: stored stats dicts, any order. Skipped runs (non-business days) are ignored."""
    ordered = sorted(
        (r for r in runs if r.get("status") in ("ok", "partial", "error") and r.get("sources")),
        key=lambda r: str(r.get("started_at")),
    )
    out: dict[str, SourceHealth] = {}
    for run in ordered:
        for s in run["sources"]:
            if s.get("status") == "skipped":
                continue
            h = out.setdefault(s["source_id"], SourceHealth(s["source_id"]))
            h.runs += 1
            status = s.get("status")
            if status == "error":
                h.error += 1
                h.error_streak += 1
                h.last_error = redact(s.get("error") or "")
                h.history.append("x")
                continue
            h.error_streak = 0
            if status == "ok":
                h.ok += 1
                h.last_ok = str(run.get("started_at"))[:10]
                h.history.append("+")
            else:
                h.empty += 1
                h.history.append(".")
    return out


def dead_sources(health: dict[str, SourceHealth]) -> list[SourceHealth]:
    return sorted((h for h in health.values() if h.verdict == "dead"), key=lambda h: h.source_id)


def render_health(health: dict[str, SourceHealth], n_runs: int) -> str:
    rank = {"dead": 0, "flaky": 1, "silent": 2}
    rows = sorted(
        (h for h in health.values() if h.verdict != "healthy"),
        key=lambda h: (rank[h.verdict], -h.error, h.source_id),
    )
    counts: dict[str, int] = {}
    for h in health.values():
        counts[h.verdict] = counts.get(h.verdict, 0) + 1
    lines = [
        f"source health over the last {n_runs} runs: "
        + " · ".join(f"{counts.get(k, 0)} {k}" for k in ("healthy", "flaky", "silent", "dead")),
        "history: + items  . empty  x error (oldest → newest)",
    ]
    for h in rows:
        err = f"  last error: {h.last_error[:90]}" if h.verdict != "silent" and h.last_error else ""
        lines.append(
            f"{h.verdict:<7} {h.source_id:<36} {''.join(h.history[-n_runs:]):<{n_runs}}"
            f"  errors {h.error}/{h.runs}  last items {h.last_ok or 'never'}{err}"
        )
    return "\n".join(lines)


def mark_dead(cfg, dead: list[SourceHealth], today: date) -> list[str]:
    """Write status `dead` for these sources into their catalog files. Pinned entries keep
    their researched status. Returns the ids that changed."""
    from .catalog import load_catalog
    from .validate import Check, apply_results

    specs = {s.id: s for s in load_catalog(cfg)}
    by_file: dict[str, dict[str, Check]] = {}
    changed = []
    for h in dead:
        spec = specs.get(h.source_id)
        if spec is None or spec.pinned or spec.status == "dead":
            continue
        note = f"failed {h.error_streak} runs in a row (sources health): {h.last_error or ''}"
        by_file.setdefault(spec.file, {})[spec.id] = Check(
            "dead", spec.feed_url, spec.last_item_at, note[:200]
        )
        changed.append(spec.id)
    for file, checks in by_file.items():
        for pattern in cfg.sources.catalog:
            path = cfg.path(pattern).parent / file
            if path.exists():
                apply_results(path, checks, today)
                break
    return changed
