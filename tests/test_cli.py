"""Top-level command line behavior."""

import json
import logging
import subprocess
import sys
from datetime import datetime, time, timedelta
from importlib.metadata import version
from zoneinfo import ZoneInfo

import pytest

import herald.pipeline.run as pipeline
from herald.cli import due, main, parse_args


@pytest.mark.parametrize("argv", [["--version"], ["--config", "/app/config.json", "--version"]])
def test_Should_PrintPackageVersion_When_VersionFlagGiven(argv, capsys):
    with pytest.raises(SystemExit) as exit_:
        main(argv)
    assert exit_.value.code == 0
    assert capsys.readouterr().out == f"herald {version('herald')}\n"


def lisbon(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp).astimezone(ZoneInfo("Europe/Lisbon"))


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        ("2026-01-12T06:15:00+00:00", True),  # winter, WET = UTC: 06:15 local
        ("2026-01-12T05:15:00+00:00", False),  # 05:15 local
        ("2026-07-13T05:15:00+00:00", True),  # summer, WEST = UTC+1: 06:15 local
        ("2026-07-13T06:15:00+00:00", False),  # 07:15 local, where a fixed cron line drifts
        ("2026-07-13T06:14:59+00:00", True),  # cron fired late: still inside the hour
        ("2026-07-11T05:15:00+00:00", False),  # Saturday, weekdays only
    ],
)
def test_Should_RunOnceAtTheLocalTime_When_AnHourlyCronCrossesDaylightSaving(utc, expected):
    assert due(lisbon(utc), time(6, 15), {1, 2, 3, 4, 5}) is expected


def test_Should_ExitWithoutRunning_When_ItIsNotTheScheduledTime(tmp_path, monkeypatch):
    async def no_run(*args, **kwargs):
        raise AssertionError("the pipeline ran off schedule")

    monkeypatch.setattr(pipeline, "run", no_run)
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"timezone": "Asia/Tokyo", "data_dir": str(tmp_path)}))
    later = (datetime.now(ZoneInfo("Asia/Tokyo")) + timedelta(hours=3)).strftime("%H:%M")

    assert main(["--config", str(config), "run", "--at", later]) == 0
    assert main(["--config", str(config), "--at", later, "--days", "*"]) == 0
    assert main(["--config", str(config), "run", "--days", "1-5"]) == 2


def test_Should_RunThePipeline_When_ItIsTheScheduledTime(tmp_path, monkeypatch):
    ran = []

    async def fake_run(cfg, **kwargs):
        ran.append(cfg.timezone)
        raise RuntimeError("stop after the schedule check")

    monkeypatch.setattr(pipeline, "run", fake_run)
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"timezone": "Asia/Tokyo", "data_dir": str(tmp_path)}))
    now = datetime.now(ZoneInfo("Asia/Tokyo")).strftime("%H:%M")

    assert main(["--config", str(config), "run", "--at", now]) == 1
    assert ran == ["Asia/Tokyo"]


@pytest.mark.parametrize(
    "bad", [["--at", "6"], ["--at", "24:00"], ["--at", "06:15", "--days", "1-8"]]
)
def test_Should_RefuseTheSchedule_When_TimeOrDaysAreMalformed(bad):
    with pytest.raises(SystemExit):
        parse_args(["run", *bad])


def test_Should_SayToQuoteTheStar_When_TheShellExpandedTheDays(capsys):
    """Cron's `sh` expands a bare `--days *` to the file names in $HOME, such as `herald`."""
    with pytest.raises(SystemExit):
        parse_args(["run", "--at", "06:10", "--days", "herald"])
    err = capsys.readouterr().err
    assert "unquoted *" in err and "leave --days out" in err and '--days "*"' in err

    with pytest.raises(SystemExit):
        parse_args(["run", "--days", "1-8"])
    assert "unquoted" not in capsys.readouterr().err  # a typo in the days is not a glob


def test_Should_WriteOneTimestampedLine_When_CronCallsOffHour(tmp_path):
    """An hourly cron entry leaves one line per off-hour call in the cron log, so it shows the
    schedule is alive before the first run, stamped in the briefing's zone with its offset."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"timezone": "Asia/Tokyo", "data_dir": str(tmp_path)}))
    later = (datetime.now(ZoneInfo("Asia/Tokyo")) + timedelta(hours=3)).strftime("%H:%M")
    argv = ["--config", str(config), "run", "--at", later, "--days", "1-5"]

    done = subprocess.run(
        [sys.executable, "-m", "herald.cli", *argv], capture_output=True, text=True, timeout=60
    )

    assert done.returncode == 0 and done.stdout == ""
    (line,) = done.stderr.splitlines()
    stamp, _, message = line.partition(" INFO herald: ")
    assert datetime.fromisoformat(stamp).utcoffset() == timedelta(hours=9)
    assert message == f"not due: runs at {later} Asia/Tokyo on Mon Tue Wed Thu Fri; nothing to do"


def test_Should_StampLogsInTheBriefingZone_When_TheConfigIsRead():
    from herald.cli import LogFormatter

    record = logging.LogRecord("herald", logging.INFO, __file__, 1, "hello", None, None)
    record.created = datetime(2026, 12, 2, 4, 40, 1, tzinfo=ZoneInfo("UTC")).timestamp()

    zoned = LogFormatter("%(asctime)s %(message)s")
    zoned.zone = ZoneInfo("America/Sao_Paulo")
    assert zoned.format(record) == "2026-12-02 01:40:01-03:00 hello"
    # before the config is read: the machine's zone, with its offset
    local = datetime.fromisoformat(LogFormatter("%(asctime)s").format(record))
    assert local.utcoffset() is not None and local.timestamp() == record.created
