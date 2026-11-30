"""Provider selection, API key fallback and the coding-agent CLI adapters (fake binaries)."""

import json
import os
import stat
from pathlib import Path

import pytest

from herald.ai.agent_cli import ClaudeCodeLLM, CodexLLM, parse_claude_output, parse_codex_output
from herald.ai.base import Completion, Meter, make_llm
from herald.ai.openai_compat import OpenAICompatLLM
from herald.config import AIConfig, ModelSettings, Price

FIX = Path(__file__).parent / "fixtures" / "ai"


def test_Should_FillDefaultModels_When_ProviderHasDefaults():
    ai = AIConfig(
        scoring=ModelSettings(provider="claude-code"),
        enrichment=ModelSettings(provider="anthropic"),
    )
    assert ai.scoring.model == "haiku"
    assert ai.enrichment.model == "claude-opus-5-5"


def test_Should_KeepExplicitModel_When_Set():
    ai = AIConfig(scoring=ModelSettings(provider="anthropic", model="claude-sonnet-5-5"))
    assert ai.scoring.model == "claude-sonnet-5-5"


def test_Should_ReadProviderEnvVar_When_ApiKeyUnsetOrUnresolved(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "or-key")
    assert ModelSettings(provider="openrouter").resolved_api_key() == "or-key"
    assert ModelSettings(provider="openrouter", api_key="${MISSING}").resolved_api_key() == "or-key"
    assert ModelSettings(provider="openrouter", api_key="explicit").resolved_api_key() == "explicit"


def test_Should_RaiseNamingEnvVar_When_NoKeyAnywhere(monkeypatch):
    monkeypatch.delenv("OPENCODE_API_KEY", raising=False)
    with pytest.raises(ValueError, match="OPENCODE_API_KEY"):
        ModelSettings(provider="opencode").resolved_api_key()


@pytest.mark.parametrize(
    ("provider", "base_url"),
    [
        ("openrouter", "https://openrouter.ai/api/v1/"),
        ("opencode", "https://opencode.ai/zen/go/v1/"),
    ],
)
def test_Should_UseGatewayBaseUrl_When_GatewayProvider(provider, base_url):
    llm = make_llm(ModelSettings(provider=provider, model="some/model", api_key="k"))
    assert isinstance(llm, OpenAICompatLLM)
    assert str(llm.client.base_url) == base_url


def test_Should_ParseUsageAndMarkSubscription_When_ClaudeCodeReplies():
    c = parse_claude_output((FIX / "claude_code.json").read_text(), "haiku")
    assert json.loads(c.text) == {"score": 7}
    assert c.model == "claude-code/claude-haiku-5-5"
    assert (c.usage.input_tokens, c.usage.cached_input_tokens, c.usage.output_tokens) == (
        736,
        100,
        9,
    )
    assert c.cost_usd == 0.0


def test_Should_Raise_When_ClaudeCodeReportsError():
    raw = json.dumps({"subtype": "success", "is_error": True, "result": "Not logged in"})
    with pytest.raises(RuntimeError, match="Not logged in"):
        parse_claude_output(raw, "haiku")


def test_Should_ParseLastMessage_When_CodexReplies():
    c = parse_codex_output((FIX / "codex.jsonl").read_text(), "")
    assert json.loads(c.text) == {"score": 7}
    assert c.model == "codex/default"
    assert (c.usage.input_tokens, c.usage.cached_input_tokens) == (20462, 12672)


def test_Should_Raise_When_CodexTurnFails():
    raw = '{"type":"turn.failed","error":{"message":"usage limit reached"}}\n'
    with pytest.raises(RuntimeError, match="usage limit"):
        parse_codex_output(raw, "")


def test_Should_UseOverrideCost_When_CompletionCarriesCost():
    meter = Meter({"claude-code/claude-haiku-5-5": Price(input=1, output=1)})
    meter.record("scoring", Completion(text="", model="claude-code/claude-haiku-5-5", cost_usd=0.0))
    assert meter.stages["scoring"].cost_usd == 0.0


def _fake_cli(tmp_path: Path, name: str, output_file: Path) -> Path:
    """A stand-in binary that records argv/stdin/env and prints a recorded reply."""
    script = tmp_path / name
    script.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$@" > "{tmp_path}/argv"\n'
        f'cat > "{tmp_path}/stdin"\n'
        f'echo "${{ANTHROPIC_API_KEY:-unset}}" > "{tmp_path}/env"\n'
        f'echo "${{CLAUDE_CODE_OAUTH_TOKEN:-unset}}" > "{tmp_path}/oauth"\n'
        f'cat "{output_file}"\n'
    )
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return script


async def test_Should_RunClaudeWithoutToolsOrApiKey_When_ClaudeCodeProvider(tmp_path, monkeypatch):
    _fake_cli(tmp_path, "claude", FIX / "claude_code.json")
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "should-not-leak")
    llm = make_llm(ModelSettings(provider="claude-code", model="haiku", effort="low"))
    assert isinstance(llm, ClaudeCodeLLM)
    c = await llm.complete("SYSTEM RUBRIC", "USER ITEMS")
    argv = (tmp_path / "argv").read_text().splitlines()
    assert argv[:1] == ["-p"]
    assert argv[argv.index("--tools") + 1] == ""
    assert argv[argv.index("--system-prompt") + 1] == "SYSTEM RUBRIC"
    assert "--safe-mode" in argv and "--strict-mcp-config" in argv
    assert argv[argv.index("--effort") + 1] == "low"
    assert (tmp_path / "stdin").read_text() == "USER ITEMS"
    assert (tmp_path / "env").read_text().strip() == "unset"
    assert json.loads(c.text) == {"score": 7}


async def test_Should_PassSetupToken_OnlyWhenOptedIn(tmp_path, monkeypatch):
    _fake_cli(tmp_path, "claude", FIX / "claude_code.json")
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "long-lived")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "still-dropped")
    await make_llm(ModelSettings(provider="claude-code")).complete("S", "U")
    assert (tmp_path / "oauth").read_text().strip() == "unset"
    s = ModelSettings(provider="claude-code", use_oauth_token_env=True)
    await make_llm(s).complete("S", "U")
    assert (tmp_path / "oauth").read_text().strip() == "long-lived"
    assert (tmp_path / "env").read_text().strip() == "unset"


async def test_Should_RunCodexSandboxedWithoutShell_When_CodexProvider(tmp_path, monkeypatch):
    _fake_cli(tmp_path, "codex", FIX / "codex.jsonl")
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    llm = make_llm(ModelSettings(provider="codex", effort="max"))
    assert isinstance(llm, CodexLLM)
    c = await llm.complete("SYSTEM RUBRIC", "USER ITEMS")
    argv = (tmp_path / "argv").read_text().splitlines()
    assert argv[0] == "exec"
    assert argv[argv.index("--sandbox") + 1] == "read-only"
    disabled = {argv[i + 1] for i, a in enumerate(argv) if a == "--disable"}
    assert {"shell_tool", "unified_exec"} <= disabled
    assert "--model" not in argv
    assert "model_reasoning_effort=xhigh" in argv
    stdin = (tmp_path / "stdin").read_text()
    assert stdin.startswith("SYSTEM RUBRIC") and stdin.endswith("USER ITEMS")
    assert json.loads(c.text) == {"score": 7}


async def test_Should_RaiseWithStderr_When_CliExitsNonZero(tmp_path, monkeypatch):
    script = tmp_path / "claude"
    script.write_text("#!/bin/sh\necho 'Invalid API key · Please run /login' >&2\nexit 1\n")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    llm = make_llm(ModelSettings(provider="claude-code", model="haiku"))
    with pytest.raises(RuntimeError, match="/login"):
        await llm.complete("s", "u")
