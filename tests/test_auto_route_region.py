"""`route: auto` sources stay in their own region (#194): a Brazil-only setup got Spanish and
Italian stories from European outlets under Mercados Brasil and Regulação Brasil."""

from pathlib import Path

import httpx
import pytest

from herald.catalog import REGION_OF, load_catalog
from herald.config import load_config
from herald.pipeline import run as pipeline
from herald.pipeline.prefilter import candidates, prefilter
from herald.profiles import Profile
from tests.conftest import fixture_bytes, make_ctx, make_item, spec

ROOT = Path(__file__).resolve().parent.parent


def profile(pid: str, category: str | None, keywords: list[str]) -> Profile:
    return Profile(id=pid, description=pid, keywords=keywords, category=category)


PROFILES = {
    "br-markets": profile("br-markets", "brazil", ["dividendos", "Ibovespa"]),
    "eu-economy": profile("eu-economy", "europe", ["dividendos", "BCE"]),
    "global-macro": profile("global-macro", "global", ["dividendos", "FMI"]),
    "science": profile("science", "topics", ["pesquisa"]),
}


@pytest.mark.parametrize(
    ("region", "expected"),
    [
        ("brazil", ["br-markets", "global-macro", "science"]),
        ("europe", ["eu-economy", "global-macro", "science"]),
        (None, ["global-macro", "science"]),
    ],
)
def test_Should_OfferOnlyItsRegionAndCrossRegionCategories_When_RouteIsAuto(region, expected):
    assert candidates("auto", PROFILES, region) == expected


def test_Should_KeepFixedRoutes_When_TheSourceIsFromAnotherRegion():
    assert candidates(["br-markets", "eu-economy"], PROFILES, "us") == ["br-markets", "eu-economy"]


def test_Should_KeepAForeignAutoStoryOutOfBrazilCategories_When_ItMatchesTheirKeywords(tmp_path):
    ctx = make_ctx(tmp_path)
    ctx.profiles = {k: PROFILES[k] for k in ("br-markets", "global-macro")}
    ctx.specs = {
        "cinco-dias": spec("cinco-dias", country="ES"),
        "valor": spec("valor", country="BR"),
    }
    spanish = make_item("Las cotizadas reparten dividendos e Ibovespa", source="cinco-dias", tier=1)
    brazilian = make_item("Empresas pagam dividendos e Ibovespa sobe", source="valor", tier=1)
    kept = {i.source_id: i for i in prefilter(ctx, [spanish, brazilian])}
    assert "br-markets" not in kept["cinco-dias"].relevance
    assert kept["cinco-dias"].profiles == ["global-macro"]
    assert kept["valor"].profiles[0] == "br-markets"


async def test_Should_NotFetchAForeignAutoSource_When_OnlyAnotherRegionIsFollowed(tmp_path):
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.host)
        return httpx.Response(200, content=fixture_bytes("rss/infomoney.xml"))

    ctx = make_ctx(tmp_path, transport=httpx.MockTransport(handler))
    ctx.profiles = {"br-markets": PROFILES["br-markets"]}
    feeds = {"el-pais": "ES", "folha": "BR", "unknown": None}
    ctx.specs = {
        sid: spec(sid, country=c, status="ok", tier=1, feed_url=f"https://{sid}.test/feed")
        for sid, c in feeds.items()
    }
    await pipeline.stage_fetch(ctx)
    assert asked == ["folha.test"]


def test_Should_KnowTheRegionOfEveryAutoSource_When_TheCatalogShips():
    """An `auto` source with no known region would reach no regional category at all."""
    cfg = load_config(ROOT / "config.example.json")
    unknown = [s.id for s in load_catalog(cfg) if s.route == "auto" and s.region is None]
    assert not unknown
    assert set(REGION_OF.values()) <= {"brazil", "us", "canada", "latam", "europe", "apac",
                                       "oceania", "mea"}  # fmt: skip
