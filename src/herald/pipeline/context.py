"""RunContext: everything a stage needs, created once per run."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

import numpy as np

from ..ai.base import LLM, Meter
from ..catalog import SourceSpec
from ..config import Config
from ..http import Fetcher
from ..models import RunStats
from ..profiles import Profile
from ..store import Store
from ..text.embed import Embedder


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
    day: date | None = None  # the briefing's day; default: `now` in the config's time zone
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

    def embed_items(self, items: list, text_fn) -> None:
        """Compute and cache embeddings for items not embedded yet."""
        if self.embedder is None:
            return
        todo = [i for i in items if i.id not in self.vectors]
        if not todo:
            return
        texts = [text_fn(i) for i in todo]
        unique = list(dict.fromkeys(texts))  # syndicated copies share their text
        by_text = dict(zip(unique, self.embedder.embed(unique), strict=True))
        for item, text in zip(todo, texts, strict=True):
            self.vectors[item.id] = by_text[text]
