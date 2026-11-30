"""Source catalog: entries from sources/*.yaml and the selection rules."""

from __future__ import annotations

import glob
from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from .config import Config

Status = Literal["ok", "no_feed", "dead", "scrape_needed", "blocked", "unchecked"]


class SourceSpec(BaseModel):
    id: str
    name: str
    type: str
    site: str | None = None
    feed_url: str | None = None
    status: Status = "unchecked"
    tier: int = 2
    paywall: bool = False
    lang: str = "en"
    country: str | None = None
    state: str | None = None  # Brazilian UF (e.g. RS) for regional and state-level sources
    route: str | list[str] = "auto"
    spectrum: str | None = None
    max_items: int | None = None
    full_text: bool = True
    enabled: bool = True
    official: bool = False
    pinned: bool = False  # status/note set by manual research; validator keeps them unless ok
    options: dict[str, Any] = Field(default_factory=dict)
    note: str | None = None
    checked_at: date | None = None
    last_item_at: date | None = None
    file: str = Field(default="", exclude=True)

    def cap(self, tier_caps: dict[str, int]) -> int:
        return self.max_items or tier_caps.get(str(self.tier), 10)


def load_catalog(cfg: Config) -> list[SourceSpec]:
    specs: list[SourceSpec] = []
    seen: set[str] = set()
    for pattern in cfg.sources.catalog:
        for path in sorted(glob.glob(str(cfg.path(pattern)))):
            data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or []
            for raw in data:
                spec = SourceSpec.model_validate(raw)
                spec.file = Path(path).name
                if spec.id in seen:
                    raise ValueError(f"duplicate source id {spec.id!r} in {path}")
                seen.add(spec.id)
                specs.append(spec)
    return specs


def select_sources(cfg: Config, specs: list[SourceSpec]) -> list[SourceSpec]:
    """Enabled iff explicitly enabled, or (ok/unchecked, tier <= max_tier, not disabled).

    With `sources.states` set, state-tagged sources of other states are skipped and those of
    the followed states are kept whatever their tier."""
    states = {st.upper() for st in cfg.sources.states}
    out = []
    for s in specs:
        if s.id in cfg.sources.enable:
            out.append(s)
            continue
        if s.id in cfg.sources.disable or not s.enabled:
            continue
        if s.status not in ("ok", "unchecked"):
            continue
        followed = bool(states) and bool(s.state) and s.state.upper() in states
        if states and s.state and not followed:
            continue
        if s.tier > cfg.sources.max_tier and not followed:
            continue
        out.append(s)
    return out
