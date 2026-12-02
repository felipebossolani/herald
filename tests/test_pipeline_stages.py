"""Pre-filter, clustering, scoring, selection, enrichment and rendering."""

import pytest

from herald.models import Story
from herald.pipeline.cluster import cluster, representative
from herald.pipeline.enrich import enrich
from herald.pipeline.prefilter import cap_global, prefilter
from herald.pipeline.render import render
from herald.pipeline.score import score
from herald.pipeline.select import select
from tests.conftest import FakeLLM, make_item, spec


def routed(it, route="auto"):
    it.meta["route"] = route
    return it


def test_Should_RouteByKeywords_When_EmbeddingsDisabled(ctx):
    items = [
        routed(make_item("Copom mantém Selic em 15%", tier=1)),
        routed(make_item("New open source LLM tops GPU benchmarks", tier=1)),
        routed(make_item("Receita de bolo de cenoura", tier=3)),
    ]
    kept = prefilter(ctx, items)
    by_title = {i.title: i for i in kept}
    assert by_title["Copom mantém Selic em 15%"].profiles[0] == "markets"
    assert by_title["New open source LLM tops GPU benchmarks"].profiles[0] == "tech"
    assert "Receita de bolo de cenoura" not in by_title


@pytest.mark.parametrize(
    ("title", "url"),
    [
        (  # pt-BR, Folha's Painel do Leitor in the 0.3.8 blind install
            "Para você, quais medidas devem ser tomadas para melhorar a segurança pública?",
            "https://www1.folha.uol.com.br/paineldoleitor/2026/12/para-voce.shtml",
        ),
        ("In your opinion, should the Fed cut rates in December?", "https://n.example/a"),
        ("¿Qué opina usted de la reforma tributaria?", "https://n.example/b"),
        ("Selon vous, faut-il taxer les superprofits ?", "https://n.example/c"),
        ("Secondo voi, la BCE deve tagliare i tassi?", "https://n.example/d"),
        ("Was meinen Sie: Soll die Schuldenbremse fallen?", "https://n.example/e"),
        ("Quiz: how well do you know this week's markets", "https://n.example/f"),
        ("Teste seus conhecimentos sobre a Selic", "https://n.example/quiz/selic"),
    ],
)
def test_Should_DropTheItem_When_ItIsAReaderPollOrQuiz(ctx, title, url):
    assert prefilter(ctx, [routed(make_item(title, url=url, tier=1), "markets")]) == []


@pytest.mark.parametrize(
    "title",
    [
        "O que as construtoras precisam para alavancar em 2027?",
        "Para você que investe em CDB, o que muda com a nova regra",
        "Poll: most voters back the Fed's rate cut",
        "Encuesta: el 60% apoya la reforma tributaria",
        "Sondage : la cote de Macron remonte",
        "Enquête : les dessous de la faillite",
        "Sondaggio: il 40% teme l'inflazione",
        "Umfrage: Mehrheit für Schuldenbremse",
        "Will the Fed cut rates again in December?",
    ],
)
def test_Should_KeepTheItem_When_ItIsNewsPhrasedAsAQuestionOrAboutAPoll(ctx, title):
    item = routed(make_item(title, url="https://n.example/news/1", tier=1), "markets")
    assert prefilter(ctx, [item]) == [item]


def test_Should_DropItem_When_ExcludeKeywordMatches(ctx):
    kept = prefilter(ctx, [routed(make_item("Horóscopo: Selic e juros", tier=1), "markets")])
    assert kept == []


def test_Should_KeepWatchlistItem_When_RelevanceIsLow(ctx):
    ctx.cfg.watchlists.companies = ["Nubank"]
    kept = prefilter(ctx, [routed(make_item("Nubank muda logotipo", tier=3), "markets")])
    assert len(kept) == 1 and kept[0].must_keep and kept[0].watch_hits == ["Nubank"]


def test_Should_RespectPerSourceCap(ctx):
    ctx.specs = {"busy": spec("busy", tier=3, max_items=2)}
    items = [
        routed(make_item(f"Selic e juros {n}", source="busy", tier=3), "markets") for n in range(5)
    ]
    assert len(prefilter(ctx, items)) == 2


def test_Should_KeepBalanceAcrossProfiles_When_GlobalCapApplies():
    items = []
    for n in range(10):
        a = make_item(f"a{n}")
        a.profiles, a.relevance = ["markets"], {"markets": 0.9}
        b = make_item(f"b{n}")
        b.profiles, b.relevance = ["tech"], {"tech": 0.5}
        items += [a, b]
    out = cap_global(items, 6)
    assert sum(1 for i in out if i.profiles == ["tech"]) == 3


def test_Should_ClusterSameStoryAcrossOutlets_And_PreferWireOrigin(ctx):
    a = make_item("Copom mantém Selic em 15% ao ano pela quarta vez", source="g1", tier=1)
    b = make_item(
        "Copom mantém Selic em 15% ao ano pela quarta vez seguida",
        source="agenciabrasil",
        tier=2,
        url="https://agenciabrasil.ebc.com.br/economia/x",
        wire="agencia-brasil",
    )
    c = make_item("Apple anuncia novo chip M6", source="verge", tier=1)
    for it in (a, b, c):
        it.profiles, it.relevance = ["markets"], {"markets": 0.8}
    stories = cluster(ctx, [a, b, c])
    assert len(stories) == 2
    copom = next(s for s in stories if "Copom" in s.primary.title)
    assert copom.primary.source_id == "agenciabrasil"
    assert copom.outlets == ["Agenciabrasil", "G1"]


def test_Should_CollapseWireCopies_When_TitlesDifferSlightly(ctx):
    a = make_item("Petrobras anuncia dividendos de R$ 10 bi", source="uol", wire="estadao-conteudo")
    b = make_item(
        "Petrobras anuncia R$ 10 bi em dividendos aos acionistas",
        source="istoe",
        wire="estadao-conteudo",
    )
    for it in (a, b):
        it.profiles, it.relevance = ["markets"], {"markets": 0.8}
    assert len(cluster(ctx, [a, b])) == 1


def test_Should_PreferNonPaywalledLowerTier_When_ChoosingRepresentative():
    a = make_item("x", source="a", tier=1, paywall=True)
    b = make_item("x", source="b", tier=1)
    c = make_item("x", source="c", tier=2)
    assert representative([a, b, c]).source_id == "b"


def story(title, profile="markets", rel=0.7, **kw):
    it = make_item(title, **kw)
    it.profiles, it.relevance = [profile], {profile: rel}
    return Story(id=it.id, primary=it, members=[it])


async def test_Should_ScoreInBatchesAndRecordUsage(ctx):
    ctx.cfg.ai.scoring.batch_size = 2
    stories = [story(f"Selic {n}") for n in range(5)]
    await score(ctx, stories)
    assert all(s.score == 8 for s in stories)
    assert len(ctx.scorer.calls) == 3
    usage = ctx.stats.ai["scoring"]
    assert usage.calls == 3 and usage.input_tokens == 3000
    assert usage.cost_usd == pytest.approx(3 * (800 * 1.0 + 200 * 0.1 + 100 * 2.0) / 1e6)


async def test_Should_UseCache_When_RescoringSameStories(ctx):
    stories = [story("Selic cai")]
    await score(ctx, stories)
    ctx.scorer = FakeLLM()
    await score(ctx, [story("Selic cai")])
    assert ctx.scorer.calls == []


async def test_Should_PickHigherScoringProfile_When_ItemIsAmbiguous(ctx):
    ctx.scorer = FakeLLM()
    s = story("Nvidia GPU earnings beat")
    s.primary.profiles = ["markets", "tech"]

    async def complete(system, user, **kw):
        c = await FakeLLM.complete(ctx.scorer, system, user)
        if "(tech)" in system:
            c.text = c.text.replace('"score": 8', '"score": 9')
        return c

    ctx.scorer.complete = complete
    await score(ctx, [s])
    assert s.profile == "tech" and s.score == 9


async def test_Should_FallBackToRelevance_When_ScoringDisabled(ctx):
    ctx.cfg.ai.scoring.provider = "none"
    s = story("Selic", rel=0.65)
    await score(ctx, [s])
    assert s.score == 6.5 and s.profile == "markets"


def test_Should_ApplyThresholdAndCaps_When_Selecting(ctx):
    stories = []
    for n, sc in enumerate([9, 8, 7, 6, 5]):
        s = story(f"m{n}")
        s.profile, s.score = "markets", sc
        stories.append(s)
    low = story("t", profile="tech")
    low.profile, low.score = "tech", 5.9
    picked = select(ctx, stories + [low])
    assert [s.score for s in picked] == [9, 8, 7]  # threshold 6, max_items 3


def test_Should_KeepWatchlistStory_When_BelowThresholdButAboveFloor(ctx):
    s = story("Nubank", must_keep=True)
    s.profile, s.score = "markets", 4.5
    assert select(ctx, [s]) == [s]


async def test_Should_WriteBothLanguagesInOneCall_When_Enriching(ctx):
    s = story("Copom corta Selic", paywall=True)
    s.profile, s.score = "markets", 9
    briefs = await enrich(ctx, [s])
    assert len(ctx.writer.calls) == 1
    assert set(briefs[0].text) == {"pt-BR", "en"}
    assert "paywalled" in ctx.writer.calls[0][1]


async def test_Should_RecordFailure_When_EnrichmentReplyIsInvalid(ctx):
    class Broken(FakeLLM):
        async def complete(self, system, user, **kw):
            c = await super().complete(system, user)
            c.text = "not json"
            return c

    ctx.writer = Broken()
    s = story("Copom corta Selic")
    s.profile, s.score = "markets", 9
    assert await enrich(ctx, [s]) == []
    assert ctx.stats.failures and "enrich" in ctx.stats.failures[0]


async def test_Should_RenderSectionsInOrderWithSources(ctx):
    a, b = story("Copom corta Selic"), story("LLM release", profile="tech")
    other = make_item("Copom corta Selic para 14%", source="valor", source_name="Valor")
    a.members.append(other)
    for s, p in ((a, "markets"), (b, "tech")):
        s.profile, s.score = p, 8
    briefs = await enrich(ctx, [a, b])
    md = render(ctx.now.date(), "pt-BR", briefs, ctx.profiles, ["tech", "markets"], ctx.stats)
    assert md.index("## Tecnologia") < md.index("## Mercados")
    assert "Por que importa" in md and "também em: [Valor]" in md


def test_Should_SkipOtherAngleOfSelectedStory_When_EmbeddingsAreSimilar(ctx):
    import numpy as np

    a, b, c = story("Trabuco na Fazenda"), story("Mercado reage a Trabuco"), story("Copom")
    for s, sc in ((a, 9), (b, 8), (c, 7)):
        s.profile, s.score = "markets", sc
    ctx.vectors = {
        a.id: np.array([1.0, 0.0], dtype=np.float32),
        b.id: np.array([0.95, 0.31], dtype=np.float32),
        c.id: np.array([0.0, 1.0], dtype=np.float32),
    }
    assert [s.primary.title for s in select(ctx, [a, b, c])] == ["Trabuco na Fazenda", "Copom"]


def test_Should_StripFeedBoilerplate_When_CleaningText():
    from herald.sources.base import clean_text

    raw = "<p>Resumo útil.</p> The post Título appeared first on Seu Dinheiro."
    assert clean_text(raw) == "Resumo útil."
    assert clean_text("Texto. O post X apareceu primeiro em Portal.") == "Texto."


async def test_Should_MarkSourceSkipped_When_CredentialsMissing(ctx, monkeypatch):
    from herald.pipeline.fetch import fetch_one

    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    items, outcome = await fetch_one(ctx, spec("r", type="reddit", options={"subreddit": "x"}))
    assert items == [] and outcome.status == "skipped"


async def test_Should_KeepTheErrorsFirstLine_When_ASourceAnswers403(ctx, monkeypatch, caplog):
    """httpx appends "For more information check: <mozilla docs>" on a second line, which broke
    the log and the report's `source errors:` list (#185)."""
    import httpx

    from herald.pipeline.fetch import fetch_one
    from herald.sources import SOURCES

    class Forbidden:
        fetch_timeout_s = 5

        def __init__(self, *args):
            pass

        async def fetch(self, since):
            request = httpx.Request("GET", "https://example.com/feed")
            httpx.Response(403, request=request).raise_for_status()

    monkeypatch.setitem(SOURCES, "forbidden", Forbidden)

    _, outcome = await fetch_one(ctx, spec("f", type="forbidden"))

    assert outcome.status == "error"
    assert outcome.error == (
        "HTTPStatusError: Client error '403 Forbidden' for url 'https://example.com/feed'"
    )
    assert "\n" not in caplog.text.strip() and "mozilla" not in caplog.text


async def test_Should_LogOneLineAndReportWhy_When_RedditSourcesRunWithoutCredentials(
    tmp_path, monkeypatch, caplog
):
    import logging

    import httpx

    from herald.health import dead_sources, source_health
    from herald.pipeline.fetch import fetch_all
    from herald.pipeline.report import format_report
    from herald.sources.community import RedditSource
    from tests.conftest import make_ctx

    monkeypatch.delenv("REDDIT_CLIENT_ID", raising=False)
    monkeypatch.setenv("REDDIT_CLIENT_SECRET", "set-but-useless-alone")
    monkeypatch.setattr(RedditSource, "_token", None)
    empty_feed = httpx.Response(200, content=b"<rss version='2.0'><channel/></rss>")
    ctx = make_ctx(tmp_path, httpx.MockTransport(lambda r: empty_feed))
    subs = ("brasil", "investimentos", "economics")
    reddit = [spec(f"r-{s}", type="reddit", options={"subreddit": s}) for s in subs]

    with caplog.at_level(logging.INFO, logger="herald.pipeline.fetch"):
        await fetch_all(ctx, [*reddit, spec("feed", feed_url="https://feed.example/rss")])

    why = "missing configuration: REDDIT_CLIENT_ID/REDDIT_CLIENT_SECRET not set"
    assert [r.getMessage() for r in caplog.records if "skipped" in r.getMessage()] == [
        f"reddit: 3 sources skipped, {why}"
    ]
    report = format_report(ctx.stats)
    assert (
        f"skipped sources (not errors):\n  - 3: {why} (r-brasil, r-investimentos, r-economics)"
        in report
    )
    assert "source errors" not in report
    stored = ctx.stats.model_dump(mode="json")
    runs = [{**stored, "status": "ok", "started_at": f"2026-11-{d:02d}"} for d in range(1, 9)]
    health = source_health(runs)
    assert dead_sources(health) == [] and "r-brasil" not in health


def test_Should_CutTheSummaryAtAWord_When_NoAIWritesIt():
    from herald.pipeline.enrich import fallback_brief

    lede = "Copom mantém a Selic em quinze por cento ao ano " * 20
    it = make_item("Copom mantém Selic", lede=lede.strip())
    brief = fallback_brief(Story(id="s", primary=it, members=[it]), ["pt-BR"])

    summary = brief.text["pt-BR"].summary
    assert len(summary) <= 400 and summary.endswith("…")
    assert lede.startswith(summary.removesuffix("…") + " ")  # whole words only


def test_Should_ShowHowLongTheRunTook_When_TheReportIsWritten(ctx):
    from datetime import timedelta

    from herald.pipeline.report import format_report

    ctx.stats.finished_at = ctx.stats.started_at + timedelta(minutes=12, seconds=5)
    header = format_report(ctx.stats, "Europe/Lisbon").splitlines()[0]
    assert header.endswith("took 12m 05s  (Europe/Lisbon)")
