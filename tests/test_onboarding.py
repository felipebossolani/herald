"""Onboarding (`herald init`) and category management (`herald categories`)."""

import json
import re
from pathlib import Path

import pytest

from herald import onboarding
from herald.cli import main
from herald.config import load_config
from herald.onboarding import all_categories, init, resolve

ROOT = Path(__file__).parent.parent


@pytest.fixture
def workdir(tmp_path, monkeypatch):
    """A deployment directory: example config, .env example, shipped profiles and sources."""
    for name in ("config.example.json", ".env.example"):
        (tmp_path / name).write_text((ROOT / name).read_text())
    (tmp_path / "profiles").symlink_to(ROOT / "profiles")
    (tmp_path / "sources").symlink_to(ROOT / "sources")
    monkeypatch.delenv("HERALD_AI_PROVIDER", raising=False)
    return tmp_path


def _enabled(path: Path) -> list[str]:
    return json.loads(path.read_text())["profiles"]["enabled"]


def test_Should_ExpandRegionsSportsAndNumbers_When_Resolving(workdir):
    cats = all_categories(load_config(workdir / "config.example.json"))
    assert resolve(["sports"], cats) == [
        "br-sports",
        "latam-sports",
        "us-sports",
        "eu-sports",
        "oceania-sports",
    ]
    eu = resolve(["eu"], cats)
    assert "eu-politics" in eu and "eu-sports" in eu and all(c.startswith("eu-") for c in eu)
    assert resolve(["1"], cats) == [resolve(["br"], cats)[0]]
    assert resolve(["br-markets, us-sports br-markets"], cats) == ["br-markets", "us-sports"]
    with pytest.raises(ValueError, match="unknown category"):
        resolve(["nope"], cats)


def test_Should_CreateConfigAndSaveChoices_When_OnboardingInteractively(workdir):
    answers = iter(["claude-code", "br eu-politics sports"])
    out: list[str] = []
    cfg_path = workdir / "config.json"
    assert init(cfg_path, ask=lambda _: next(answers), say=out.append) == 0
    enabled = _enabled(cfg_path)
    assert "br-markets" in enabled and "eu-politics" in enabled and "us-sports" in enabled
    assert "us-markets" not in enabled
    assert "HERALD_AI_PROVIDER=claude-code" in (workdir / ".env").read_text()
    # placeholders are preserved, not expanded
    assert "${HERALD_AI_PROVIDER:-anthropic}" in cfg_path.read_text()
    assert any(line.startswith("sources to fetch:") for line in out)


def test_Should_KeepMarkedCategories_When_EnterPressed(workdir):
    cfg_path = workdir / "config.json"
    answers = iter(["", ""])
    init(cfg_path, ask=lambda _: next(answers), say=lambda _: None)
    example = json.loads((workdir / "config.example.json").read_text())
    assert _enabled(cfg_path) == example["profiles"]["enabled"]
    assert "HERALD_AI_PROVIDER=anthropic" in (workdir / ".env").read_text()


def test_Should_RejectUnknownProvider(workdir):
    with pytest.raises(ValueError, match="unknown provider"):
        init(workdir / "config.json", categories=["br"], provider="gpt", say=lambda _: None)


def test_Should_AddRemoveAndSetCategories_When_UsingCli(workdir, capsys):
    cfg = str(workdir / "config.json")
    assert main(["--config", cfg, "init", "--provider", "none", "--categories", "br-markets"]) == 0
    assert main(["--config", cfg, "categories", "add", "sports"]) == 0
    assert _enabled(workdir / "config.json") == [
        "br-markets",
        "br-sports",
        "latam-sports",
        "us-sports",
        "eu-sports",
        "oceania-sports",
    ]
    assert main(["--config", cfg, "categories", "remove", "us-sports"]) == 0
    assert "us-sports" not in _enabled(workdir / "config.json")
    assert main(["--config", cfg, "categories", "set", "eu"]) == 0
    assert all(c.startswith("eu-") for c in _enabled(workdir / "config.json"))
    capsys.readouterr()
    assert main(["--config", cfg, "categories", "list", "--lang", "en"]) == 0
    listing = capsys.readouterr().out
    assert "Europe" in listing and "[x]" in listing and "[ ]" in listing


def test_Should_RefuseEmptySelection_When_RemovingEverything(workdir, capsys):
    cfg = str(workdir / "config.json")
    main(["--config", cfg, "init", "--provider", "none", "--categories", "br-markets"])
    assert main(["--config", cfg, "categories", "remove", "br-markets"]) == 2
    assert _enabled(workdir / "config.json") == ["br-markets"]


@pytest.mark.parametrize(
    "argv",
    [
        ["init", "--provider", "none", "--categories", "br"],
        ["categories", "add", "sports"],
        ["config", "set", "timezone", "UTC"],
    ],
    ids=["init", "categories", "config"],
)
def test_Should_NameTheFileAndTheUserFlag_When_ConfigIsNotWritable(
    workdir, capsys, monkeypatch, argv
):
    """A config.json mounted into the image but owned by another uid: one line, no traceback.
    (Tests run as root in the image, so the write is refused here rather than by a chmod.)"""
    cfg = workdir / "config.json"
    cfg.write_text((workdir / "config.example.json").read_text())

    def refused(path, raw):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(onboarding, "write_config", refused)
    assert main(["--config", str(cfg), *argv]) == 2
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and err.startswith("error: permission denied on ")
    assert str(cfg) in err and '--user "$(id -u):$(id -g)"' in err


def test_Should_AskToInit_When_ConfigMissing(workdir, capsys):
    assert main(["--config", str(workdir / "config.json"), "categories", "list"]) == 2
    assert "herald init" in capsys.readouterr().err


@pytest.fixture
def no_profiles(tmp_path, monkeypatch):
    """A folder with only the config examples, like a volume mounted next to the image."""
    for name in ("config.example.json", ".env.example"):
        (tmp_path / name).write_text((ROOT / name).read_text())
    monkeypatch.delenv("HERALD_AI_PROVIDER", raising=False)
    return tmp_path.resolve()


def test_Should_NameProfilesDir_When_InitFindsNoCategories(no_profiles, capsys):
    cfg = str(no_profiles / "config.json")
    assert main(["--config", cfg, "init", "--provider", "none", "--categories", "br"]) == 2
    err = capsys.readouterr().err
    assert f"{no_profiles / 'profiles'} does not exist" in err
    assert "`profiles.dir`" in err and "choose at least one" not in err


@pytest.mark.parametrize("action", ["list", "set"])
def test_Should_NameProfilesDir_When_CategoriesFolderIsEmpty(no_profiles, capsys, action):
    cfg = no_profiles / "config.json"
    cfg.write_text((no_profiles / "config.example.json").read_text())
    (no_profiles / "profiles").mkdir()
    (no_profiles / "profiles" / "_shared.md").write_text("not a category\n")
    assert main(["--config", str(cfg), "categories", action, "br"]) == 2
    err = capsys.readouterr().err
    assert f"{no_profiles / 'profiles'} has no category profiles" in err
    assert "`profiles.dir`" in err


def _raw(path: Path) -> dict:
    return json.loads(path.read_text())


def test_Should_SetLanguagesChannelsAndTimezone_When_UsingConfigSet(workdir, capsys):
    cfg_path = workdir / "config.json"
    cfg = str(cfg_path)
    main(["--config", cfg, "init", "--provider", "none", "--categories", "br"])
    keys = list(_raw(cfg_path))

    assert main(["--config", cfg, "config", "set", "languages", "en", "PT-br,es"]) == 0
    assert main(["--config", cfg, "config", "set", "channels", "telegram", "slack"]) == 0
    assert main(["--config", cfg, "config", "set", "timezone", "Europe/Lisbon"]) == 0
    out = capsys.readouterr().out
    assert "languages: en, pt-BR, es (primary en" in out and "channels: telegram, slack" in out

    raw = _raw(cfg_path)
    assert raw["output"] == {"languages": ["en", "pt-BR", "es"], "primary": "en"}
    assert raw["timezone"] == "Europe/Lisbon"
    assert {n["type"] for n in raw["notifiers"] if n["enabled"]} == {"telegram", "slack"}
    # a channel only delivers languages that are written, so every channel gets them all
    assert all(n["languages"] == ["en", "pt-BR", "es"] for n in raw["notifiers"])
    # the raw JSON is edited: placeholders and key order survive, and the config still loads
    assert list(raw) == keys
    assert raw["notifiers"][0]["bot_token"] == "${TELEGRAM_BOT_TOKEN}"
    assert "${HERALD_AI_PROVIDER:-anthropic}" in cfg_path.read_text()
    loaded = load_config(cfg_path)
    assert loaded.timezone == "Europe/Lisbon" and loaded.output.primary == "en"

    assert main(["--config", cfg, "config", "set", "channels", "none"]) == 0
    assert not any(n["enabled"] for n in _raw(cfg_path)["notifiers"])


@pytest.mark.parametrize(
    ("key", "value", "message"),
    [
        ("languages", "klingon", "unknown language 'klingon'"),
        ("channels", "fax", "unknown channel 'fax'"),
        ("timezone", "Mars/Olympus_Mons", "unknown time zone 'Mars/Olympus_Mons'"),
        ("timezone", "../../etc/passwd", "unknown time zone"),
    ],
)
def test_Should_RefuseAndKeepTheConfig_When_ConfigSetValueIsUnknown(
    workdir, capsys, key, value, message
):
    cfg_path = workdir / "config.json"
    main(["--config", str(cfg_path), "init", "--provider", "none", "--categories", "br"])
    before = cfg_path.read_text()
    assert main(["--config", str(cfg_path), "config", "set", key, value]) == 2
    assert message in capsys.readouterr().err
    assert cfg_path.read_text() == before


def test_Should_NameTheMissingBlock_When_ConfigHasNoNotifierOfThatType(workdir, capsys):
    cfg_path = workdir / "config.json"
    main(["--config", str(cfg_path), "init", "--provider", "none", "--categories", "br"])
    raw = _raw(cfg_path)
    raw["notifiers"] = [n for n in raw["notifiers"] if n["type"] != "teams"]
    cfg_path.write_text(json.dumps(raw))
    assert main(["--config", str(cfg_path), "config", "set", "channels", "teams"]) == 2
    assert "no teams block in `notifiers`" in capsys.readouterr().err


def test_Should_SwitchTheProviderAlone_When_TheKeyComesLater(workdir, capsys, monkeypatch):
    cfg_path = workdir / "config.json"
    cfg = str(cfg_path)
    main(["--config", cfg, "init", "--provider", "anthropic", "--categories", "br-markets"])
    monkeypatch.chdir(workdir)

    assert main(["--config", cfg, "config", "set", "provider", "none"]) == 0
    assert "provider: none (HERALD_AI_PROVIDER in .env)" in capsys.readouterr().out
    assert "HERALD_AI_PROVIDER=none" in (workdir / ".env").read_text()
    assert _enabled(cfg_path) == ["br-markets"]  # the categories stay
    assert main(["--config", cfg, "config", "set", "provider", "gpt"]) == 2
    assert "unknown provider 'gpt'" in capsys.readouterr().err


def test_Should_PrintTheFolderPathAndAFreeCheck_When_InitEnds(workdir, capsys, monkeypatch):
    monkeypatch.chdir(workdir)  # the launcher's folder; /app in the Docker image
    monkeypatch.delenv("HERALD_COMMAND", raising=False)
    cfg = str(workdir / "config.json")

    assert main(["--config", cfg, "init", "--provider", "anthropic", "--categories", "br"]) == 0

    out = capsys.readouterr().out
    assert "(HERALD_AI_PROVIDER in .env)" in out and str(workdir) not in out
    assert "`HERALD_AI_PROVIDER=none herald --dry-run` checks the setup for free" in out
    assert "calls the AI provider and spends tokens" in out


@pytest.mark.parametrize("provider", ["anthropic", "none"])
def test_Should_HintTheLaunchersCommand_When_ALauncherNamesIt(
    workdir, capsys, monkeypatch, provider
):
    """The runbook's launchers (Docker or uv) are `./herald`; there is no `herald` on PATH."""
    monkeypatch.setenv("HERALD_COMMAND", "./herald")
    cfg = str(workdir / "config.json")

    assert main(["--config", cfg, "init", "--provider", provider, "--categories", "br"]) == 0

    out = capsys.readouterr().out
    assert "./herald --dry-run`" in out
    assert " herald --dry-run" not in out and "`herald --dry-run" not in out


@pytest.mark.parametrize(
    "argv",
    [
        ["schedule"],
        ["schedule", "set"],
        ["schedule", "reset"],
        ["schedule", "days"],
        ["schedule", "list", "x"],
        ["schedule", "set", "us-sports", "07:00"],  # off, and no default time yet
        ["categories", "add", "nope"],
        ["run", "--scheduled"],
        ["run", "--scheduled", "--at", "06:15"],
        ["run", "--scheduled", "--dry-run"],
        ["notify", "preview", "--channel", "telegram"],  # no stored briefing
        ["--config", "missing.json", "schedule"],
        ["--config", "missing.json", "categories", "list"],
        ["--config", "missing.json", "config", "set", "languages", "en"],
    ],
    ids=" ".join,
)
def test_Should_NameTheLauncher_When_AnyHintSuggestsACommand(workdir, capsys, monkeypatch, argv):
    """`herald schedule set HH:MM` failed on an install whose command is `./herald` (#205)."""
    cfg = str(workdir / "config.json")
    main(["--config", cfg, "init", "--provider", "none", "--categories", "br"])
    capsys.readouterr()
    monkeypatch.setenv("HERALD_COMMAND", "./herald")

    main(["--config", cfg, *argv])

    shown = "".join(capsys.readouterr())
    assert "./herald" in shown
    assert not re.search(r"(?<!\./)\bherald (schedule|init|categories|run)\b", shown), shown


def test_Should_ListReadableRunsWithKindAndCategories_When_RunsIsCalled(workdir, capsys):
    from herald.store import Store

    cfg = str(workdir / "config.json")
    main(["--config", cfg, "init", "--provider", "none", "--categories", "br"])
    store = Store(workdir / "data" / "herald.db")
    runs = (
        ("r-sports", 10, False, ["br-sports", "us-sports"]),  # an edition of `run --scheduled`
        ("r-real", 9, False, []),
        ("r-dry", 2, True, []),
    )
    for run_id, hour, dry, profiles in runs:
        start = f"2026-12-01T{hour:02d}:10:00+00:00"
        end = f"2026-12-01T{hour:02d}:22:05+00:00"
        stats = {"started_at": start, "finished_at": end, "status": "ok", "dry_run": dry}
        store.save_run(run_id, {**stats, "profiles": profiles})
    store.close()
    capsys.readouterr()

    assert main(["--config", cfg, "runs"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("started (America/Sao_Paulo)") and lines[0].endswith("categories")
    assert lines[1].split()[-2:] == ["r-sports", "br-sports,us-sports"]
    assert lines[2].split() == [
        "2026-12-01", "06:10", "12m", "05s", "ok", "run", "r-real",
        "all", "enabled",
    ]  # fmt: skip
    assert lines[3].split() == [
        "2026-11-30", "23:10", "12m", "05s", "ok", "dry", "run", "r-dry", "all", "enabled",
    ]  # fmt: skip
    assert main(["--config", cfg, "runs", "--json"]) == 0
    rows = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert [(r["id"], r["dry_run"]) for r in rows] == [("r-sports", 0), ("r-real", 0), ("r-dry", 1)]
    assert rows[0]["profiles"] == ["br-sports", "us-sports"] and rows[1]["profiles"] == []
