"""OpenAI Chat Completions and compatible gateways (OpenRouter, OpenCode, Ollama, vLLM...)."""

from __future__ import annotations

from openai import AsyncOpenAI, BadRequestError

from ..config import ModelSettings, require
from .base import Completion, Usage

BASE_URLS = {
    "ollama": "http://localhost:11434/v1",
    "openrouter": "https://openrouter.ai/api/v1",
    # OpenCode Go subscription; use https://opencode.ai/zen/v1 for pay-as-you-go Zen.
    "opencode": "https://opencode.ai/zen/go/v1",
}
# OpenRouter app attribution (optional headers; identify the app, not the user).
_OPENROUTER_HEADERS = {
    "HTTP-Referer": "https://github.com/felipebossolani/herald",
    "X-Title": "Herald",
}


class OpenAICompatLLM:
    def __init__(self, s: ModelSettings) -> None:
        self.s = s
        self.model = require(s.model, f"{s.provider} model")
        base_url = s.base_url or BASE_URLS.get(s.provider)
        if s.provider == "ollama":
            api_key = s.api_key if s.api_key and "${" not in s.api_key else "ollama"
        else:
            api_key = s.resolved_api_key()
        headers = _OPENROUTER_HEADERS if s.provider == "openrouter" else None
        self.client = AsyncOpenAI(
            base_url=base_url, api_key=api_key, timeout=s.timeout_s, default_headers=headers
        )
        self._json_ok = s.json_mode

    async def complete(
        self,
        system: str,
        user: str,
        *,
        json_schema: dict | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Completion:
        kwargs: dict = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "max_tokens": max_tokens or self.s.max_tokens,
            "temperature": self.s.temperature if temperature is None else temperature,
        }
        if json_schema is not None and self._json_ok:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            resp = await self.client.chat.completions.create(**kwargs)
        except BadRequestError as e:
            # Some compatible servers reject response_format or temperature; retry plain.
            msg = str(e).lower()
            if "response_format" in msg:
                self._json_ok = False
                kwargs.pop("response_format", None)
            elif "temperature" in msg:
                kwargs.pop("temperature", None)
            elif "max_tokens" in msg:
                kwargs["max_completion_tokens"] = kwargs.pop("max_tokens")
            else:
                raise
            resp = await self.client.chat.completions.create(**kwargs)
        u = resp.usage
        cached = 0
        if u is not None and getattr(u, "prompt_tokens_details", None):
            cached = getattr(u.prompt_tokens_details, "cached_tokens", 0) or 0
        return Completion(
            text=resp.choices[0].message.content or "",
            usage=Usage(
                input_tokens=u.prompt_tokens if u else 0,
                output_tokens=u.completion_tokens if u else 0,
                cached_input_tokens=cached,
            ),
            model=self.model,
        )
