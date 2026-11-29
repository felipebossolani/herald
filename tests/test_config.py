import json

import pytest

from herald.config import interpolate, load_config, require


def test_Should_ExpandVarsAndDefaults_When_Interpolating(monkeypatch):
    monkeypatch.setenv("HERALD_X", "abc")
    monkeypatch.delenv("HERALD_MISSING", raising=False)
    out = interpolate(
        {"a": "${HERALD_X}", "b": ["${HERALD_MISSING:-dflt}"], "c": "${HERALD_MISSING}"}
    )
    assert out == {"a": "abc", "b": ["dflt"], "c": "${HERALD_MISSING}"}


def test_Should_RaiseClearError_When_RequiredValueUnresolved():
    with pytest.raises(ValueError, match="telegram bot_token"):
        require("${TELEGRAM_BOT_TOKEN}", "telegram bot_token")


def test_Should_LoadDotenvNextToConfig(tmp_path, monkeypatch):
    monkeypatch.delenv("HERALD_TEST_KEY", raising=False)
    (tmp_path / ".env").write_text("HERALD_TEST_KEY=from-dotenv\n")
    (tmp_path / "config.json").write_text(
        json.dumps({"ai": {"scoring": {"provider": "openai", "api_key": "${HERALD_TEST_KEY}"}}})
    )
    cfg = load_config(tmp_path / "config.json")
    assert cfg.ai.scoring.api_key == "from-dotenv"
    assert cfg.base_dir == tmp_path.resolve()


def test_Should_ValidateExampleConfig():
    from pathlib import Path

    cfg = load_config(Path(__file__).parent.parent / "config.example.json")
    assert cfg.output.languages == ["pt-BR", "en"]
