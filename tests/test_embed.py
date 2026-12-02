"""The local embedder fits a small box (#170): ONNX Runtime gets only the CPUs the process may
use, texts are batched by length and returned in input order, a text shared by several items is
embedded once, and the HF Hub's HF_TOKEN hint is not shown. No network and no model:
fastembed's model class is replaced by a fake that records how it is called."""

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


def test_Should_GiveOnnxRuntimeOnlyTheCpusTheProcessMayUse(fake_model, monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 12)
    monkeypatch.setattr(embed, "cpu_budget", lambda: 2)
    embed.FastEmbedder("model")
    assert fake_model.last.threads == 2


def test_Should_KeepOnnxRuntimeDefaultThreads_When_EveryCpuIsAvailable(fake_model, monkeypatch):
    monkeypatch.setattr(os, "cpu_count", lambda: 12)
    monkeypatch.setattr(embed, "cpu_budget", lambda: 12)
    embed.FastEmbedder("model")
    assert fake_model.last.threads is None


@pytest.fixture
def twelve_cores(monkeypatch):
    monkeypatch.setattr(os, "sched_getaffinity", lambda pid: set(range(12)), raising=False)


@pytest.mark.parametrize(
    ("cpu_max", "cpus"), [("200000 100000", 2), ("150000 100000", 2), ("max 100000", 12)]
)
def test_Should_CapCpusAtTheContainerQuota_When_CgroupV2(tmp_path, twelve_cores, cpu_max, cpus):
    (tmp_path / "cpu.max").write_text(cpu_max + "\n")
    assert embed.cpu_budget(tmp_path) == cpus


@pytest.mark.parametrize(("quota", "cpus"), [("100000", 1), ("-1", 12)])
def test_Should_CapCpusAtTheContainerQuota_When_CgroupV1(tmp_path, twelve_cores, quota, cpus):
    (tmp_path / "cpu").mkdir()
    (tmp_path / "cpu" / "cpu.cfs_quota_us").write_text(quota + "\n")
    (tmp_path / "cpu" / "cpu.cfs_period_us").write_text("100000\n")
    assert embed.cpu_budget(tmp_path) == cpus


def test_Should_UseEveryCpu_When_NoQuotaIsSet(tmp_path, twelve_cores):
    assert embed.cpu_budget(tmp_path) == 12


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
        def __init__(self) -> None:
            self.texts: list[str] = []

        def embed(self, texts: list[str]) -> np.ndarray:
            self.texts += texts
            return np.array([vector(t) for t in texts])

    ctx.embedder = Counting()
    wire = [make_item("Copom mantém Selic", source=s) for s in ("g1", "uol", "estadao")]
    other = make_item("Apple anuncia chip", source="verge")

    ctx.embed_items([*wire, other], lambda i: i.title)

    assert sorted(ctx.embedder.texts) == ["Apple anuncia chip", "Copom mantém Selic"]
    assert len(ctx.vectors) == 4
    assert all(np.array_equal(ctx.vectors[i.id], vector(i.title)) for i in [*wire, other])
