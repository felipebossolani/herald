"""`herald sources validate` from the command line, offline.

The catalog entries use a type with no plugin: the validator marks them `unchecked` without
fetching anything, which is enough to exercise selection, write-back and the report.
"""

import errno
import json
import logging
import os
from pathlib import Path

import pytest
import yaml

from herald.cli import main

CATALOG = """\
- id: alpha
  name: Alpha
  type: offline-test
  status: ok
- id: beta
  name: Beta
  type: offline-test
  status: ok
"""


@pytest.fixture
def deploy(tmp_path):
    """A deployment laid out like the image: config, sources/ and docs/ under one folder."""
    root = tmp_path.resolve()
    (root / "config.json").write_text(json.dumps({"sources": {"catalog": ["sources/*.yaml"]}}))
    (root / "sources").mkdir()
    (root / "sources" / "demo.yaml").write_text(CATALOG)
    (root / "docs").mkdir()
    return root


def _validate(deploy: Path, *args: str) -> int:
    report = deploy / "docs" / "sources-report.md"
    cfg = deploy / "config.json"
    return main(["--config", str(cfg), "sources", "validate", *args, "--report", str(report)])


def _statuses(deploy: Path) -> dict[str, str]:
    entries = yaml.safe_load((deploy / "sources" / "demo.yaml").read_text())
    return {e["id"]: e["status"] for e in entries}


@pytest.fixture
def read_only(monkeypatch):
    """Make folders read-only, the way /app/sources and /app/docs are for the image's user.

    Root ignores file modes (the test image runs as root), so when the modes are not enforced
    every write into those folders raises the same PermissionError the image's user gets."""
    locked: list[Path] = []

    def lock(*dirs: Path) -> None:
        for d in dirs:
            for f in d.iterdir():
                f.chmod(0o444)
            d.chmod(0o555)
            locked.append(d)
        if os.access(dirs[0], os.W_OK):
            real = Path.write_text

            def write_text(self, *args, **kwargs):
                if self.resolve().parent in locked:
                    raise PermissionError(errno.EACCES, os.strerror(errno.EACCES), str(self))
                return real(self, *args, **kwargs)

            monkeypatch.setattr(Path, "write_text", write_text)

    yield lock
    for d in locked:
        d.chmod(0o755)


def test_Should_ReportAndExitCleanly_When_CatalogAndReportAreReadOnly(
    deploy, read_only, capsys, caplog
):
    caplog.set_level(logging.INFO, logger="herald.validate")
    catalog = deploy / "sources" / "demo.yaml"
    before = catalog.read_text()
    read_only(deploy / "sources", deploy / "docs")
    assert _validate(deploy, "--only", "alpha") == 0
    assert "alpha" in caplog.text and "unchecked" in caplog.text
    err = capsys.readouterr().err
    assert f"results not saved to {catalog} (Permission denied)" in err
    assert f"report not saved to {deploy / 'docs' / 'sources-report.md'}" in err
    assert catalog.read_text() == before
    assert not (deploy / "docs" / "sources-report.md").exists()


def test_Should_SaveResultsAndReport_When_CatalogIsWritable(deploy, capsys):
    assert _validate(deploy, "--only", "alpha") == 0
    assert _statuses(deploy) == {"alpha": "unchecked", "beta": "ok"}
    assert "report written to" in capsys.readouterr().out
    assert "`unchecked`" in (deploy / "docs" / "sources-report.md").read_text()


@pytest.mark.parametrize(
    "only",
    [["--only", "alpha,beta"], ["--only", "alpha", "--only", "beta"], ["--only", " alpha, beta "]],
)
def test_Should_ValidateEveryListedId_When_OnlyIsCommaSeparatedOrRepeated(deploy, only):
    assert _validate(deploy, *only) == 0
    assert _statuses(deploy) == {"alpha": "unchecked", "beta": "unchecked"}


def test_Should_FailNamingUnknownIds_When_OnlyMatchesNothing(deploy, capsys):
    before = (deploy / "sources" / "demo.yaml").read_text()
    assert _validate(deploy, "--only", "alpha,nope", "--only", "typo") == 2
    assert "unknown source ids: nope, typo" in capsys.readouterr().err
    # stopped before checking anything: the catalog and the report are untouched
    assert (deploy / "sources" / "demo.yaml").read_text() == before
    assert not (deploy / "docs" / "sources-report.md").exists()


def test_Should_Fail_When_OnlyHasNoIds(deploy, capsys):
    assert _validate(deploy, "--only", ",") == 2
    assert "--only needs at least one source id" in capsys.readouterr().err
    assert _statuses(deploy) == {"alpha": "ok", "beta": "ok"}
