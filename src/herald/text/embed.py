"""Text embeddings: local fastembed, OpenAI-compatible endpoint, or disabled."""

from __future__ import annotations

import logging
import math
import os
from pathlib import Path
from typing import Protocol

import numpy as np

from ..config import EmbeddingsConfig, require
from ..progress import Progress

log = logging.getLogger(__name__)

# Small batches of texts of similar length. On a CPU this is faster than large padded batches
# (37 vs 17 texts/s on 2 vCPUs) and keeps ONNX Runtime's memory arena small.
BATCH_SIZE = 8


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an (n, d) float32 array of L2-normalized vectors."""
        ...


def _normalize(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


CGROUP = Path("/sys/fs/cgroup")


def cpu_budget(cgroup: Path = CGROUP) -> int:
    """CPUs this process may use: its affinity, capped by a cgroup CPU quota (`docker --cpus`).

    ONNX Runtime sizes its thread pool from the host's cores. In a 2-CPU container on a 12-core
    host that is several threads per CPU; they wait on each other and the quota, and a run
    takes several times longer."""
    n = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count() or 1
    try:
        quota, period = (cgroup / "cpu.max").read_text().split()  # cgroup v2
    except (OSError, ValueError):
        try:  # cgroup v1
            quota = (cgroup / "cpu" / "cpu.cfs_quota_us").read_text().strip()
            period = (cgroup / "cpu" / "cpu.cfs_period_us").read_text().strip()
        except OSError:
            return n
    try:
        return n if quota in ("max", "-1") else min(n, max(1, math.ceil(int(quota) / int(period))))
    except ValueError:
        return n


class _NoTokenHint(logging.Filter):
    """The Hugging Face Hub asks anonymous downloads to set HF_TOKEN. The model is public and
    needs no token, so the hint only sends people off to create one."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "HF_TOKEN" not in record.getMessage()


_NO_TOKEN_HINT = _NoTokenHint()


class FastEmbedder:
    def __init__(self, model: str, cache_dir: str | None = None) -> None:
        from fastembed import TextEmbedding  # optional dependency

        logging.getLogger("huggingface_hub.utils._http").addFilter(_NO_TOKEN_HINT)
        # ONNX Runtime's default (a thread per physical core) holds unless the process may use
        # fewer CPUs than the host has
        budget = cpu_budget()
        threads = budget if budget < (os.cpu_count() or budget) else None
        log.info("embeddings: loading %s (%s threads)", model, threads or "default")
        self._model = TextEmbedding(model_name=model, cache_dir=cache_dir, threads=threads)

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        progress = Progress("embed", len(texts), "texts")
        vecs = []
        for vec in self._model.embed([texts[i] for i in order], batch_size=BATCH_SIZE):
            vecs.append(vec)
            progress.advance()
        out = np.empty((len(texts), len(vecs[0])), dtype=np.float32)
        out[order] = vecs  # back to input order
        return _normalize(out)


class OpenAIEmbedder:
    def __init__(self, model: str, base_url: str | None, api_key: str | None) -> None:
        from openai import OpenAI

        self._client = OpenAI(base_url=base_url, api_key=require(api_key, "embeddings.api_key"))
        self._model = model

    def embed(self, texts: list[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        out = []
        progress = Progress("embed", len(texts), "texts")
        for i in range(0, len(texts), 256):
            resp = self._client.embeddings.create(model=self._model, input=texts[i : i + 256])
            out.extend(d.embedding for d in resp.data)
            progress.advance(len(resp.data))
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
