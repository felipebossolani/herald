"""Per-category delivery times: `herald schedule` and `herald run --scheduled` (#190)."""

import json
import logging
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
import yaml

import herald.pipeline.run as pipeline
from herald.cli import main, parse_args, run_scheduled
from herald.config import load_config
from herald.http import Fetcher
from herald.models import CalendarEvent, RunStats
from herald.pipeline.render import day_editions
from herald.schedule import LOCK_FILE, Edition, editions, lock, open_day
from herald.store import Store
from tests.conftest import FakeLLM, make_config, make_ctx
from tests.test_integration import handler

ROOT = Path(__file__).parent.parent
SP = ZoneInfo("America/Sao_Paulo")
# Not today, to tell it from a run's default day, but inside `history.repeat_window_days`.
RUN_DAY = datetime.now(SP).date() - timedelta(days=1)


def sp(stamp: str) -> datetime:
    return datetime.fromisoformat(stamp).replace(tzinfo=SP)


# ---- when a slot is due ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ("2026-12-02 06:15", date(2026, 12, 2)),  # on time
        ("2026-12-02 06:14", None),  # not yet
        ("2026-12-02 09:14", date(2026, 12, 2)),  # a missed call catches up
        ("2026-12-02 09:15", None),  # three hours late: wait for tomorrow
    ],
)
def test_Should_OpenTheSlotForThreeHours_When_ItsTimeComes(now, expected):
    assert open_day(sp(now), "06:15", None) == expected


def test_Should_KeepTheSlotsDay_When_ASlotNearMidnightRunsAfterTheDateChange():
    # a 23:50 slot is first seen by the 00:00 call: it belongs to the day before
    assert open_day(sp("2026-12-03 00:00"), "23:50", None) == date(2026, 12, 2)
    assert open_day(sp("2026-12-03 23:50"), "23:50", None) == date(2026, 12, 3)
    # the weekdays are the slot's: Friday's runs early on Saturday, Saturday's does not run
    weekdays = {1, 2, 3, 4, 5}
    assert open_day(sp("2026-12-05 00:00"), "23:50", weekdays) == date(2026, 12, 4)
    assert open_day(sp("2026-12-06 00:00"), "23:50", weekdays) is None
    assert open_day(sp("2026-12-05 06:15"), "06:15", weekdays) is None


def test_Should_CountRealTime_When_DaylightSavingStartsInsideTheWindow():
    """Lisbon moves from 01:00 to 02:00 on 2026-03-29: 23:30 to 03:15 is 2h45 of real time."""
    lisbon = ZoneInfo("Europe/Lisbon")
    now = datetime(2026, 3, 29, 3, 15, tzinfo=lisbon)
    assert open_day(now, "23:30", None) == date(2026, 3, 28)


# ---- editions ----------------------------------------------------------------------------


def test_Should_GroupCategoriesByTimeWithCalendarsInTheDefault_When_SomeHaveTheirOwn(tmp_path):
    cfg = make_config(tmp_path, schedule={"time": "6:15", "categories": {"tech": "20:00"}})
    assert editions(cfg) == [
        Edition("06:15", ["markets"], default=True, calendars=True),
        Edition("20:00", ["tech"], default=False, calendars=False),
    ]


def test_Should_GiveTheCalendarsToTheEarliest_When_NoCategoryUsesTheDefaultTime(tmp_path):
    own = {"markets": "20:00", "tech": "07:00"}
    cfg = make_config(tmp_path, schedule={"time": "06:15", "categories": own})
    assert [(e.time, e.default, e.calendars) for e in editions(cfg)] == [
        ("07:00", False, True),
        ("20:00", False, False),
    ]


def test_Should_LeaveOutADisabledCategory_When_ItKeepsItsOwnTime(tmp_path):
    cfg = make_config(
        tmp_path,
        schedule={"time": "06:15", "categories": {"tech": "20:00"}},
        profiles={"enabled": ["markets"]},
    )
    assert editions(cfg) == [Edition("06:15", ["markets"], default=True, calendars=True)]


# ---- run --scheduled ---------------------------------------------------------------------


class Runs(list):
    """The pipeline runs `run --scheduled` asked for (their keyword arguments), without running.
    `outcomes` gives the next ones a status, or an exception to raise; "ok" when empty."""

    def __init__(self) -> None:
        super().__init__()
        self.outcomes: list = []


@pytest.fixture
def ran(monkeypatch) -> Runs:
    calls = Runs()

    async def fake_run(cfg, **kwargs):
        calls.append(kwargs)
        outcome = calls.outcomes.pop(0) if calls.outcomes else "ok"
        if isinstance(outcome, Exception):
            raise outcome
        stats = RunStats(run_id="r", started_at=datetime.now(UTC), window_hours=24, status=outcome)
        return pipeline.RunResult(stats=stats)

    monkeypatch.setattr(pipeline, "run", fake_run)
    return calls


def herald_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "herald"]


def two_editions(tmp_path, **own):
    """markets at the default 06:15, tech at its own time (20:00 unless given)."""
    return make_config(tmp_path, schedule={"time": "06:15", "categories": {"tech": "20:00", **own}})


def test_Should_RunEveryDueEditionInTimeOrder_When_TwoAreDueAtTheSameCall(tmp_path, ran):
    cfg = two_editions(tmp_path, tech="07:00")

    # the machine was off until 08:00: both slots are still due, the earlier one first
    assert run_scheduled(cfg, now=sp("2026-12-02 08:00")) == 0
    assert [(r["edition"], r["only_profiles"], r["calendars"], r["day"]) for r in ran] == [
        (None, ["markets"], True, date(2026, 12, 2)),
        ("07:00", ["tech"], False, date(2026, 12, 2)),
    ]
    # exactly once a day per category
    assert run_scheduled(cfg, now=sp("2026-12-02 08:15")) == 0
    assert len(ran) == 2
    assert run_scheduled(cfg, now=sp("2026-12-03 06:15")) == 0
    assert [r["edition"] for r in ran[2:]] == [None]


def test_Should_RunEverythingAsOnePlainRun_When_NoCategoryHasItsOwnTime(tmp_path, ran):
    cfg = make_config(tmp_path, schedule={"time": "06:15"})

    run_scheduled(cfg, now=sp("2026-12-02 06:15"))
    run_scheduled(cfg, now=sp("2026-12-02 06:30"))

    assert [(r["only_profiles"], r["edition"], r["calendars"]) for r in ran] == [(None, None, True)]


def test_Should_NotRunTheDefaultEditionAgain_When_ItsTimeChangesAfterItRan(tmp_path, ran):
    """`schedule set 06:00` at 07:30, after the 06:15 edition went out: nothing re-runs, so
    nothing is overwritten or sent twice."""
    cfg = two_editions(tmp_path)
    run_scheduled(cfg, now=sp("2026-12-02 06:15"))

    cfg.schedule.time = "06:00"
    for stamp in ("07:30", "07:45", "08:45"):
        assert run_scheduled(cfg, now=sp(f"2026-12-02 {stamp}")) == 0

    assert [r["only_profiles"] for r in ran] == [["markets"]]


def test_Should_NotRunACategoryAgain_When_MovedLaterAfterItRan(tmp_path, ran):
    cfg = two_editions(tmp_path, tech="07:00")
    run_scheduled(cfg, now=sp("2026-12-02 07:00"))

    cfg.schedule.categories["tech"] = "20:00"
    assert run_scheduled(cfg, now=sp("2026-12-02 20:00")) == 0

    assert [r["only_profiles"] for r in ran] == [["markets"], ["tech"]]  # both at 07:00 only
    assert run_scheduled(cfg, now=sp("2026-12-03 20:00")) == 0  # the next day, at its new time
    assert ran[-1]["only_profiles"] == ["tech"] and ran[-1]["edition"] == "20:00"


def test_Should_RunACategoryAtItsNewTime_When_MovedBeforeItRan(tmp_path, ran):
    cfg = two_editions(tmp_path)
    run_scheduled(cfg, now=sp("2026-12-02 06:15"))

    cfg.schedule.categories["tech"] = "11:00"
    assert run_scheduled(cfg, now=sp("2026-12-02 10:45")) == 0
    assert run_scheduled(cfg, now=sp("2026-12-02 11:00")) == 0
    assert run_scheduled(cfg, now=sp("2026-12-02 20:00")) == 0

    assert [(r["only_profiles"], r["edition"]) for r in ran] == [
        (["markets"], None),
        (["tech"], "11:00"),
    ]


def test_Should_NameItByTheCurrentTime_When_ACategoryMovesIntoASlotThatAlreadyRan(tmp_path, ran):
    """The 06:15 edition wrote <date>.<lang>.md; tech, moved to 06:15 before its own run, goes
    out at the next call under its own name instead of overwriting it."""
    cfg = two_editions(tmp_path)
    run_scheduled(cfg, now=sp("2026-12-02 06:15"))
    out = cfg.path(cfg.data_dir) / "briefings"
    out.mkdir(parents=True)
    (out / "2026-12-02.pt-BR.md").write_text("the 06:15 edition")

    cfg.schedule.categories["tech"] = "06:15"
    assert run_scheduled(cfg, now=sp("2026-12-02 07:00")) == 0

    assert (ran[-1]["only_profiles"], ran[-1]["edition"]) == (["tech"], "07:00")
    assert ran[-1]["calendars"] is False  # the 06:15 edition carried them already


def test_Should_SendTheCalendarsOnce_When_TheCarrierChangesAfterTheyWentOut(tmp_path, ran):
    cfg = two_editions(tmp_path)
    run_scheduled(cfg, now=sp("2026-12-02 06:15"))

    # no category at the default time any more: the 20:00 edition would carry the calendars
    cfg.schedule.categories["markets"] = "21:00"
    run_scheduled(cfg, now=sp("2026-12-02 20:00"))

    assert [(r["only_profiles"], r["calendars"]) for r in ran] == [
        (["markets"], True),
        (["tech"], False),
    ]


@pytest.mark.parametrize("failure", ["error", RuntimeError("provider down")])
def test_Should_RetryOnceThenWaitForTomorrow_When_AnEditionFails(tmp_path, ran, failure):
    cfg = two_editions(tmp_path)
    ran.outcomes += [failure, failure]

    assert run_scheduled(cfg, now=sp("2026-12-02 06:15")) == 1
    assert run_scheduled(cfg, now=sp("2026-12-02 06:30")) == 1  # the one retry
    assert run_scheduled(cfg, now=sp("2026-12-02 06:45")) == 0  # given up for the day
    assert run_scheduled(cfg, now=sp("2026-12-03 06:15")) == 0  # back the next day

    assert [r["day"] for r in ran] == [date(2026, 12, 2)] * 2 + [date(2026, 12, 3)]
    assert all(r["calendars"] for r in ran)


def test_Should_CountItDone_When_TheRetrySucceeds(tmp_path, ran):
    cfg = two_editions(tmp_path)
    ran.outcomes += ["error"]

    for stamp in ("06:15", "06:30", "06:45", "07:00"):
        run_scheduled(cfg, now=sp(f"2026-12-02 {stamp}"))

    assert len(ran) == 2


def test_Should_LogOneLineAndLeaveTheSlotPending_When_AnotherScheduledRunHoldsTheLock(
    tmp_path, ran, caplog
):
    cfg = make_config(tmp_path, schedule={"time": "06:15"})
    with caplog.at_level(logging.INFO, logger="herald"):
        with lock(cfg.path(cfg.data_dir) / LOCK_FILE) as held:
            assert held
            assert run_scheduled(cfg, now=sp("2026-12-02 06:15")) == 0
    assert ran == []
    (line,) = herald_lines(caplog)
    assert line.startswith("busy: another scheduled run is still going")

    assert run_scheduled(cfg, now=sp("2026-12-02 06:30")) == 0  # released: it runs now
    assert len(ran) == 1


def test_Should_LogNotDueOnceAnHourWithTheNextEdition_When_NothingIsDue(tmp_path, ran, caplog):
    cfg = make_config(tmp_path, schedule={"time": "06:15", "categories": {"tech": "20:00"}})
    with caplog.at_level(logging.INFO, logger="herald"):
        for stamp in ("10:00", "10:15", "10:45", "11:00", "11:15"):
            assert run_scheduled(cfg, now=sp(f"2026-12-02 {stamp}")) == 0
    assert ran == []
    line = "not due: next edition Wed 2026-12-02 20:00 America/Sao_Paulo; nothing to do"
    assert herald_lines(caplog) == [line, line]  # 10:00 and 11:00


def test_Should_AskForTheDefaultTime_When_ScheduledRunHasNone(tmp_path, ran, capsys):
    cfg = make_config(tmp_path)
    assert run_scheduled(cfg, now=sp("2026-12-02 06:15")) == 2
    assert "`herald schedule set HH:MM`" in capsys.readouterr().err
    assert ran == []


def test_Should_RefuseAtDaysAndProfile_When_Scheduled(tmp_path, ran, capsys):
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"data_dir": str(tmp_path), "schedule": {"time": "06:15"}}))
    for extra in (["--at", "06:15"], ["--days", "1-5"], ["--profile", "markets"]):
        assert main(["--config", str(config), "run", "--scheduled", *extra]) == 2
    assert "leave out --at, --days and --profile" in capsys.readouterr().err
    assert ran == []


def test_Should_RefuseADryRunWithAHint_When_Scheduled(tmp_path, ran, capsys):
    """A dry run records nothing, so it would run again at every call for 3 hours."""
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"data_dir": str(tmp_path), "schedule": {"time": "06:15"}}))

    assert main(["--config", str(config), "run", "--scheduled", "--dry-run"]) == 2

    assert "`herald run --dry-run --profile <category>`" in capsys.readouterr().err
    assert ran == []
    assert parse_args(["--config", "c.json", "--scheduled"]).scheduled  # `run` is the default


def test_Should_RunEveryCategoryInOneRun_When_RunAtIsUsedAfterOptingIn(tmp_path, ran):
    """`run --at` stays as it was, whatever the `schedule` block says."""
    config = tmp_path / "config.json"
    schedule = {"time": "06:15", "categories": {"br-sports": "07:00"}}
    config.write_text(json.dumps({"data_dir": str(tmp_path), "schedule": schedule}))
    now = datetime.now(SP).strftime("%H:%M")

    assert main(["--config", str(config), "run", "--at", now]) == 0
    assert ran == [{"hours": None, "only_profiles": None, "dry_run": False}]


# ---- herald schedule ---------------------------------------------------------------------


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    for name in ("config.example.json", ".env.example"):
        (tmp_path / name).write_text((ROOT / name).read_text())
    (tmp_path / "profiles").symlink_to(ROOT / "profiles")
    (tmp_path / "sources").symlink_to(ROOT / "sources")
    monkeypatch.delenv("HERALD_AI_PROVIDER", raising=False)
    cfg = str(tmp_path / "config.json")
    assert main(["--config", cfg, "init", "--provider", "none", "--categories", "br"]) == 0
    return tmp_path


def schedule(workdir: Path) -> dict:
    return json.loads((workdir / "config.json").read_text())["schedule"]


def test_Should_SaveTheDefaultTimeCategoryTimesAndDays_When_UsingScheduleCommands(workdir):
    cfg = str(workdir / "config.json")

    assert main(["--config", cfg, "schedule", "set", "6:15"]) == 0
    assert main(["--config", cfg, "schedule", "set", "sports", "07:00"]) == 0  # every one in it
    assert main(["--config", cfg, "schedule", "set", "br-markets", "20:00"]) == 0
    assert main(["--config", cfg, "schedule", "reset", "us-sports", "eu-sports"]) == 0
    assert main(["--config", cfg, "schedule", "days", "1-5"]) == 0

    saved = schedule(workdir)
    assert saved["time"] == "06:15" and saved["days"] == "1-5"
    assert saved["categories"] == {
        "br-sports": "07:00",
        "latam-sports": "07:00",
        "oceania-sports": "07:00",
        "br-markets": "20:00",
    }
    assert saved["skip_non_business_days"] is False  # the rest of the block stays

    assert main(["--config", cfg, "schedule", "days", "all"]) == 0
    assert "days" not in schedule(workdir)
    times = {e.time: e.profiles for e in editions(load_config(cfg))}
    assert times["07:00"] == ["br-sports"] and times["20:00"] == ["br-markets"]
    assert "br-politics" in times["06:15"]


def test_Should_ShowEveryCategoryWithItsTime_When_ScheduleHasNoAction(workdir, capsys):
    cfg = str(workdir / "config.json")
    main(["--config", cfg, "schedule", "set", "06:15"])
    main(["--config", cfg, "schedule", "set", "br-sports", "us-sports", "07:00"])
    main(["--config", cfg, "schedule", "days", "1-5"])
    capsys.readouterr()

    assert main(["--config", cfg, "schedule"]) == 0

    lines = [line.split() for line in capsys.readouterr().out.splitlines() if line.strip()]
    rows = {words[0]: words[1:] for words in lines}
    assert rows["category"] == ["on/off", "time", "days"]
    assert rows["br-markets"] == ["on", "06:15", "(default)", "1-5"]
    assert rows["br-sports"] == ["on", "07:00", "1-5"]
    assert rows["us-sports"] == ["off", "07:00", "-"]  # off: its time waits, on no day


def test_Should_SayNothingIsScheduled_When_ThereIsNoDefaultTime(workdir, capsys):
    """Every row said `every day`, even the categories that were off (#205)."""
    cfg = str(workdir / "config.json")
    main(["--config", cfg, "schedule", "set", "br-sports", "07:00"])
    capsys.readouterr()

    assert main(["--config", cfg, "schedule"]) == 0

    out = capsys.readouterr().out
    rows = {line.split()[0]: line.split()[1:] for line in out.splitlines() if line.strip()}
    assert rows["br-markets"] == ["on", "-", "(default)", "not", "scheduled"]
    assert rows["br-sports"] == ["on", "07:00", "not", "scheduled"]  # `run --scheduled` stops too
    assert rows["us-sports"] == ["off", "-", "(default)", "-"]
    assert "every day" not in out
    assert "nothing is scheduled: no default time yet" in out


def test_Should_KeepTheTimeOfADisabledCategory_When_ItIsSetAndTurnedBackOn(workdir, capsys):
    cfg = str(workdir / "config.json")
    main(["--config", cfg, "schedule", "set", "06:15"])
    capsys.readouterr()

    assert main(["--config", cfg, "schedule", "set", "us-sports", "21:30"]) == 0
    assert "saved, but off: us-sports" in capsys.readouterr().out
    assert [e.time for e in editions(load_config(cfg))] == ["06:15"]

    main(["--config", cfg, "categories", "add", "us-sports"])
    main(["--config", cfg, "categories", "remove", "us-sports"])
    main(["--config", cfg, "categories", "add", "us-sports"])
    assert {e.time: e.profiles for e in editions(load_config(cfg))}["21:30"] == ["us-sports"]


@pytest.mark.parametrize(
    "argv",
    [
        ["set", "24:00"],
        ["set", "br-sports", "7h"],
        ["set", "br-sports"],
        ["set", "nope", "07:00"],
        ["reset", "nope"],
        ["days", "1-8"],
        ["days", "herald"],  # cron's shell expanded a bare *
        ["set"],
        ["list", "br-sports"],
    ],
)
def test_Should_RefuseAndKeepTheConfig_When_AScheduleValueIsInvalid(workdir, capsys, argv):
    path = workdir / "config.json"
    before = path.read_text()
    capsys.readouterr()

    assert main(["--config", str(path), "schedule", *argv]) == 2

    assert path.read_text() == before
    err = capsys.readouterr().err
    assert err.startswith("error: ") and err.count("\n") == 1


def test_Should_RejectAMalformedTime_When_TheConfigIsLoaded(tmp_path):
    with pytest.raises(ValueError, match="schedule: use HH:MM"):
        make_config(tmp_path, schedule={"time": "06:15", "categories": {"tech": "25:00"}})
    with pytest.raises(ValueError, match="schedule: use cron weekdays"):
        make_config(tmp_path, schedule={"time": "06:15", "days": "mon"})


# ---- files, titles and readers -----------------------------------------------------------


def test_Should_GiveAnEditionItsOwnFileAndTitle_When_ItIsNotTheDefault(tmp_path):
    ctx = make_ctx(tmp_path)
    default = pipeline.stage_render(ctx, [])[1]
    ctx.stats.edition = "20:00"
    md, paths = pipeline.stage_render(ctx, [])
    ctx.dry_run = True
    dry = pipeline.stage_render(ctx, [])[1]

    day = pipeline.local_day(ctx).isoformat()
    assert {p.name for p in default.values()} == {f"{day}.{lang}.md" for lang in default}
    assert {p.name for p in paths.values()} == {f"{day}.2000.{lang}.md" for lang in paths}
    assert {p.name for p in dry.values()} == {f"{day}.2000.{lang}.dry-run.md" for lang in dry}
    assert md["en"].splitlines()[0].endswith(" · 20:00")
    assert " · " not in default["en"].read_text().splitlines()[0]


def test_Should_ListEveryEditionOfTheLatestDayInTimeOrder_When_ReadingBriefings(tmp_path):
    cfg = make_config(tmp_path, schedule={"time": "12:00"})
    out = cfg.path(cfg.data_dir) / "briefings"
    out.mkdir(parents=True)
    for name in (
        "2026-12-01.pt-BR.md",
        "2026-12-02.pt-BR.md",
        "2026-12-02.0700.pt-BR.md",
        "2026-12-02.2000.pt-BR.md",
        "2026-12-02.2000.pt-BR.dry-run.md",
        "2026-12-02.2000.en.md",
    ):
        (out / name).write_text(name)

    found = day_editions(cfg, "pt-BR")

    assert [(e, p.name) for e, p in found] == [
        ("07:00", "2026-12-02.0700.pt-BR.md"),
        (None, "2026-12-02.pt-BR.md"),  # the default edition sorts at schedule.time
        ("20:00", "2026-12-02.2000.pt-BR.md"),
    ]
    assert [p.name for _, p in day_editions(cfg, "pt-BR", "2026-12-01")] == ["2026-12-01.pt-BR.md"]


# ---- whole runs: calendars and no repeats ------------------------------------------------


@pytest.fixture
def pipeline_cfg(tmp_path, monkeypatch):
    """A deployment whose one source feeds both categories, with fake HTTP and AI."""
    (tmp_path / "sources").mkdir()
    source = {
        "id": "infomoney",
        "name": "InfoMoney",
        "type": "rss",
        "status": "ok",
        "tier": 1,
        "lang": "pt-BR",
        "route": ["markets", "tech"],
        "full_text": False,
        "feed_url": "https://feed.test/infomoney",
    }
    (tmp_path / "sources" / "test.yaml").write_text(yaml.safe_dump([source]))

    def fetcher(user_agent, limits):
        transport = httpx.MockTransport(handler)
        f = Fetcher(user_agent, limits, client=httpx.AsyncClient(transport=transport))
        f.respect_robots, f.limits.per_host_interval_s = False, 0
        return f

    async def calendar(ctx, start):
        return [CalendarEvent(date=start, country="BR", kind="rates", title="Copom")]

    monkeypatch.setattr(pipeline, "Fetcher", fetcher)
    monkeypatch.setattr(pipeline, "make_llm", lambda settings: FakeLLM())
    monkeypatch.setattr("herald.calendar.upcoming_events", calendar)
    return make_config(tmp_path, schedule={"time": "06:15", "categories": {"tech": "20:00"}})


def published(cfg) -> dict[str, set[str]]:
    store = Store(cfg.path(cfg.data_dir) / "herald.db")
    rows = store.db.execute("SELECT run_id, canonical_url FROM published").fetchall()
    store.close()
    by_run: dict[str, set[str]] = {}
    for run_id, url in rows:
        by_run.setdefault(run_id, set()).add(url)
    return by_run


async def run_edition(cfg, profiles: list[str], at: str | None, calendars: bool):
    return await pipeline.run(
        cfg,
        hours=24 * 365 * 30,  # the recorded feed is old
        only_profiles=profiles,
        edition=at,
        calendars=calendars,
        day=RUN_DAY,
    )


async def test_Should_NeverRepeatAStory_When_TwoEditionsRunTheSameDay(pipeline_cfg, tmp_path):
    first = await run_edition(pipeline_cfg, ["markets"], None, True)
    second = await run_edition(pipeline_cfg, ["tech"], "20:00", False)

    urls = published(pipeline_cfg)
    assert urls[first.stats.run_id] and urls[second.stats.run_id]
    assert not urls[first.stats.run_id] & urls[second.stats.run_id]
    # without the first edition's history, the second would have picked some of the same
    (tmp_path / "alone").mkdir()
    (tmp_path / "alone" / "sources").symlink_to(tmp_path / "sources")
    alone = make_config(tmp_path / "alone", schedule=pipeline_cfg.schedule.model_dump())
    solo = await run_edition(alone, ["tech"], "20:00", False)
    assert published(alone)[solo.stats.run_id] & urls[first.stats.run_id]

    # the calendars go with the default edition only; each edition keeps its own file
    assert "Copom" in first.markdown["pt-BR"] and "Copom" not in second.markdown["pt-BR"]
    assert first.paths["pt-BR"].name == f"{RUN_DAY}.pt-BR.md"
    assert second.paths["pt-BR"].name == f"{RUN_DAY}.2000.pt-BR.md"
    assert first.paths["pt-BR"].exists() and second.paths["pt-BR"].exists()
    assert second.stats.profiles == ["tech"] and second.stats.edition == "20:00"
    assert second.stats.day == RUN_DAY  # stored with the run, for notify preview
