"""Every vendor channel against its contract, with a long briefing in the six languages.

`herald notify preview` runs each notifier unchanged (recording transport, network off). Every
request it records must satisfy the vendor's contract in tests/contracts/ (or the published
webhook schema) and the vendor's size limits, and the messages of each language together must
carry every story: chunking may split a briefing, never drop part of it.
"""

from __future__ import annotations

import html
import json
import re
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from jsonschema import Draft202012Validator

import herald.preview as preview_module
from herald.notify import telegram as tg
from herald.preview import Recorded, preview
from tests.fakes import (
    discord,
    google_chat,
    matrix,
    ntfy,
    pushover,
    resend,
    slack,
    teams,
    whatsapp,
)
from tests.fakes.telegram import validator as telegram_validator
from tests.long_briefing import LANGUAGES, STORIES, long_briefing
from tests.test_preview import sample_config

ROOT = Path(__file__).resolve().parents[1]
LONG = long_briefing()
MARKER = re.compile(r"\(#(\d{2})\)")
EVENT = Draft202012Validator(
    json.loads((ROOT / "docs" / "schemas" / "herald-event-v1.json").read_text())
)


def violations(validator: Draft202012Validator, body: dict) -> list[str]:
    return [e.message[:200] for e in sorted(validator.iter_errors(body), key=str)]


def strings(value) -> list[str]:
    """Every string inside a decoded JSON body."""
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings(v)]
    return [value] if isinstance(value, str) else []


def utf16_units(text: str) -> int:
    return len(text.encode("utf-16-le")) // 2


# per channel: check one recorded request, return the texts that carry the briefing
def check_telegram(req: Recorded) -> list[str]:
    assert req.url.endswith("/sendMessage")
    body = json.loads(req.body)
    assert not violations(telegram_validator("sendMessageRequest"), body)
    # Telegram counts the text after entity parsing, in UTF-16 code units
    visible = html.unescape(re.sub(r"<[^>]+>", "", body["text"]))
    assert utf16_units(visible) <= 4096
    return [body["text"]]


def check_slack(req: Recorded) -> list[str]:
    body = json.loads(req.body)
    assert not violations(slack.VALIDATOR, body)
    return [b["text"]["text"] for b in body["blocks"]]


def check_discord(req: Recorded) -> list[str]:
    body = json.loads(req.body)
    assert not violations(discord.VALIDATOR, body)
    return [body["content"]]


def check_teams(req: Recorded) -> list[str]:
    assert len(req.body.encode()) <= teams.MAX_BYTES
    body = json.loads(req.body)
    assert not violations(teams.VALIDATOR, body)
    return strings(body)


def check_google_chat(req: Recorded) -> list[str]:
    assert len(req.body.encode()) <= google_chat.MAX_BYTES
    body = json.loads(req.body)
    assert not violations(google_chat.VALIDATOR, body)
    return strings(body["cardsV2"])


def check_matrix(req: Recorded) -> list[str]:
    assert req.method == "PUT" and len(req.body.encode()) <= matrix.MAX_CONTENT_BYTES
    body = json.loads(req.body)
    assert not violations(matrix.VALIDATOR, body)
    return [body["body"]]


def check_whatsapp(req: Recorded) -> list[str]:
    body = json.loads(req.body)
    assert not violations(whatsapp.VALIDATOR, body)
    return [body["text"]["body"]] if body["type"] == "text" else []


def check_ntfy(req: Recorded) -> list[str]:
    body = json.loads(req.body)
    assert not violations(ntfy.VALIDATOR, body)
    assert len(body["message"].encode()) <= 4096 and len(body["title"].encode()) <= 1024
    return []


def check_pushover(req: Recorded) -> list[str]:
    form = parse_qs(req.body, keep_blank_values=True, strict_parsing=True)
    body = {k: v[0] for k, v in form.items()}
    assert not violations(pushover.VALIDATOR, body)
    return []


def check_resend(req: Recorded) -> list[str]:
    headers = {k.lower(): v for k, v in req.headers}
    assert not violations(resend.HEADERS_VALIDATOR, headers)
    body = json.loads(req.body)
    assert not violations(resend.VALIDATOR, body)
    return []


def check_webhook(req: Recorded) -> list[str]:
    body = json.loads(req.body)
    assert not violations(EVENT, body)
    return [body["data"]["markdown"]]


def check_webhook_capped(req: Recorded) -> list[str]:
    # OpenBot's 64 KiB cap: the envelope does not fit, so a truncated `markdown` body goes
    assert len(req.body.encode()) <= 64 * 1024
    body = json.loads(req.body)
    assert set(body) == {"id", "type", "title", "markdown"} and body["markdown"]
    return []


CHANNELS: dict[str, tuple[str, dict, Callable[[Recorded], list[str]], bool]] = {
    # id: (notifier type, config overrides, check, carries the full briefing)
    "telegram": ("telegram", {}, check_telegram, True),
    "slack": ("slack", {}, check_slack, True),
    "discord": ("discord", {}, check_discord, True),
    "teams": ("teams", {"interval_s": 0}, check_teams, True),
    "google_chat": ("google_chat", {"interval_s": 0}, check_google_chat, True),
    "matrix": ("matrix", {}, check_matrix, True),
    "whatsapp-text": ("whatsapp", {"mode": "text"}, check_whatsapp, True),
    "whatsapp-template": ("whatsapp", {}, check_whatsapp, False),
    "ntfy": ("ntfy", {}, check_ntfy, False),
    "pushover": ("pushover", {}, check_pushover, False),
    "email-resend": ("email", {"transport": "resend"}, check_resend, False),
    "webhook": ("webhook", {}, check_webhook, True),
    "webhook-capped": ("webhook", {"max_body_bytes": 64 * 1024}, check_webhook_capped, False),
}


@pytest.fixture(autouse=True)
def no_pacing(monkeypatch):
    """Telegram paces messages about a second apart: ~120 of them here would take two minutes."""

    async def instant(seconds):
        return None

    monkeypatch.setattr(tg, "_sleep", instant)


@pytest.mark.parametrize("channel", list(CHANNELS))
async def test_Should_MeetTheVendorContract_When_SendingALongBriefingInSixLanguages(
    channel, tmp_path, monkeypatch
):
    kind, overrides, check, full = CHANNELS[channel]
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    cfg.output.languages = list(LANGUAGES)
    conf = next(c for c in cfg.notifiers if c["type"] == kind)
    conf.update(overrides, languages=list(LANGUAGES))
    if kind == "whatsapp":
        conf["template_languages"] = {}
    monkeypatch.setattr(preview_module, "sample_data", lambda: LONG)

    recorder = await preview(cfg, sample=True, channel=kind, out=lambda s: None)

    assert [r.ok for r in recorder.results] == [True] * len(LANGUAGES), recorder.results
    texts: dict[str, list[str]] = {lang: [] for lang in LANGUAGES}
    for req in recorder.requests:
        lang = req.notifier.split("(")[1].rstrip(")")
        texts[lang] += check(req)
    if full:
        for lang, parts in texts.items():
            found = {int(n) for part in parts for n in MARKER.findall(part)}
            assert found == set(range(1, STORIES + 1)), f"{lang}: stories missing after chunking"
