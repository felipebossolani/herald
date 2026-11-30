"""Source health across runs: verdicts, the run-report warning, marking dead sources."""

from datetime import date

import yaml

from herald.catalog import load_catalog
from herald.health import dead_sources, mark_dead, render_health, source_health
from herald.pipeline.run import health_warning
from tests.conftest import make_config, make_ctx


def _run(day: int, outcomes: dict[str, str], status: str = "ok") -> dict:
    return {
        "started_at": f"2026-11-{day:02d}T09:00:00+00:00",
        "status": status,
        "sources": [
            {
                "source_id": sid,
                "status": st,
                "error": "HTTP 503 ?token=s3cret" if st == "error" else None,
            }
            for sid, st in outcomes.items()
        ],
    }


def _history(n: int = 8) -> list[dict]:
    runs = []
    for d in range(1, n + 1):
        runs.append(
            _run(
                d,
                {
                    "dead-feed": "ok" if d <= n - 5 else "error",
                    "flaky-feed": "error" if d == 2 else "ok",
                    "quiet-feed": "empty",
                    "good-feed": "ok",
                },
            )
        )
    runs.append(_run(20, {"dead-feed": "ok"}, status="skipped"))  # non-business day: ignored
    return runs


def test_Should_ClassifySources_When_ReadingRunHistory():
    health = source_health(_history())
    verdicts = {sid: h.verdict for sid, h in health.items()}
    assert verdicts == {
        "dead-feed": "dead",
        "flaky-feed": "flaky",
        "quiet-feed": "silent",
        "good-feed": "healthy",
    }
    assert health["dead-feed"].error_streak == 5 and health["dead-feed"].last_ok == "2026-11-03"
    assert "s3cret" not in health["dead-feed"].last_error  # secrets in URLs are redacted
    text = render_health(health, 14)
    assert "1 healthy · 1 flaky · 1 silent · 1 dead" in text
    assert text.index("dead-feed") < text.index("flaky-feed") < text.index("quiet-feed")


def test_Should_NotCallDead_When_SourceRecovered():
    runs = _history() + [_run(9, {"dead-feed": "ok"})]
    assert source_health(runs)["dead-feed"].verdict == "flaky"


def test_Should_WarnInRunReport_When_SourceFailedRecentRuns(tmp_path):
    ctx = make_ctx(tmp_path)
    for n, r in enumerate(_history()):
        ctx.store.save_run(f"r{n}", r)
    assert "1 sources failed the last 5 runs: dead-feed" in health_warning(ctx)


def test_Should_MarkDeadInCatalog_ButKeepPinned(tmp_path):
    cfg = make_config(tmp_path)
    (tmp_path / "sources").mkdir()
    entries = [
        {"id": "dead-feed", "name": "Dead", "type": "rss", "status": "ok"},
        {"id": "pinned-feed", "name": "Pinned", "type": "rss", "status": "ok", "pinned": True},
    ]
    (tmp_path / "sources/x.yaml").write_text(yaml.safe_dump(entries, sort_keys=False))
    runs = [_run(d, {"dead-feed": "error", "pinned-feed": "error"}) for d in range(1, 6)]
    changed = mark_dead(cfg, dead_sources(source_health(runs)), date(2026, 11, 30))
    assert changed == ["dead-feed"]
    specs = {s.id: s for s in load_catalog(cfg)}
    assert specs["dead-feed"].status == "dead" and "5 runs in a row" in specs["dead-feed"].note
    assert specs["pinned-feed"].status == "ok"
