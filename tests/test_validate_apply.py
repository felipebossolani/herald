"""Saving validation results edits catalog files in place (issue #117)."""

import shutil
from datetime import date
from pathlib import Path

import pytest
import yaml

from herald.validate import Check, apply_results, edit_entries

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).parent / "fixtures" / "validate"
CATALOGS = sorted((ROOT / "sources").glob("*.yaml"))


def test_Should_ChangeOnlyValidatorFields_When_SavingResults(tmp_path):
    path = tmp_path / "catalog.yaml"
    shutil.copy(FIXTURES / "catalog.yaml", path)
    results = {
        "recovered": Check("ok", "https://recovered.example/feed", date(2026, 11, 29)),
        "hand-note": Check("ok", "https://hand.example/feed", date(2026, 11, 29)),
        "pinned-dead": Check("dead", None, note="HTTP 404"),
        "pinned-recovered": Check(
            "ok", "https://pinned-recovered.example/feed", date(2026, 11, 29)
        ),
        "new-keys": Check("no_feed", None, note="no RSS/Atom feed found"),
    }
    pinned_ok = apply_results(path, results, date(2026, 11, 30))
    # Comments, key order, quoting and the hand-written note stay; pinned entries keep
    # status, note and `pinned`, and the one that recovered is reported, not unpinned.
    assert path.read_text() == (FIXTURES / "catalog.expected.yaml").read_text()
    assert pinned_ok == ["pinned-recovered"]


def test_Should_ReplaceNote_When_StatusChanges(tmp_path):
    path = tmp_path / "x.yaml"
    path.write_text("- id: a\n  type: rss\n  status: ok\n  note: picked by hand\n")
    apply_results(path, {"a": Check("dead", None, note="HTTP 404")}, date(2026, 11, 30))
    assert path.read_text() == (
        "- id: a\n  type: rss\n  status: dead\n  checked_at: '2026-11-30'\n  note: HTTP 404\n"
    )


def test_Should_LeaveFileUntouched_When_NothingChanged(tmp_path):
    path = tmp_path / "x.yaml"
    text = "# keep\n- id: a\n  status: ok\n  checked_at: '2026-11-30'\n"
    path.write_text(text)
    apply_results(path, {"a": Check("ok")}, date(2026, 11, 30))
    assert path.read_text() == text


def _without_checked_at(text: str) -> list[str]:
    return [line for line in text.split("\n") if not line.startswith("  checked_at:")]


@pytest.mark.parametrize("path", CATALOGS, ids=lambda p: p.name)
def test_Should_RoundTripByteIdentical_When_ResultsMatchEveryCatalogEntry(path, tmp_path):
    copy = tmp_path / path.name
    shutil.copy(path, copy)
    entries = yaml.safe_load(path.read_text(encoding="utf-8"))
    results = {
        e["id"]: Check(
            e.get("status", "unchecked"),
            e.get("feed_url"),
            date.fromisoformat(e["last_item_at"]) if e.get("last_item_at") else None,
            e.get("note"),
        )
        for e in entries
    }
    apply_results(copy, results, date(2099, 1, 1))
    # Only checked_at moves; every other byte of the real catalog is kept.
    assert _without_checked_at(copy.read_text()) == _without_checked_at(path.read_text())


@pytest.mark.parametrize("path", CATALOGS, ids=lambda p: p.name)
def test_Should_EditOnlyStatusLines_When_EveryCatalogStatusChanges(path, tmp_path):
    text = path.read_text(encoding="utf-8")
    entries = yaml.safe_load(text)
    out = edit_entries(text, {n: {"status": "zz"} for n in range(len(entries))})
    assert yaml.safe_load(out) == [e | {"status": "zz"} for e in entries]
    # Every other line is kept as is: drop the status lines and the rest is identical.
    assert [line for line in out.split("\n") if line != "  status: zz"] == [
        line for line in text.split("\n") if not line.startswith("  status:")
    ]
