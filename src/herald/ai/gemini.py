"""Google Gemini via the google-genai SDK."""

from __future__ import annotations

from google import genai
from google.genai import types

from ..config import ModelSettings, require
from .base import Completion, Usage


class GeminiLLM:
    def __init__(self, s: ModelSettings) -> None:
        self.s = s
        self.model = require(s.model, "gemini model")
        self.client = genai.Client(api_key=require(s.api_key, "gemini api_key"))

    async def complete(
        self,
        system: str,
        user: str,
        *,
        json_schema: dict | None = None,
        max_tokens: int | None = None,
        temperature: float | None = None,
    ) -> Completion:
        config = types.GenerateContentConfig(
            system_instruction=system,
            max_output_tokens=max_tokens or self.s.max_tokens,
            temperature=self.s.temperature if temperature is None else temperature,
            response_mime_type="application/json" if json_schema is not None else None,
        )
        resp = await self.client.aio.models.generate_content(
            model=self.model, contents=user, config=config
        )
        meta = resp.usage_metadata
        return Completion(
            text=resp.text or "",
            usage=Usage(
                input_tokens=(meta.prompt_token_count or 0) if meta else 0,
                output_tokens=(meta.candidates_token_count or 0) if meta else 0,
                cached_input_tokens=(meta.cached_content_token_count or 0) if meta else 0,
            ),
            model=self.model,
        )
