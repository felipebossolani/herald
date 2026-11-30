"""Shared test helpers: fake LLM, in-memory store, fixture paths, runtime secrets. No network."""

from __future__ import annotations

import base64
import json
import re
import secrets
import string
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest

from herald.ai.base import Completion, Meter, Usage
from herald.catalog import SourceSpec
from herald.config import Config, ModelSettings
from herald.http import Fetcher
from herald.models import Item, RunStats
from herald.pipeline.context import RunContext
from herald.profiles import load_profiles
from herald.store import Store

FIXTURES = Path(__file__).parent / "fixtures"


def fixture_bytes(rel: str) -> bytes:
    return (FIXTURES / rel).read_bytes()


class FakeSecrets:
    """Secrets built at runtime, so no key-shaped literal is ever committed (see CONTRIBUTING.md).

    Every call returns a fresh value; tests check sign -> verify round trips instead of known
    answers. The one exception is tests/fixtures/vectors/standard-webhooks.json.
    """

    @staticmethod
    def hex(nbytes: int = 16) -> str:
        return secrets.token_hex(nbytes)

    @staticmethod
    def whsec() -> str:
        """A Standard Webhooks secret: `whsec_` + base64 of 24 random bytes."""
        return "whsec_" + base64.b64encode(secrets.token_bytes(24)).decode()

    @staticmethod
    def bearer() -> str:
        return "fake-bearer-" + secrets.token_urlsafe(24)

    @staticmethod
    def api_key(vendor: str = "vendor") -> str:
        return f"fake-{vendor}-key-{secrets.token_hex(12)}"

    @staticmethod
    def alnum(length: int) -> str:
        """For vendor formats with a fixed alphabet, such as Pushover's 30 letters and digits."""
        alphabet = string.ascii_letters + string.digits
        return "".join(secrets.choice(alphabet) for _ in range(length))


FAKE_SECRETS = FakeSecrets()


@pytest.fixture
def fake_secrets() -> FakeSecrets:
    return FAKE_SECRETS


class FakeLLM:
    """Scores every item 8 (or per-title overrides); writes briefs from the title."""

    def __init__(self, model: str = "fake-model", scores: dict[str, float] | None = None):
        self.model = model
        self.scores = scores or {}
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system: str, user: str, **kw) -> Completion:
        self.calls.append((system, user))
        if '"groups"' in system:  # dedupe: nothing to merge
            return Completion(text='{"groups": []}', usage=Usage(100, 10, 0), model=self.model)
        if '"scores"' in system:
            rows = []
            for sid, title in re.findall(r"^\[(s\d+)\].*?\nTitle: (.*)$", user, re.M):
                score = next((v for k, v in self.scores.items() if k in title), 8)
                rows.append({"id": sid, "score": score, "reason": "test"})
            text = json.dumps({"scores": rows})
        else:
            title = re.search(r"^Title: (.*)$", user, re.M).group(1)
            entry = {"headline": title, "summary": f"Resumo: {title}", "why_it_matters": "Importa."}
            text = json.dumps({"pt-BR": entry, "en": {**entry, "summary": f"Summary: {title}"}})
        return Completion(text=text, usage=Usage(1000, 100, 200), model=self.model)


def make_config(tmp_path: Path, **overrides) -> Config:
    cfg = Config(
        data_dir=str(tmp_path / "data"),
        embeddings={"provider": "none"},
        ai={
            "scoring": ModelSettings(provider="openai", model="fake-model", api_key="x"),
            "enrichment": ModelSettings(provider="openai", model="fake-model", api_key="x"),
            "pricing": {"fake-model": {"input": 1.0, "output": 2.0, "cached_input": 0.1}},
        },
        calendars={"enabled": []},
        **overrides,
    )
    cfg.base_dir = tmp_path
    cfg.profiles.dir = str(FIXTURES / "profiles")
    return cfg


def make_ctx(tmp_path: Path, transport: httpx.MockTransport | None = None, **cfg_overrides):
    cfg = make_config(tmp_path, **cfg_overrides)
    now = datetime.now(UTC)
    client = httpx.AsyncClient(
        transport=transport or httpx.MockTransport(lambda r: httpx.Response(404))
    )
    fetcher = Fetcher("Herald-test", cfg.sources.rate_limit, client=client, respect_robots=False)
    fetcher.limits.per_host_interval_s = 0
    meter = Meter(cfg.ai.pricing)
    stats = RunStats(run_id="test-run", started_at=now, window_hours=24)
    stats.ai = meter.stages
    return RunContext(
        cfg=cfg,
        profiles=load_profiles(cfg),
        store=Store(":memory:"),
        fetcher=fetcher,
        embedder=None,
        scorer=FakeLLM(),
        writer=FakeLLM(),
        meter=meter,
        stats=stats,
        since=now - timedelta(hours=24),
        now=now,
    )


def make_item(title: str, source: str = "src", hours_ago: float = 1, **kw) -> Item:
    from herald.text.urls import canonical_url, url_id

    url = kw.pop("url", f"https://{source}.example/{abs(hash(title))}")
    it = Item(
        source_id=source,
        source_name=kw.pop("source_name", source.title()),
        source_type="rss",
        title=title,
        url=url,
        published_at=datetime.now(UTC) - timedelta(hours=hours_ago),
        **kw,
    )
    it.canonical_url, it.id = canonical_url(url), url_id(url)
    return it


def spec(id: str, **kw) -> SourceSpec:
    return SourceSpec(id=id, name=kw.pop("name", id), type=kw.pop("type", "rss"), **kw)


@pytest.fixture
def ctx(tmp_path):
    return make_ctx(tmp_path)
