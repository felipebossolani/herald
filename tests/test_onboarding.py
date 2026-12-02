"""Onboarding (`herald init`) and category management (`herald categories`)."""

import json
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
