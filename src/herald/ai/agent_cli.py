"""Use a locally installed, signed-in coding-agent CLI as the model: Claude Code or Codex.

Herald runs the unmodified binary as a subprocess, with every tool disabled and an empty
working directory, and reads the reply from its JSON output. It never reads, stores or
forwards the CLI's credentials; usage counts against the operator's own subscription.
Meant for personal deployments: a service that briefs other people should use an API key.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
from typing import Any

from ..config import ModelSettings
from .base import Completion, Usage

_TAIL = 500


def _binary(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise ValueError(f"'{name}' CLI not found on PATH: install it and sign in first")
    return path


async def _run(argv: list[str], stdin: str, timeout: float, cwd: str, env: dict[str, str]) -> str:
    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        cwd=cwd,
        env=env,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(stdin.encode()), timeout)
    except TimeoutError:
        proc.kill()
        await proc.wait()
        raise RuntimeError(f"{os.path.basename(argv[0])} timed out after {timeout:.0f}s") from None
    if proc.returncode != 0:
        detail = (err or out).decode(errors="replace").strip()[-_TAIL:]
        raise RuntimeError(f"{os.path.basename(argv[0])} exited {proc.returncode}: {detail}")
    return out.decode(errors="replace")


class _AgentCLI:
    binary_name = ""

    def __init__(self, s: ModelSettings) -> None:
        self.s = s
        self.model = s.model
        self.binary = _binary(self.binary_name)
        # Empty cwd: no project instructions (CLAUDE.md, AGENTS.md) leak into the prompt.
        self._workdir = tempfile.TemporaryDirectory(prefix="herald-llm-")


# Variables that would switch the CLI off the signed-in subscription (API key, another
# token, a gateway or a cloud provider) or alter the Node runtime.
_CLAUDE_ENV_DROP_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_OAUTH_TOKEN", "CLAUDE_CODE_USE_")
_CLAUDE_ENV_DROP = {"CLAUDE_CODE_API_KEY_FILE_DESCRIPTOR", "NODE_OPTIONS"}


def _claude_env(keep_oauth_token: bool = False) -> dict[str, str]:
    """The parent environment minus overrides. With `keep_oauth_token` (opt-in), the CLI may
    read its own long-lived `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token`: Herald passes
    the inherited variable through untouched and never reads or stores its value."""
    keep = {"CLAUDE_CODE_OAUTH_TOKEN"} if keep_oauth_token else set()
    return {
        k: v
        for k, v in os.environ.items()
        if k in keep or (k not in _CLAUDE_ENV_DROP and not k.startswith(_CLAUDE_ENV_DROP_PREFIXES))
    }


class ClaudeCodeLLM(_AgentCLI):
    """`claude -p` with tools, MCP servers, hooks and customizations turned off."""

    binary_name = "claude"

    async def complete(
        self,
        system: str,
        user: str,
        *,
        json_schema: dict | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Completion:
        argv = [
            self.binary, "-p",
            "--output-format", "json",
            "--model", self.model,
            "--system-prompt", system,
            "--tools", "",
            "--safe-mode",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
        ]  # fmt: skip
        if self.s.effort:
            argv += ["--effort", self.s.effort]
        env = _claude_env(self.s.use_oauth_token_env)
        raw = await _run(argv, user, self.s.timeout_s, self._workdir.name, env)
        return parse_claude_output(raw, self.model)


class CodexLLM(_AgentCLI):
    """`codex exec` in a read-only sandbox with shell, web, apps and plugins disabled."""

    binary_name = "codex"
    _DISABLED = (
        "shell_tool", "unified_exec", "apps", "plugins", "browser_use", "computer_use",
        "image_generation", "multi_agent", "hooks", "view_image",
    )  # fmt: skip

    async def complete(
        self,
        system: str,
        user: str,
        *,
        json_schema: dict | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Completion:
        argv = [
            self.binary, "exec",
            "--json",
            "--ephemeral",
            "--skip-git-repo-check",
            "--ignore-user-config",
            "--ignore-rules",
            "--sandbox", "read-only",
            "--cd", self._workdir.name,
            "-c", "web_search=disabled",
        ]  # fmt: skip
        for feature in self._DISABLED:
            argv += ["--disable", feature]
        if self.model:
            argv += ["--model", self.model]
        if self.s.effort:
            effort = "xhigh" if self.s.effort == "max" else self.s.effort
            argv += ["-c", f"model_reasoning_effort={effort}"]
        # codex exec has no system-prompt flag: the instructions lead the prompt.
        prompt = (
            f"{system}\n\nAnswer from the material below only; do not use tools.\n\n---\n\n{user}"
        )
        raw = await _run(argv, prompt, self.s.timeout_s, self._workdir.name, dict(os.environ))
        return parse_codex_output(raw, self.model)


def parse_claude_output(raw: str, model: str) -> Completion:
    data: dict[str, Any] = json.loads(raw)
    if data.get("is_error") or data.get("subtype") != "success":
        raise RuntimeError(f"claude: {str(data.get('result') or data.get('subtype'))[:_TAIL]}")
    if data.get("stop_reason") == "refusal":
        raise RuntimeError("claude: model refused the request")
    u = data.get("usage") or {}
    cached = u.get("cache_read_input_tokens", 0)
    used = next(iter(data.get("modelUsage") or {}), model)
    return Completion(
        text=data.get("result") or "",
        usage=Usage(
            input_tokens=u.get("input_tokens", 0)
            + u.get("cache_creation_input_tokens", 0)
            + cached,
            output_tokens=u.get("output_tokens", 0),
            cached_input_tokens=cached,
        ),
        model=f"claude-code/{used}",
        cost_usd=0.0,
    )


def parse_codex_output(raw: str, model: str) -> Completion:
    text, usage = "", Usage()
    for line in raw.splitlines():
        if not line.startswith("{"):
            continue
        event = json.loads(line)
        kind = event.get("type")
        if kind in ("error", "turn.failed"):
            msg = event.get("message") or (event.get("error") or {}).get("message") or line
            raise RuntimeError(f"codex: {str(msg)[:_TAIL]}")
        item = event.get("item") or {}
        if kind == "item.completed" and item.get("type") == "agent_message":
            text = item.get("text") or ""
        if kind == "turn.completed":
            u = event.get("usage") or {}
            usage = Usage(
                input_tokens=u.get("input_tokens", 0),
                output_tokens=u.get("output_tokens", 0),  # includes reasoning tokens
                cached_input_tokens=u.get("cached_input_tokens", 0),
            )
    if not text:
        raise RuntimeError("codex: no reply in output")
    return Completion(text=text, usage=usage, model=f"codex/{model or 'default'}", cost_usd=0.0)
