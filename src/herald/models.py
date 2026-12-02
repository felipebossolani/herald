"""Core data model shared by every pipeline stage."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, Field


class Item(BaseModel):
    """One article/post/filing as fetched from a source."""

    id: str = ""
    source_id: str
    source_name: str = ""
    source_type: str
    title: str
    url: str
    canonical_url: str = ""
    published_at: datetime
    author: str | None = None
    lede: str = ""
    text: str | None = None
    lang: str = "en"
    tier: int = 2
    paywall: bool = False
    wire: str | None = None
    spectrum: str | None = None
    meta: dict[str, Any] = Field(default_factory=dict)
    # filled by stages
    profiles: list[str] = Field(default_factory=list)
    relevance: dict[str, float] = Field(default_factory=dict)
    watch_hits: list[str] = Field(default_factory=list)
    must_keep: bool = False

    @property
    def best_relevance(self) -> float:
        return max(self.relevance.values(), default=0.0)


class Story(BaseModel):
    """A cluster of items reporting the same event."""

    id: str
    primary: Item
    members: list[Item]
    profile: str | None = None
    score: float | None = None
    reason: str | None = None

    @property
    def outlets(self) -> list[str]:
        seen: list[str] = []
        for m in self.members:
            name = m.source_name or m.source_id
            if name not in seen:
                seen.append(name)
        return seen

    @property
    def must_keep(self) -> bool:
        return any(m.must_keep for m in self.members)


class BriefText(BaseModel):
    headline: str
    summary: str
    why_it_matters: str = ""


class SourceRef(BaseModel):
    name: str
    url: str
    paywall: bool = False


class Brief(BaseModel):
    story_id: str
    profile: str
    score: float | None = None
    text: dict[str, BriefText]
    sources: list[SourceRef]
    wire: str | None = None


class CalendarEvent(BaseModel):
    date: date
    time: str | None = None  # "HH:MM" local to tz
    tz: str = "America/Sao_Paulo"
    country: str  # "BR" | "US" | ...
    kind: str
    title: str
    source_url: str | None = None


class SourceOutcome(BaseModel):
    source_id: str
    status: str  # ok | empty | error | skipped
    items: int = 0
    latency_ms: int = 0
    error: str | None = None


class StageUsage(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = 0.0
    model: str = ""


class RunStats(BaseModel):
    run_id: str
    started_at: datetime
    finished_at: datetime | None = None
    window_hours: int
    profiles: list[str] = Field(default_factory=list)  # --profile subset, empty = all
    edition: str | None = None  # HH:MM of a `run --scheduled` edition other than the default
    # the briefing's day in the config's time zone: a scheduled slot's, which can be the day
    # before the run started (a slot near midnight); None in runs stored before it
    day: date | None = None
    status: str = "running"
    funnel: dict[str, int] = Field(default_factory=dict)
    sources: list[SourceOutcome] = Field(default_factory=list)
    ai: dict[str, StageUsage] = Field(default_factory=dict)
    failures: list[str] = Field(default_factory=list)
    spectrum: dict[str, dict[str, int]] = Field(default_factory=dict)
    languages: list[str] = Field(default_factory=list)  # output languages written
    enrichment_calls_per_story: int = 0  # > 1 when the languages were split (output size)
    warnings: list[str] = Field(default_factory=list)  # delivered to nobody, for example
    dry_run: bool = False
    # messages delivered per channel type; None until delivery runs ({}: no channel enabled)
    deliveries: dict[str, int] | None = None

    @property
    def cost_usd(self) -> float | None:
        total = 0.0
        for usage in self.ai.values():
            if usage.cost_usd is None:
                return None
            total += usage.cost_usd
        return total
