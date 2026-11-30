import json
import logging

import pytest

from herald import config
from herald.config import DigestConfig, interpolate, load_config, require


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


def test_Should_ReadSectionOrder_When_ConfigUsesNewKey():
    cfg = DigestConfig.model_validate({"section_order": ["br-markets", "us-markets"]})
    assert cfg.section_order == ["br-markets", "us-markets"]


def test_Should_ReadLegacyProfileOrderOnceWithWarning_When_ConfigUsesOldKey(monkeypatch, caplog):
    monkeypatch.setattr(config, "_warned_profile_order", False)
    with caplog.at_level(logging.WARNING, logger="herald.config"):
        first = DigestConfig.model_validate({"profile_order": ["br-markets"]})
        second = DigestConfig.model_validate({"profile_order": ["us-markets"]})
    assert first.section_order == ["br-markets"]
    assert second.section_order == ["us-markets"]
    warnings = [r for r in caplog.records if "profile_order is deprecated" in r.getMessage()]
    assert len(warnings) == 1


def test_Should_PreferSectionOrder_When_BothKeysPresent(monkeypatch):
    monkeypatch.setattr(config, "_warned_profile_order", True)
    cfg = DigestConfig.model_validate({"section_order": ["new"], "profile_order": ["old"]})
    assert cfg.section_order == ["new"]
