"""Top-level command line behavior."""

import json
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
