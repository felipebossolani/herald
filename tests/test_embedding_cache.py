"""Item vectors are kept between runs whose windows overlap (#186): the second run gets the same
numbers without the model, rows leave the database once an item cannot come back, and a database
from before the cache opens as it is. No network and no model."""

import sqlite3
import zlib
from datetime import UTC, datetime, timedelta

import httpx
import numpy as np
import pytest

from herald.config import EmbeddingsConfig
from herald.http import Fetcher
from herald.pipeline import run as pipeline
from herald.pipeline.cluster import cluster
from herald.pipeline.prefilter import prefilter
from herald.store import Store
from herald.text import embed
from tests.conftest import FakeLLM, make_config, make_ctx, make_item
from tests.test_embed import fake_model  # noqa: F401  (fixture)
from tests.test_integration import handler, write_catalog

DIM = 384


class FakeEmbedder:
    def __init__(self, cache_id: str = "fake") -> None:
        self.cache_id = cache_id
        self.texts: list[str] = []

    def embed(self, texts: list[str]) -> np.ndarray:
        self.texts += texts
        rows = [np.random.default_rng(zlib.crc32(t.encode())).normal(size=DIM) for t in texts]
        return embed._normalize(np.array(rows))


@pytest.fixture
def open_ctx(tmp_path):
    """A new run over the same database file; `later` moves its clock."""

    def new(cache_id: str = "fake", later: timedelta = timedelta(0)):
        ctx = make_ctx(tmp_path)
        ctx.store = Store(tmp_path / "herald.db")
        ctx.embedder = FakeEmbedder(cache_id)
        ctx.now += later
        return ctx

    return new


def cached(ctx) -> int:
    return ctx.store.db.execute("SELECT count(*) FROM embedding_cache").fetchone()[0]


def test_Should_GiveTheSameResults_When_TheCacheIsColdOrWarm(open_ctx):
    def run(ctx):
        items = [
            make_item(f"Copom mantém a Selic, parte {n}", url=f"https://g1.example/{n}", tier=1)
            for n in range(30)
        ]
        kept = prefilter(ctx, items)
        stories = cluster(ctx, kept)
        return [(i.id, i.relevance) for i in kept], [[m.id for m in s.members] for s in stories]

    cold, warm = open_ctx(), open_ctx()
    cold_results, warm_results = run(cold), run(warm)

    assert cold.embedder.texts and warm.embedder.texts == []
    assert cold_results == warm_results and cold_results[0]
    assert cold.vectors.keys() == warm.vectors.keys()
    for key, vec in cold.vectors.items():
        np.testing.assert_array_equal(vec, warm.vectors[key])


def test_Should_EmbedOnlyNewTexts_When_RunsOverlap(open_ctx):
    open_ctx().embed(["a", "b"])
    ctx = open_ctx()

    vecs = ctx.embed(["b", "c", "a", "c"])

    assert ctx.embedder.texts == ["c"]
    np.testing.assert_allclose(vecs, FakeEmbedder().embed(["b", "c", "a", "c"]), atol=1e-3)


def test_Should_EmbedAgain_When_TheModelChanges(open_ctx):
    open_ctx("model one").embed(["a"])
    ctx = open_ctx("model two")
    ctx.embed(["a"])
    assert ctx.embedder.texts == ["a"]


def test_Should_TellEmbeddersApart_When_AnythingBehindTheVectorDiffers(fake_model, monkeypatch):  # noqa: F811
    def openai(**kw):
        return embed.make_embedder(EmbeddingsConfig(provider="openai", api_key="x", **kw)).cache_id

    ids = [
        embed.FastEmbedder("m").cache_id,
        embed.FastEmbedder("n").cache_id,
        openai(model="m"),
        openai(model="n"),
        openai(model="m", base_url="http://localhost:11434/v1"),
    ]
    monkeypatch.setattr(embed, "version", lambda _: "99.0")  # a release may change the pooling
    ids.append(embed.FastEmbedder("m").cache_id)
    assert len(set(ids)) == len(ids)


def test_Should_DropAVector_When_UnusedForLongerThanTheWindow(open_ctx):
    open_ctx().embed(["evergreen", "yesterday"])
    open_ctx(later=timedelta(hours=20)).embed(["evergreen"])
    ctx = open_ctx(later=timedelta(hours=30))

    ctx.embed(["today"])
    assert cached(ctx) == 2  # "yesterday" is gone, "evergreen" was used 10 hours ago
    ctx.embed(["evergreen"])
    assert ctx.embedder.texts == ["today"]


def test_Should_KeepAVectorThatJustExpired_When_ThisRunUsesIt(open_ctx):
    open_ctx().embed(["evergreen"])
    ctx = open_ctx(later=timedelta(hours=25))
    ctx.embed(["evergreen"])
    assert ctx.embedder.texts == [] and cached(ctx) == 1


@pytest.mark.parametrize(("hours", "later"), [(6, 12), (72, 48)])
def test_Should_KeepTheLongerWindow_When_ARunSetsItsOwnHours(open_ctx, hours, later):
    open_ctx().embed(["a"])
    ctx = open_ctx(later=timedelta(hours=later))
    ctx.stats.window_hours = hours
    ctx.embed(["b"])
    assert cached(ctx) == 2


def test_Should_ReuseDiskSpace_When_EveryDayBringsNewItems(open_ctx, tmp_path):
    sizes = []
    for day in range(8):
        ctx = open_ctx(later=timedelta(days=day, minutes=day))
        ctx.embed([f"day {day} item {n}" for n in range(500)])
        ctx.store.close()  # checkpoints the WAL into the file
        sizes.append((tmp_path / "herald.db").stat().st_size)
    assert max(sizes[2:]) <= sizes[1] * 1.1


def test_Should_OpenAnOlderDatabase_When_AnotherProcessHasItOpen(tmp_path):
    path = tmp_path / "herald.db"
    old = Store(path)
    old.save_run("old-run", {"run_id": "old-run", "status": "ok"})
    old.db.execute("DROP TABLE embedding_cache")  # the schema as 0.4.1 left it
    old.db.commit()
    reader = sqlite3.connect(path)  # the MCP server, in the middle of a read
    reader.execute("BEGIN")
    assert reader.execute("SELECT count(*) FROM runs").fetchone()[0] == 1

    store = Store(path)
    store.cache_embeddings([], {b"k": b"v"}, datetime.now(UTC), timedelta(hours=24))

    assert store.cached_embeddings([b"k"]) == {b"k": b"v"}
    assert store.get_run("old-run") == {"run_id": "old-run", "status": "ok"}
    assert reader.execute("SELECT count(*) FROM runs").fetchone()[0] == 1
    old.save_run("later", {"run_id": "later", "status": "ok"})  # the older process keeps working
    assert store.get_run("later")


async def test_Should_KeepVectorsButNoHistory_When_DryRun(tmp_path, monkeypatch):
    write_catalog(tmp_path)
    cfg = make_config(tmp_path)
    cfg.prefilter.min_relevance = 0.0  # the made-up vectors match no category
    embedders: list[FakeEmbedder] = []

    def make_embedder(_):
        embedders.append(FakeEmbedder())
        return embedders[-1]

    class MockFetcher(Fetcher):
        def __init__(self, user_agent, rate_limit):
            client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
            super().__init__(user_agent, rate_limit, client=client, respect_robots=False)
            self.limits.per_host_interval_s = 0

    monkeypatch.setattr(pipeline, "make_embedder", make_embedder)
    monkeypatch.setattr(pipeline, "make_llm", lambda _: FakeLLM())
    monkeypatch.setattr(pipeline, "Fetcher", MockFetcher)

    hours = 24 * 365 * 30
    first = await pipeline.run(cfg, hours=hours, dry_run=True)
    second = await pipeline.run(cfg, hours=hours, dry_run=True)

    store = pipeline.open_store(cfg)
    assert store.db.execute("SELECT count(*) FROM published").fetchone()[0] == 0
    assert embedders[0].texts and embedders[1].texts == []
    assert [b.story_id for b in first.briefs] == [b.story_id for b in second.briefs] != []
