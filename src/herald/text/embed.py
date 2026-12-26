"""Text embeddings: local fastembed, OpenAI-compatible endpoint, or disabled."""

from __future__ import annotations

import hashlib
import logging
import math
import os
from importlib.metadata import version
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
    # everything besides the text that decides the vector; part of the cache key
    cache_id: str

    def embed(self, texts: list[str]) -> np.ndarray:
        """Return an (n, d) float32 array of L2-normalized vectors."""
        ...


def _normalize(m: np.ndarray) -> np.ndarray:
    m = np.asarray(m, dtype=np.float32)
    norms = np.linalg.norm(m, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return m / norms


def cache_key(embedder: Embedder, text: str) -> bytes:
    """Key of a text's cached vector; the exact text the model gets, not a cleaned-up one."""
    return hashlib.blake2b(f"{embedder.cache_id}\0{text}".encode(), digest_size=16).digest()


def pack(vectors: np.ndarray) -> list[bytes]:
    """Vectors as stored in the cache: half precision, 2 bytes a dimension."""
    return [v.tobytes() for v in vectors.astype(np.float16)]


def unpack(blobs: list[bytes]) -> np.ndarray:
    return _normalize(np.stack([np.frombuffer(b, dtype=np.float16) for b in blobs]))


CGROUP = Path("/sys/fs/cgroup")

# Threads when no CPU quota is visible. A limit on a parent cgroup (Docker inside a container,
# many LXC/OpenVZ VPSes) can't be seen, and a thread per host core then runs several times
# slower. 1,000 texts on a 12-core host (#179), seconds for 2/4/6/8/12 threads: 20.6/12.9/10.4/
# 11.9/12.2 with every CPU, 20.7/27.3/35.5/52.7/87.2 under a 2-CPU limit; 4 stays close to the
# best in both.
MAX_THREADS = 4


def cpu_quota(cgroup: Path = CGROUP) -> int | None:
    """CPUs allowed by this process's cgroup CPU quota (`docker --cpus`), None when unlimited."""
    try:
        quota, period = (cgroup / "cpu.max").read_text().split()  # cgroup v2
    except (OSError, ValueError):
        try:  # cgroup v1
            quota = (cgroup / "cpu" / "cpu.cfs_quota_us").read_text().strip()
            period = (cgroup / "cpu" / "cpu.cfs_period_us").read_text().strip()
        except OSError:
            return None
    try:
        return None if quota in ("max", "-1") else max(1, math.ceil(int(quota) / int(period)))
    except ValueError:
        return None


def embed_threads(configured: int | None = None, cgroup: Path = CGROUP) -> tuple[int, str]:
    """ONNX Runtime threads, and why: `embeddings.threads`, else the CPUs this process may use
    (its affinity, capped by a visible cgroup quota), else at most MAX_THREADS.

    ONNX Runtime's own default is a thread per host core. With fewer CPUs than that, the
    threads wait on each other and the quota, and a run takes several times longer."""
    if configured:
        return configured, "embeddings.threads"
    cpus = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    cpus = cpus or 1
    quota = cpu_quota(cgroup)
    if quota is not None:
        return min(cpus, quota), "CPU quota" if quota < cpus else "CPU affinity"
    if cpus <= MAX_THREADS:
        return cpus, "CPU affinity"
    return MAX_THREADS, f"no CPU quota visible, capped at {MAX_THREADS}"


class _NoTokenHint(logging.Filter):
    """The Hugging Face Hub asks anonymous downloads to set HF_TOKEN. The model is public and
    needs no token, so the hint only sends people off to create one."""

    def filter(self, record: logging.LogRecord) -> bool:
        return "HF_TOKEN" not in record.getMessage()


_NO_TOKEN_HINT = _NoTokenHint()


# Catalog languages the default local model was not trained on. Their vectors say little about
# the text: 5% of the pairs of unrelated BBC and Fana headlines in Amharic score 0.86 or more,
# the clustering threshold, against none of the pairs in Arabic, Hebrew or Turkish. Such items are
# routed and clustered by their words, as without embeddings.
UNREAD_LANGUAGES = frozenset({"am", "sw"})


class FastEmbedder:
    unread = UNREAD_LANGUAGES

    def __init__(
        self, model: str, cache_dir: str | None = None, threads: int | None = None
    ) -> None:
        # ONNX Runtime ships Microsoft's telemetry, which on import writes a persistent device id
        # under ~/.cache/Microsoft/DeveloperTools/.onnxruntime/; this turns it off (#185)
        os.environ.setdefault("ORT_DISABLE_TELEMETRY", "1")
        from fastembed import TextEmbedding  # optional dependency; imports onnxruntime

        logging.getLogger("huggingface_hub.utils._http").addFilter(_NO_TOKEN_HINT)
        n, why = embed_threads(threads)
        log.info("embeddings: loading %s (%d threads: %s)", model, n, why)
        # pooling, prefixes and the model file are fastembed's choice, per release
        self.cache_id = f"fastembed {version('fastembed')} {model}"
        self._model = TextEmbedding(model_name=model, cache_dir=cache_dir, threads=n)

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
        self.cache_id = f"openai {base_url} {model}"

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
            return FastEmbedder(cfg.model, cfg.cache_dir, cfg.threads)
        return OpenAIEmbedder(cfg.model, cfg.base_url, cfg.api_key)
    except ImportError:
        log.warning("fastembed not installed (uv sync --extra embed); using keyword-only mode")
        return None
