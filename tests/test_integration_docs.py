"""Agent platform recipes (docs/integrations): every snippet parses, every Herald config works."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import tomllib
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from herald import mcp_server
from herald.config import Config, interpolate
from herald.devsink import load_schema
from herald.notify.webhook import (
    EVENTS,
    FORMATS,
    SIGNATURE_HEADER,
    WebhookNotifier,
    sw_verify,
    verify,
)
from tests.conftest import make_ctx
from tests.fakes.webhook import FakeReceiver
from tests.test_notify import briefing

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs" / "integrations"
RECIPES = sorted(p for p in DOCS.glob("*.md") if p.name != "README.md")
MARKER = "<!-- herald-config -->"
PARSERS = {"json": json.loads, "yaml": yaml.safe_load, "toml": tomllib.loads}
WEBHOOK_KEYS = {
    "type", "enabled", "name", "languages", "url", "auth", "headers", "events", "format",
    "template", "timeout_s", "alerts", "max_body_bytes",
}  # fmt: skip
SCHEMA = Draft202012Validator(load_schema())
_FENCE = re.compile(r"^```(\w*)\n(.*?)^```", re.M | re.S)
_ENV = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


def snippets() -> list[tuple[str, str, str, bool]]:
    """(id, language, body, marked as Herald config) for every fenced block in the recipes."""
    out = []
    for path in [DOCS / "README.md", *RECIPES]:
        text = path.read_text(encoding="utf-8")
        for m in _FENCE.finditer(text):
            before = text[: m.start()].rstrip().splitlines()
            marked = bool(before) and before[-1].strip() == MARKER
            line = text.count("\n", 0, m.start()) + 1
            out.append((f"{path.name}:{line}", m.group(1), m.group(2), marked))
    return out


SNIPPETS = snippets()
PARSEABLE = [s for s in SNIPPETS if s[1] in PARSERS]
HERALD = [s for s in SNIPPETS if s[3]]


def test_Should_HaveRecipesAndConfigSnippets_When_DocsExist():
    assert len(RECIPES) >= 5
    assert len(HERALD) >= 4, f"expected a {MARKER} snippet per webhook recipe"


@pytest.mark.parametrize("snippet", PARSEABLE, ids=[s[0] for s in PARSEABLE])
def test_Should_Parse_When_SnippetIsJsonYamlOrToml(snippet):
    _, lang, body, _ = snippet
    assert PARSERS[lang](body) is not None


def notifier_entries(body: str) -> list[dict]:
    """A marked snippet is one notifier entry or a config fragment with `notifiers`."""
    raw = json.loads(body)
    fragment = raw if "notifiers" in raw else {"notifiers": [raw]}
    Config.model_validate(fragment)
    return fragment["notifiers"]


@pytest.mark.parametrize("snippet", HERALD, ids=[s[0] for s in HERALD])
async def test_Should_DeliverValidEvents_When_HeraldConfigSnippetIsUsed(
    snippet, tmp_path, monkeypatch
):
    _, lang, body, _ = snippet
    assert lang == "json", "Herald config is JSON"
    # Standard Webhooks secrets must be whsec_ + base64
    whsec = {
        n for raw in notifier_entries(body) if (raw.get("auth") or {}).get("type") == "standard-webhooks"
        for n in _ENV.findall(raw["auth"].get("secret", ""))
    }  # fmt: skip
    for name in set(_ENV.findall(body)):
        value = f"test-{name.lower()}-0123456789"
        if name.endswith("_URL"):
            value = f"https://agent.example/{value}"
        if name in whsec:
            value = "whsec_" + base64.b64encode(name.encode()).decode()
        monkeypatch.setenv(name, value)
    for raw in notifier_entries(body):
        assert raw["type"] == "webhook"
        assert set(raw) <= WEBHOOK_KEYS, set(raw) - WEBHOOK_KEYS
        assert set(raw.get("events", EVENTS)) <= set(EVENTS)
        assert raw.get("format", "full") in FORMATS
        conf = interpolate(raw)
        rx = FakeReceiver()
        n = WebhookNotifier(conf, make_ctx(tmp_path, rx.transport))
        results = [await n.send(briefing()), await n.alert(briefing().day, "boom", "boom")]
        assert all(r.ok for r in results), [r.detail for r in results]
        for request in rx.requests:
            payload = json.loads(request.content)  # templates must render valid JSON
            if "template" not in conf and conf.get("format", "full") == "full":
                SCHEMA.validate(payload)
            auth = conf.get("auth") or {}
            if auth.get("type") == "hmac":
                sig = request.headers[SIGNATURE_HEADER]
                assert verify(auth["secret"], sig, request.content)
            if auth.get("type") == "standard-webhooks":
                assert sw_verify(auth["secret"], request.headers, request.content)
            if conf.get("max_body_bytes"):
                assert len(request.content) <= conf["max_body_bytes"]
            if auth.get("type") == "bearer":
                assert request.headers["Authorization"] == f"Bearer {auth['token']}"


def test_Should_NameOnlyRealMcpTools_When_RecipesMentionHeraldTools():
    tools = {t.name for t in asyncio.run(mcp_server.mcp.list_tools())}
    for path in [DOCS / "README.md", *RECIPES]:
        named = set(re.findall(r"\bherald_[a-z_]+\b", path.read_text(encoding="utf-8")))
        assert named <= tools, f"{path.name}: unknown tools {named - tools}"


def test_Should_LinkEveryRecipe_When_IndexAndReadmesAreRead():
    index = (DOCS / "README.md").read_text(encoding="utf-8")
    for path in RECIPES:
        assert f"]({path.name})" in index, f"{path.name} missing from the index"
    for readme in sorted(p.name for p in ROOT.glob("README*.md")):
        text = (ROOT / readme).read_text(encoding="utf-8")  # README.pt-BR links the translation
        assert re.search(r"\(docs/(pt-BR/)?integrations/README\.md\)", text), readme
