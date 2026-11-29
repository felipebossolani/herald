"""Anthropic Messages API."""

from __future__ import annotations

from anthropic import AsyncAnthropic

from ..config import ModelSettings, require
from .base import Completion, Usage

# Models that accept server-side refusal fallbacks (fallbacks="default").
_FALLBACK_PREFIXES = ("claude-opus-5", "claude-sonnet-5-5", "claude-fable-5")


class AnthropicLLM:
    def __init__(self, s: ModelSettings) -> None:
        self.s = s
        self.model = require(s.model, "anthropic model")
        self.client = AsyncAnthropic(
            api_key=require(s.api_key, "anthropic api_key"),
            base_url=s.base_url or None,
            timeout=s.timeout_s,
        )

    async def complete(
        self,
        system: str,
        user: str,
        *,
        json_schema: dict | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,  # ignored: current Claude models reject sampling params
    ) -> Completion:
        kwargs: dict = {
            "model": self.model,
            "max_tokens": max_tokens or self.s.max_tokens,
            # The system prompt (profile rubric) repeats across batches: mark it cacheable.
            "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            "messages": [{"role": "user", "content": user}],
        }
        if self.s.effort:
            kwargs["output_config"] = {"effort": self.s.effort}
        if self.model.startswith(_FALLBACK_PREFIXES):
            resp = await self.client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs
            )
        else:
            resp = await self.client.messages.create(**kwargs)
        if resp.stop_reason == "refusal":
            raise RuntimeError(f"model declined the request ({resp.stop_details})")
        text = "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")
        u = resp.usage
        cached = (u.cache_read_input_tokens or 0) if u else 0
        created = (u.cache_creation_input_tokens or 0) if u else 0
        return Completion(
            text=text,
            usage=Usage(
                input_tokens=(u.input_tokens + cached + created) if u else 0,
                output_tokens=u.output_tokens if u else 0,
                cached_input_tokens=cached,
            ),
            model=resp.model or self.model,
        )
