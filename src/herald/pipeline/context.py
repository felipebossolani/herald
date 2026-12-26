"""RunContext: everything a stage needs, created once per run."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import numpy as np

from ..ai.base import LLM, Meter
from ..catalog import SourceSpec
from ..config import Config
from ..http import Fetcher
from ..models import RunStats
from ..profiles import Profile
from ..store import Store
from ..text.embed import Embedder, cache_key, pack, unpack

log = logging.getLogger(__name__)


@dataclass
class RunContext:
    cfg: Config
    profiles: dict[str, Profile]
    store: Store
    fetcher: Fetcher
    embedder: Embedder | None
    scorer: LLM
    writer: LLM
    meter: Meter
    stats: RunStats
    since: datetime
    now: datetime
    specs: dict[str, SourceSpec] = field(default_factory=dict)
    dry_run: bool = False
    vectors: dict[str, np.ndarray] = field(default_factory=dict)  # item id -> embedding
    profile_vectors: dict[str, np.ndarray] = field(default_factory=dict)
    # calendars and notifiers: their own connection pool, so a heavy fetch never starves
    # delivery; defaults to `fetcher` when the caller builds a single one (tests, preview)
    http: Fetcher = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.http is None:
            self.http = self.fetcher

    @property
    def scoring_enabled(self) -> bool:
        return self.cfg.ai.scoring.provider != "none"

    @property
    def enrichment_enabled(self) -> bool:
        return self.cfg.ai.enrichment.provider != "none"

    def embed(self, texts: list[str]) -> np.ndarray:
        """One vector per text, from the store's cache or the model. New vectors go through the
        cache's encoding too, so a cold and a warm cache give the same numbers."""
        if not texts:
            return np.zeros((0, 1), dtype=np.float32)
        keys = [cache_key(self.embedder, t) for t in texts]
        by_key = dict(zip(keys, texts, strict=True))  # syndicated copies share their text
        blobs = self.store.cached_embeddings(list(by_key))
        hits = list(blobs)
        missing = [k for k in by_key if k not in blobs]
        log.info("embeddings: %d texts, %d cached", len(by_key), len(hits))
        new = {}
        if missing:
            vectors = self.embedder.embed([by_key[k] for k in missing])
            new = dict(zip(missing, pack(vectors), strict=True))
        # An item can only come back while it is inside the window, so a vector unused for longer
        # than that is dead weight
        ttl = timedelta(hours=max(self.stats.window_hours, self.cfg.window_hours))
        self.store.cache_embeddings(hits, new, self.now, ttl)
        blobs |= new
        return unpack([blobs[k] for k in keys])

    def embed_items(self, items: list, text_fn) -> None:
        """Compute embeddings for items not embedded yet, except in a language the model cannot
        read (`FastEmbedder.unread`)."""
        if self.embedder is None:
            return
        unread = getattr(self.embedder, "unread", frozenset())
        todo = [
            i
            for i in items
            if i.id not in self.vectors and i.lang.split("-")[0].lower() not in unread
        ]
        if not todo:
            return
        for item, vec in zip(todo, self.embed([text_fn(i) for i in todo]), strict=True):
            self.vectors[item.id] = vec
