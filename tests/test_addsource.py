"""`herald sources add`: feed discovery, AI-proposed entry, confirmation, append."""

import json
from datetime import UTC, datetime
from email.utils import format_datetime

import httpx
import pytest
import yaml

from herald.addsource import add_command
from herald.ai.base import Completion, NoLLM, Usage
from herald.catalog import load_catalog
from herald.http import Fetcher

from .conftest import FIXTURES, make_config

SITE = "https://folhadomercado.example"


class ReplyLLM:
    model = "fake"

    def __init__(self, reply: dict):
        self.reply, self.prompts = reply, []

    async def complete(self, system, user, **kw):
        self.prompts.append(user)
        return Completion(json.dumps(self.reply), Usage(), "fake")


def _transport(robots: str = "") -> httpx.MockTransport:
    feed = (FIXTURES / "addsource/feed.xml").read_text()
    feed = feed.replace("{date}", format_datetime(datetime.now(UTC)))
    pages = {
        "/robots.txt": robots,
        "/": (FIXTURES / "addsource/site.html").read_text(),
        "/feed/": feed,
    }

    def handler(req: httpx.Request) -> httpx.Response:
        body = pages.get(req.url.path)
        return httpx.Response(200, text=body) if body is not None else httpx.Response(404)

    return httpx.MockTransport(handler)


def _fetcher(cfg, robots: str = "") -> Fetcher:
    client = httpx.AsyncClient(transport=_transport(robots))
    f = Fetcher("Herald-test", cfg.sources.rate_limit, client=client)
    f.limits.per_host_interval_s = 0
    return f


@pytest.fixture
def cfg(tmp_path):
    cfg = make_config(tmp_path)
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources/br-news.yaml").write_text(
        "# Brazilian outlets\n- id: g1\n  name: g1\n  site: https://g1.globo.com\n  type: rss\n"
    )
    (tmp_path / "sources/global.yaml").write_text("[]\n")
    return cfg


def test_Should_DiscoverFeedAndAppendAiEntry_When_Confirmed(cfg, tmp_path):
    llm = ReplyLLM(
        {"id": "folha-do-mercado", "name": "Folha do Mercado", "country": "br", "lang": "pt-BR",
         "tier": 2, "paywall": False, "route": ["markets", "not-a-category"],
         "file": "br-news.yaml", "reason": "Brazilian markets outlet"}
    )  # fmt: skip
    out: list[str] = []
    code = add_command(
        cfg, [SITE], ask=lambda _: "y", say=out.append, fetcher=_fetcher(cfg), llm=llm
    )
    assert code == 0
    text = (tmp_path / "sources/br-news.yaml").read_text()
    assert text.startswith("# Brazilian outlets")  # existing content untouched
    new = next(s for s in load_catalog(cfg) if s.id == "folha-do-mercado")
    assert new.feed_url == f"{SITE}/feed/"
    assert new.route == ["markets"]  # unknown category dropped
    assert new.country == "BR" and new.status == "ok" and new.last_item_at
    assert "Copom mantém Selic" in llm.prompts[0] and "markets" in llm.prompts[0]


def test_Should_LeaveCatalogUntouched_When_Declined(cfg, tmp_path):
    before = (tmp_path / "sources/br-news.yaml").read_text()
    add_command(cfg, [SITE], ask=lambda _: "n", say=lambda _: None, fetcher=_fetcher(cfg),
                llm=ReplyLLM({"name": "X", "file": "br-news.yaml"}))  # fmt: skip
    assert (tmp_path / "sources/br-news.yaml").read_text() == before
    assert (tmp_path / "sources/global.yaml").read_text() == "[]\n"


def test_Should_Refuse_When_RobotsDisallows(cfg):
    out: list[str] = []
    code = add_command(cfg, [SITE], yes=True, say=out.append,
                       fetcher=_fetcher(cfg, robots="User-agent: *\nDisallow: /\n"),
                       llm=ReplyLLM({}))  # fmt: skip
    assert code == 1
    assert any("blocked" in line for line in out)
    assert len(load_catalog(cfg)) == 1


def test_Should_Refuse_When_AlreadyInCatalog(cfg):
    out: list[str] = []
    code = add_command(cfg, ["https://www.g1.globo.com/"], yes=True, say=out.append,
                       fetcher=_fetcher(cfg), llm=ReplyLLM({}))  # fmt: skip
    assert code == 1
    assert any("already in the catalog as 'g1'" in line for line in out)


def test_Should_UseFeedDefaults_When_NoAiProvider(cfg, tmp_path):
    add_command(cfg, [f"{SITE}/feed/"], yes=True, file="global.yaml", say=lambda _: None,
                fetcher=_fetcher(cfg), llm=NoLLM())  # fmt: skip
    [entry] = yaml.safe_load((tmp_path / "sources/global.yaml").read_text())
    assert entry["name"] == "Folha do Mercado"
    assert entry["lang"] == "pt-BR" and entry["route"] == "auto" and entry["tier"] == 2
    assert entry["site"] == SITE  # a feed URL given directly: site is its origin
