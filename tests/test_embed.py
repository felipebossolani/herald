"""The local embedder fits a small box (#170, #179): ONNX Runtime gets only the CPUs the process
may use, and a few threads when no CPU limit is visible (or `embeddings.threads`); texts are
batched by length and returned in input order, a text shared by several items is embedded once,
and the HF Hub's HF_TOKEN hint is not shown. No network and no model: fastembed's model class is
replaced by a fake that records how it is called, and the cgroup files and affinity are faked."""

from __future__ import annotations

import logging
import os

import numpy as np
import pytest

from herald.text import embed
from tests.conftest import make_item


class FakeTextEmbedding:
    """Stands in for fastembed.TextEmbedding: a vector per text, and a record of the calls."""

    last: FakeTextEmbedding

    def __init__(self, model_name: str, cache_dir=None, threads=None, **kw) -> None:
        self.threads = threads
        self.batches: list[list[str]] = []
        FakeTextEmbedding.last = self

    def embed(self, documents, batch_size: int = 256, **kw):
        docs = list(documents)
        for i in range(0, len(docs), batch_size):
            self.batches.append(docs[i : i + batch_size])
            yield from (vector(d) for d in docs[i : i + batch_size])


def vector(text: str) -> np.ndarray:
    return np.array([len(text), 1.0, sum(map(ord, text)) % 97], dtype=np.float32)


@pytest.fixture
def fake_model(monkeypatch):
    fastembed = pytest.importorskip("fastembed")
    monkeypatch.setattr(fastembed, "TextEmbedding", FakeTextEmbedding)
    return FakeTextEmbedding


def test_Should_ReturnVectorsInInputOrder_When_BatchedByLength(fake_model):
    texts = [f"{'long ' * (n % 7)}headline {n}" for n in range(40)]

    vecs = embed.FastEmbedder("model").embed(texts)

    np.testing.assert_allclose(vecs, embed._normalize(np.array([vector(t) for t in texts])))
    batches = fake_model.last.batches
    assert max(len(b) for b in batches) == embed.BATCH_SIZE
    # texts of similar length share a batch, so little padding is computed
    assert [t for b in batches for t in b] == sorted(texts, key=len)


def test_Should_TurnOnnxRuntimeTelemetryOff_When_TheModelLoads(fake_model, monkeypatch):
    """ONNX Runtime writes a persistent device id under ~/.cache/Microsoft/DeveloperTools on
    import unless ORT_DISABLE_TELEMETRY is set (#185); a value the user set is kept."""
    monkeypatch.delenv("ORT_DISABLE_TELEMETRY", raising=False)

    embed.FastEmbedder("model")

    assert os.environ["ORT_DISABLE_TELEMETRY"] == "1"
    monkeypatch.setenv("ORT_DISABLE_TELEMETRY", "0")
    embed.FastEmbedder("model")
    assert os.environ["ORT_DISABLE_TELEMETRY"] == "0"


def test_Should_GiveOnnxRuntimeTheDecidedThreads_And_LogWhy(fake_model, monkeypatch, caplog):
    monkeypatch.setattr(embed, "embed_threads", lambda configured: (2, "CPU quota"))
    caplog.set_level(logging.INFO, logger="herald.text.embed")

    embed.FastEmbedder("model")

    assert fake_model.last.threads == 2
    assert "embeddings: loading model (2 threads: CPU quota)" in caplog.messages


def test_Should_PassTheConfiguredThreads_When_EmbeddingsThreadsIsSet(fake_model):
    from herald.config import EmbeddingsConfig

    embed.make_embedder(EmbeddingsConfig(threads=3))

    assert fake_model.last.threads == 3


@pytest.fixture
def cores(monkeypatch):
    """Fake the CPUs the process may run on (its affinity mask)."""

    def set_cores(n: int) -> None:
        monkeypatch.setattr(os, "sched_getaffinity", lambda pid: set(range(n)), raising=False)

    set_cores(12)
    return set_cores


@pytest.mark.parametrize(
    ("cpu_max", "threads"), [("200000 100000", 2), ("150000 100000", 2), ("1600000 100000", 12)]
)
def test_Should_UseTheContainerQuota_When_CgroupV2HasOne(tmp_path, cores, cpu_max, threads):
    (tmp_path / "cpu.max").write_text(cpu_max + "\n")
    assert embed.embed_threads(cgroup=tmp_path)[0] == threads


@pytest.mark.parametrize(("quota", "threads"), [("100000", 1), ("800000", 8)])
def test_Should_UseTheContainerQuota_When_CgroupV1HasOne(tmp_path, cores, quota, threads):
    (tmp_path / "cpu").mkdir()
    (tmp_path / "cpu" / "cpu.cfs_quota_us").write_text(quota + "\n")
    (tmp_path / "cpu" / "cpu.cfs_period_us").write_text("100000\n")
    assert embed.embed_threads(cgroup=tmp_path)[0] == threads


@pytest.mark.parametrize("cpu_max", ["max 100000", None])
def test_Should_CapThreads_When_NoQuotaIsVisible(tmp_path, cores, cpu_max):
    """A 2-CPU limit on a parent cgroup (nested Docker, LXC) looks like no limit at all: a
    thread per host core then ran ~4x slower than 2 threads (#179)."""
    if cpu_max:
        (tmp_path / "cpu.max").write_text(cpu_max + "\n")
    assert embed.embed_threads(cgroup=tmp_path) == (
        embed.MAX_THREADS,
        f"no CPU quota visible, capped at {embed.MAX_THREADS}",
    )


def test_Should_UseTheAffinity_When_ItIsBelowTheCapOrTheQuota(tmp_path, cores):
    cores(2)  # docker --cpuset-cpus 0,1, taskset
    assert embed.embed_threads(cgroup=tmp_path) == (2, "CPU affinity")
    (tmp_path / "cpu.max").write_text("400000 100000\n")
    assert embed.embed_threads(cgroup=tmp_path) == (2, "CPU affinity")


def test_Should_UseEmbeddingsThreads_When_Set(tmp_path, cores):
    (tmp_path / "cpu.max").write_text("200000 100000\n")
    assert embed.embed_threads(8, cgroup=tmp_path) == (8, "embeddings.threads")


def test_Should_RejectZeroThreads_When_ConfigIsLoaded():
    from pydantic import ValidationError

    from herald.config import EmbeddingsConfig

    with pytest.raises(ValidationError):
        EmbeddingsConfig(threads=0)


def test_Should_HideHfTokenHint_But_KeepOtherHubWarnings(fake_model, caplog):
    embed.FastEmbedder("model")
    hub = logging.getLogger("huggingface_hub.utils._http")
    caplog.set_level(logging.WARNING)

    hub.warning(
        "Warning: You are sending unauthenticated requests to the HF Hub. "
        "Please set a HF_TOKEN to enable higher rate limits and faster downloads."
    )
    hub.warning("Retrying in 1s [Retry 1/5].")

    assert [r.getMessage() for r in caplog.records] == ["Retrying in 1s [Retry 1/5]."]


def test_Should_EmbedSharedTextOnce_When_OutletsSyndicateACopy(ctx):
    class Counting:
        cache_id = "counting"

        def __init__(self) -> None:
            self.texts: list[str] = []

        def embed(self, texts: list[str]) -> np.ndarray:
            self.texts += texts
            return embed._normalize(np.array([vector(t) for t in texts]))

    ctx.embedder = Counting()
    wire = [make_item("Copom mantém Selic", source=s) for s in ("g1", "uol", "estadao")]
    other = make_item("Apple anuncia chip", source="verge")

    ctx.embed_items([*wire, other], lambda i: i.title)

    assert sorted(ctx.embedder.texts) == ["Apple anuncia chip", "Copom mantém Selic"]
    assert len(ctx.vectors) == 4
    for i in [*wire, other]:
        expected = embed._normalize(np.array([vector(i.title)]))[0]
        np.testing.assert_allclose(ctx.vectors[i.id], expected, atol=1e-3)
