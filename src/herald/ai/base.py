"""LLM protocol, usage accounting and provider factory."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..config import ModelSettings, Price
from ..models import StageUsage


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0


@dataclass
class Completion:
    text: str
    usage: Usage = field(default_factory=Usage)
    model: str = ""
    # Set by subscription-backed providers (no per-token bill): overrides the pricing table.
    cost_usd: float | None = None


class LLM(Protocol):
    model: str

    async def complete(
        self,
        system: str,
        user: str,
        *,
        json_schema: dict | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Completion: ...


class Meter:
    """Accumulates usage per stage and converts to USD with the pricing table."""

    def __init__(self, pricing: dict[str, Price]) -> None:
        self.pricing = pricing
        self.stages: dict[str, StageUsage] = {}

    def record(self, stage: str, c: Completion) -> None:
        s = self.stages.setdefault(stage, StageUsage(model=c.model))
        s.calls += 1
        s.input_tokens += c.usage.input_tokens
        s.output_tokens += c.usage.output_tokens
        s.cached_input_tokens += c.usage.cached_input_tokens
        if s.cost_usd is not None and c.cost_usd is not None:
            s.cost_usd += c.cost_usd
            return
        price = self.pricing.get(c.model)
        if price is None or s.cost_usd is None:
            s.cost_usd = None
            return
        uncached = c.usage.input_tokens - c.usage.cached_input_tokens
        cached_price = price.cached_input if price.cached_input is not None else price.input
        s.cost_usd += (
            uncached * price.input
            + c.usage.cached_input_tokens * cached_price
            + c.usage.output_tokens * price.output
        ) / 1_000_000


_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.M)


def parse_json(text: str) -> Any:
    """Parse a JSON value from a model reply, tolerating code fences and prose."""
    text = _FENCE.sub("", text.strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    for open_c, close_c in (("{", "}"), ("[", "]")):
        start, end = text.find(open_c), text.rfind(close_c)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise ValueError("no JSON found in model reply")


class NoLLM:
    """Stub provider for dry runs: never called by stages that check `enabled`."""

    model = "none"

    async def complete(self, system: str, user: str, **kw: Any) -> Completion:
        raise RuntimeError("LLM provider is 'none'")


def make_llm(s: ModelSettings) -> LLM:
    if s.provider == "none":
        return NoLLM()
    if s.provider in ("openai", "openrouter", "opencode", "ollama"):
        from .openai_compat import OpenAICompatLLM

        return OpenAICompatLLM(s)
    if s.provider == "anthropic":
        from .anthropic import AnthropicLLM

        return AnthropicLLM(s)
    if s.provider in ("claude-code", "codex"):
        from .agent_cli import ClaudeCodeLLM, CodexLLM

        return ClaudeCodeLLM(s) if s.provider == "claude-code" else CodexLLM(s)
    if s.provider == "gemini":
        from .gemini import GeminiLLM

        return GeminiLLM(s)
    raise ValueError(f"unknown provider {s.provider}")
