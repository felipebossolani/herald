"""MCP tools for chat bots and the bearer-token guard of the HTTP transport."""

import asyncio
import json
import shutil
from pathlib import Path

import httpx
import pytest

from herald import mcp_server
from herald.mcp_server import bearer_guard, split_sections

ROOT = Path(__file__).parent.parent
BRIEFING = """---
title: "Herald"
---

2 destaques.

## Mercados Brasil

### Copom mantém Selic

Texto.

## Esportes Brasil

### Palmeiras campeão

Texto.
"""


@pytest.fixture
def deployment(tmp_path, monkeypatch):
    shutil.copy(ROOT / "config.example.json", tmp_path / "config.json")
    (tmp_path / "profiles").symlink_to(ROOT / "profiles")
    (tmp_path / "sources").symlink_to(ROOT / "sources")
    out = tmp_path / "data" / "briefings"
    out.mkdir(parents=True)
    (out / "2026-11-28.pt-BR.md").write_text("old")
    (out / "2026-11-29.pt-BR.md").write_text(BRIEFING)
    monkeypatch.setenv("HERALD_CONFIG", str(tmp_path / "config.json"))
    return tmp_path


def test_Should_SplitBriefingIntoSections():
    header, sections = split_sections(BRIEFING)
    assert header == "2 destaques."
    assert list(sections) == ["Mercados Brasil", "Esportes Brasil"]
    assert sections["Esportes Brasil"].startswith("### Palmeiras")


def test_Should_ReturnLatestBriefing_When_NoDateGiven(deployment):
    res = mcp_server.herald_briefing()
    assert res["date"] == "2026-11-29" and "Copom" in res["markdown"]


def test_Should_KeepTheDeliveredBriefing_When_ADryRunRendersTheSameDay(tmp_path):
    """A dry run writes <date>.<lang>.dry-run.md: the briefing a real run delivered that day
    stays as it was, and the readers of data/briefings (bot, MCP, preview) never see it (#185)."""
    from herald.pipeline.render import briefing_files
    from herald.pipeline.run import local_day, stage_render
    from tests.conftest import make_ctx

    ctx = make_ctx(tmp_path)
    delivered = stage_render(ctx, [])[1]
    for path in delivered.values():
        path.write_text("delivered")
    ctx.dry_run = True

    dry = stage_render(ctx, [])[1]

    day = local_day(ctx).isoformat()
    assert {p.name for p in dry.values()} == {f"{day}.{lang}.dry-run.md" for lang in dry}
    assert all(p.read_text() == "delivered" for p in delivered.values())
    assert briefing_files(ctx.cfg) == sorted(delivered.values(), reverse=True)


def test_Should_ServeTheRealBriefing_When_ANewerDryRunExists(deployment):
    out = deployment / "data" / "briefings"
    (out / "2026-11-30.pt-BR.dry-run.md").write_text("dry run")

    res = mcp_server.herald_briefing()

    assert res["date"] == "2026-11-29" and "Copom" in res["markdown"]


def test_Should_ReturnEveryEditionInTimeOrder_When_TheDayHasSeveral(deployment):
    """`run --scheduled` with per-category times: one file per edition, read in time order."""
    out = deployment / "data" / "briefings"
    evening = (
        "# Herald · 20:00\n\n1 destaque.\n\n## Mercados EUA\n\n### Fed corta juros\n\nTexto.\n"
    )
    (out / "2026-11-29.2000.pt-BR.md").write_text(evening)
    (out / "2026-11-29.0700.pt-BR.md").write_text("# Herald · 07:00\n\nNada.\n")
    (out / "2026-11-29.2100.pt-BR.dry-run.md").write_text("dry run")

    res = mcp_server.herald_briefing()

    assert res["date"] == "2026-11-29" and res["editions"] == [None, "07:00", "20:00"]
    md = res["markdown"]
    assert md.index("Copom") < md.index("· 07:00") < md.index("Fed corta") and "dry run" not in md
    assert res["sections"] == ["Mercados Brasil", "Esportes Brasil", "Mercados EUA"]
    one = mcp_server.herald_briefing(category="us-markets")
    assert "Fed corta" in one["markdown"] and "Copom" not in one["markdown"]


def test_Should_ReturnOneSection_When_CategoryGiven(deployment):
    res = mcp_server.herald_briefing(category="br-sports")
    assert res["category"] == "Esportes Brasil"
    assert "Palmeiras" in res["markdown"] and "Copom" not in res["markdown"]
    missing = mcp_server.herald_briefing(category="eu-sports")
    assert missing["markdown"] == "" and "Mercados Brasil" in missing["sections"]


def test_Should_RaiseClearError_When_NoBriefingForDate(deployment):
    with pytest.raises(ValueError, match="no pt-BR briefing found for 2026-01-01"):
        mcp_server.herald_briefing(date="2026-01-01")


def test_Should_FollowAndUnfollowCategories(deployment):
    before = {c["id"] for c in mcp_server.herald_categories() if c["followed"]}
    assert "br-sports" not in before
    mcp_server.herald_follow(["sports"])
    mcp_server.herald_unfollow(["us-sports"])
    raw = json.loads((deployment / "config.json").read_text())["profiles"]["enabled"]
    assert "br-sports" in raw and "eu-sports" in raw and "us-sports" not in raw


def test_Should_RejectHttpRequests_When_TokenMissingOrWrong():
    async def ok_app(scope, receive, send):
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    app = bearer_guard(ok_app, "s3cret-token-0123456789")

    async def call(headers):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://h") as c:
            return (await c.post("/mcp", headers=headers)).status_code

    assert asyncio.run(call({})) == 401
    assert asyncio.run(call({"Authorization": "Bearer wrong"})) == 401
    assert asyncio.run(call({"Authorization": "Bearer s3cret-token-0123456789"})) == 200


def test_Should_RefuseHttp_When_TokenNotSet(deployment, monkeypatch):
    monkeypatch.delenv("HERALD_MCP_TOKEN", raising=False)
    with pytest.raises(SystemExit, match="HERALD_MCP_TOKEN"):
        mcp_server.main(["--http"])
