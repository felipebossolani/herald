"""Text embeddings: local fastembed, OpenAI-compatible endpoint, or disabled."""

from __future__ import annotations

import logging
from typing import Protocol

import numpy as np

from ..config import EmbeddingsConfig, require

log = logging.getLogger(__name__)


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an (n, d) float32 array of L2-normalized vectors."""
        ...


def _normalize(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


class FastEmbedder:
    def __init__(self, model: str, cache_dir: str | None = None) -> None:
        from fastembed import TextEmbedding  # optional dependency

        self._model = TextEmbedding(model_name=model, cache_dir=cache_dir)

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        return _normalize(np.vstack(list(self._model.embed(texts, batch_size=64))))


class OpenAIEmbedder:
    def __init__(self, model: str, base_url: str | None, api_key: str | None) -> None:
        from openai import OpenAI

        self._client = OpenAI(base_url=base_url, api_key=require(api_key, "embeddings.api_key"))
        self._model = model

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        out = []
        for i in range(0, len(texts), 256):
            resp = self._client.embeddings.create(model=self._model, input=texts[i : i + 256])
            out.extend(d.embedding for d in resp.data)
        return _normalize(np.array(out))


def make_embedder(cfg: EmbeddingsConfig) -> Embedder | None:
    """Build the configured embedder; None means keyword-only mode."""
    if cfg.provider == "none":
        return None
    try:
        if cfg.provider == "fastembed":
            return FastEmbedder(cfg.model, cfg.cache_dir)
        return OpenAIEmbedder(cfg.model, cfg.base_url, cfg.api_key)
    except ImportError:
        log.warning("fastembed not installed (uv sync --extra embed); using keyword-only mode")
        return None
