"""Configuration: config.json + .env with ${VAR} / ${VAR:-default} interpolation."""

from __future__ import annotations

import json
import logging
import os
import re
from datetime import time
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator

from . import __version__
from .i18n import LANGUAGES

log = logging.getLogger(__name__)
_warned_profile_order = False  # the deprecation warning is logged once per process

_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?::-([^}]*))?\}")


def interpolate(value: Any) -> Any:
    """Expand ${VAR} and ${VAR:-default} in every string leaf.

    Unset variables without a default are left as-is so that disabled blocks
    can reference secrets that are not configured; `require()` flags them
    when the block is actually used.
    """
    if isinstance(value, str):

        def sub(m: re.Match[str]) -> str:
            env = os.environ.get(m.group(1))
            if env not in (None, ""):
                return env
            return m.group(2) if m.group(2) is not None else m.group(0)

        return _VAR.sub(sub, value)
    if isinstance(value, list):
        return [interpolate(v) for v in value]
    if isinstance(value, dict):
        return {k: interpolate(v) for k, v in value.items()}
    return value


def require(value: str | None, what: str) -> str:
    """Return a configured value or raise a clear error."""
    if not value or _VAR.search(value):
        raise ValueError(f"missing configuration: {what} (got {value!r})")
    return value


DEFAULT_USER_AGENT = f"Herald/{__version__} (+https://github.com/felipebossolani/herald)"


def herald_command() -> str:
    """How the user calls Herald, for the commands a hint names: the install runbook's
    launchers set `./herald`."""
    return os.environ.get("HERALD_COMMAND") or "herald"


class RateLimit(BaseModel):
    per_host_interval_s: float = 1.0
    per_host_concurrency: int = 2
    timeout_s: float = 20.0
    # sources fetched at once; also the connection pool size, so requests never queue in it
    max_concurrency: int = Field(default=64, ge=1)


class SourcesConfig(BaseModel):
    catalog: list[str] = Field(default_factory=lambda: ["sources/*.yaml"])
    max_tier: int = 2
    enable: list[str] = Field(default_factory=list)
    disable: list[str] = Field(default_factory=list)
    states: list[str] = Field(default_factory=list)  # UFs to follow; empty = every state
    tier_caps: dict[str, int] = Field(default_factory=lambda: {"1": 30, "2": 10, "3": 5})
    rate_limit: RateLimit = Field(default_factory=RateLimit)
    user_agent: str = DEFAULT_USER_AGENT
    full_text: bool = True


class ProfileOverride(BaseModel):
    threshold: float | None = None
    max_items: int | None = None
    min_relevance: float | None = None


class ProfilesConfig(BaseModel):
    dir: str = "profiles"
    enabled: list[str] = Field(default_factory=list)  # empty = all found
    overrides: dict[str, ProfileOverride] = Field(default_factory=dict)


class FilingsConfig(BaseModel):
    cvm: bool = True
    sec_8k: bool = True


class Watchlists(BaseModel):
    b3: list[str] = Field(default_factory=list)
    us: list[str] = Field(default_factory=list)
    companies: list[str] = Field(default_factory=list)
    people: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    sec_ciks: dict[str, str] = Field(default_factory=dict)  # ticker -> CIK, optional override
    filings: FilingsConfig = Field(default_factory=FilingsConfig)

    def tickers(self) -> list[str]:
        return [*self.b3, *self.us]

    def terms(self) -> list[str]:
        """What is matched without case or accents; tickers are not."""
        return [*self.companies, *self.people, *self.keywords]


class PrefilterWeights(BaseModel):
    embedding: float = 0.6
    keywords: float = 0.3
    tier: float = 0.1


class PrefilterConfig(BaseModel):
    max_candidates: int = 400
    min_relevance: float = 0.25
    weights: PrefilterWeights = Field(default_factory=PrefilterWeights)


class EmbeddingsConfig(BaseModel):
    provider: Literal["fastembed", "openai", "none"] = "fastembed"
    model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
    base_url: str | None = None
    api_key: str | None = None
    cache_dir: str | None = None
    threads: int | None = Field(default=None, ge=1)  # fastembed: ONNX Runtime threads; None = auto


class ClusterConfig(BaseModel):
    threshold: float = 0.86
    lexical_threshold: float = 0.6
    max_gap_hours: float = 36


class RoutingConfig(BaseModel):
    ambiguity_margin: float = 0.05


Provider = Literal[
    "anthropic",
    "openai",
    "openrouter",
    "opencode",
    "ollama",
    "gemini",
    "claude-code",
    "codex",
    "none",
]

# Environment variable read when a provider block sets no api_key.
API_KEY_ENV = {
    "anthropic": "ANTHROPIC_API_KEY",
    "openai": "OPENAI_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
    "opencode": "OPENCODE_API_KEY",
    "gemini": "GEMINI_API_KEY",
}

# (scoring, enrichment) model used when a block sets no model. Gateways (openrouter,
# opencode, openai, ollama, gemini) have no default: pick a model from their catalog.
# codex: "" means the default model of the signed-in ChatGPT account.
DEFAULT_MODELS = {
    "anthropic": ("claude-haiku-5-5", "claude-opus-5-5"),
    "claude-code": ("haiku", "opus"),
    "codex": ("", ""),
}


class ModelSettings(BaseModel):
    provider: Provider = "none"
    model: str = ""
    base_url: str | None = None
    api_key: str | None = None
    temperature: float = 0.2  # ignored by providers that reject sampling params
    max_tokens: int = 8000  # leave room for reasoning tokens on thinking models
    effort: Literal["low", "medium", "high", "xhigh", "max"] | None = None
    timeout_s: float = 120
    # claude-code only: let the CLI read CLAUDE_CODE_OAUTH_TOKEN (from `claude setup-token`)
    # for unattended runs. Off by default: the variable is stripped like other auth overrides.
    use_oauth_token_env: bool = False
    # stage specific
    batch_size: int = 25
    concurrency: int = 4
    max_chars: int = 6000
    json_mode: bool = True

    def resolved_api_key(self) -> str:
        """The block's api_key, else the provider's environment variable."""
        if self.api_key and not _VAR.search(self.api_key):
            return self.api_key
        env = API_KEY_ENV.get(self.provider)
        return require(
            os.environ.get(env, "") if env else self.api_key, f"{self.provider} api_key ({env})"
        )


class Price(BaseModel):
    input: float
    output: float
    cached_input: float | None = None


class AIConfig(BaseModel):
    scoring: ModelSettings = Field(default_factory=ModelSettings)
    enrichment: ModelSettings = Field(default_factory=ModelSettings)
    pricing: dict[str, Price] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _default_models(self) -> AIConfig:
        for idx, block in enumerate((self.scoring, self.enrichment)):
            if not block.model and block.provider in DEFAULT_MODELS:
                block.model = DEFAULT_MODELS[block.provider][idx]
        return self


class DigestGroup(BaseModel):
    profiles: list[str]
    max_items: int | None = None  # optional cap for the whole section group


class DigestConfig(BaseModel):
    # "auto": two per enabled category, between 20 and 50
    max_items: int | Literal["auto"] = "auto"
    # every enabled category with an eligible story gets at least this many
    min_per_category: int = 1
    section_order: list[str] = Field(default_factory=list)
    groups: dict[str, DigestGroup] = Field(default_factory=dict)
    watchlist_min_score: float = 4.0
    # skip a story whose embedding is this similar to one already selected (other angle)
    diversity_threshold: float = 0.8

    @model_validator(mode="before")
    @classmethod
    def _deprecated_profile_order(cls, data: Any) -> Any:
        """Read the old `profile_order` key as an alias of `section_order`."""
        if isinstance(data, dict) and "profile_order" in data:
            global _warned_profile_order
            if not _warned_profile_order:
                _warned_profile_order = True
                log.warning("digest.profile_order is deprecated; rename it to digest.section_order")
            data = dict(data)
            legacy = data.pop("profile_order")
            data.setdefault("section_order", legacy)
        return data


def check_languages(codes: list[str], where: str) -> None:
    unknown = [c for c in codes if c not in LANGUAGES]
    if unknown:
        raise ValueError(
            f"{where}: unknown language {', '.join(map(repr, unknown))} "
            f"(supported: {', '.join(LANGUAGES)})"
        )


class OutputConfig(BaseModel):
    # briefing languages, all written by the same enrichment step (see i18n.LANGUAGES)
    languages: list[str] = Field(default_factory=lambda: ["pt-BR", "en"], min_length=1)
    primary: str = "pt-BR"  # default for notifiers without `languages` and for the bot

    @model_validator(mode="after")
    def _check(self) -> OutputConfig:
        check_languages(self.languages, "output.languages")
        if len(set(self.languages)) != len(self.languages):
            raise ValueError("output.languages: duplicate language")
        if self.primary not in self.languages:
            if "primary" in self.model_fields_set:
                raise ValueError(f"output.primary {self.primary!r} is not in output.languages")
            self.primary = self.languages[0]
        return self


class HistoryConfig(BaseModel):
    repeat_window_days: int = 3
    retention_days: int = 365
    repeat_similarity: float = 0.9


class CalendarsConfig(BaseModel):
    enabled: list[str] = Field(
        default_factory=lambda: ["copom", "focus", "ibge", "fomc", "bls", "bea", "earnings"]
    )
    days_ahead: int = 7
    fred_api_key: str | None = None
    copom_dates: list[str] = Field(default_factory=list)  # decision days, YYYY-MM-DD
    # rate-decision days per bank id (see calendar.providers.CENTRAL_BANKS), YYYY-MM-DD
    central_bank_dates: dict[str, list[str]] = Field(default_factory=dict)
    # extra events: {date, time?, country, kind, title, source_url?}; kind "earnings" etc.
    manual: list[dict[str, Any]] = Field(default_factory=list)


def parse_clock(value: str) -> time:
    """`06:15` (or `6:15`) -> time(6, 15)."""
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", value.strip())
    if not m:
        raise ValueError(f"use HH:MM, such as 06:15 (got {value!r})")
    return time(int(m[1]), int(m[2]))


def parse_weekdays(value: str) -> set[int]:
    """Cron's day-of-week field: `*`, `1-5`, `0,6` (0 and 7 are Sunday) -> ISO weekdays."""
    if value.strip() == "*":
        return set(range(1, 8))
    days: set[int] = set()
    try:
        for part in value.split(","):
            first, _, last = part.strip().partition("-")
            lo, hi = int(first), int(last or first)
            if not 0 <= lo <= hi <= 7:
                raise ValueError
            days |= {7 if d == 0 else d for d in range(lo, hi + 1)}
    except ValueError:
        raise ValueError("use cron weekdays: 1-5, 0,6 or *") from None
    return days


class ScheduleConfig(BaseModel):
    skip_non_business_days: bool = False
    market_calendar: Literal["B3", "NYSE"] = "B3"
    # `herald run --scheduled`: the default start time (HH:MM in `timezone`), each category's
    # own time, and the cron weekdays of every edition (None: every day)
    time: str | None = None
    days: str | None = None
    categories: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> ScheduleConfig:
        try:
            if self.time is not None:
                self.time = f"{parse_clock(self.time):%H:%M}"
            self.categories = {c: f"{parse_clock(t):%H:%M}" for c, t in self.categories.items()}
            if self.days is not None:
                parse_weekdays(self.days)
        except ValueError as e:
            raise ValueError(f"schedule: {e}") from None
        return self

    def weekdays(self) -> set[int] | None:
        return parse_weekdays(self.days) if self.days is not None else None


class SiteConfig(BaseModel):
    enabled: bool = False
    dir: str = "docs/briefings"
    base_url: str | None = None  # public URL of `dir`; fills the webhook's `url` / `$url`
    feed_days: int = Field(30, ge=1)  # days of briefings in feed.xml / atom.xml / feed.json


class Config(BaseModel):
    timezone: str = "America/Sao_Paulo"
    window_hours: int = 24
    data_dir: str = "data"
    schedule: ScheduleConfig = Field(default_factory=ScheduleConfig)
    sources: SourcesConfig = Field(default_factory=SourcesConfig)
    profiles: ProfilesConfig = Field(default_factory=ProfilesConfig)
    watchlists: Watchlists = Field(default_factory=Watchlists)
    prefilter: PrefilterConfig = Field(default_factory=PrefilterConfig)
    embeddings: EmbeddingsConfig = Field(default_factory=EmbeddingsConfig)
    cluster: ClusterConfig = Field(default_factory=ClusterConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    ai: AIConfig = Field(default_factory=AIConfig)
    digest: DigestConfig = Field(default_factory=DigestConfig)
    output: OutputConfig = Field(default_factory=OutputConfig)
    history: HistoryConfig = Field(default_factory=HistoryConfig)
    calendars: CalendarsConfig = Field(default_factory=CalendarsConfig)
    site: SiteConfig = Field(default_factory=SiteConfig)
    notifiers: list[dict[str, Any]] = Field(default_factory=list)

    # resolved at load time; not part of the JSON file
    base_dir: Path = Field(default=Path("."), exclude=True)

    @model_validator(mode="after")
    def _check_notifier_languages(self) -> Config:
        for n, conf in enumerate(self.notifiers):
            if isinstance(conf.get("languages"), list):
                check_languages(conf["languages"], f"notifiers[{n}].languages")
        return self

    def path(self, rel: str) -> Path:
        p = Path(rel)
        return p if p.is_absolute() else self.base_dir / p


def load_config(path: str | Path | None = None) -> Config:
    """Load .env (next to the config and in CWD) then config.json."""
    cfg_path = Path(path) if path else Path("config.json")
    load_dotenv(cfg_path.parent / ".env")
    load_dotenv()
    raw: dict[str, Any] = {}
    if cfg_path.exists():
        raw = json.loads(cfg_path.read_text(encoding="utf-8"))
    raw.pop("$schema", None)
    cfg = Config.model_validate(interpolate(raw))
    cfg.base_dir = cfg_path.resolve().parent
    return cfg
