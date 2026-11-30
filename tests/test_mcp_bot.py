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
