"""Operator alert when a run fails: chat channels only, secrets redacted."""

import json
from datetime import date

import httpx

from herald.notify import alert_all
from herald.pipeline.run import send_failure_alert
from tests.conftest import make_ctx


def _ctx(tmp_path, sent: list):
    def handler(req: httpx.Request) -> httpx.Response:
        sent.append((req.url.host, json.loads(req.content or b"{}")))
        return httpx.Response(200, json={"ok": True})

    ctx = make_ctx(tmp_path, transport=httpx.MockTransport(handler))
    ctx.cfg.notifiers = [
        {"type": "telegram", "enabled": True, "bot_token": "T", "chat_id": "42"},
        {"type": "email", "enabled": True, "smtp_host": "smtp.example", "from_addr": "a@b.c"},
        {"type": "slack", "enabled": False, "webhook_url": "https://hooks.slack.example/x"},
    ]
    return ctx


async def test_Should_AlertChatChannelsOnly_When_RunFails(tmp_path):
    sent: list = []
    ctx = _ctx(tmp_path, sent)
    results = await alert_all(ctx, date(2026, 11, 30), "**Herald failed**")
    assert [r.notifier for r in results] == ["telegram"]  # email = subscribers, never alerted
    assert sent[0][0] == "api.telegram.org" and sent[0][1]["chat_id"] == "42"


async def test_Should_RedactSecretsInAlert(tmp_path):
    sent: list = []
    ctx = _ctx(tmp_path, sent)
    err = RuntimeError("GET https://api.example/x?api_key=s3cret failed")
    await send_failure_alert(ctx, date(2026, 11, 30), err)
    text = sent[0][1]["text"]
    assert "2026-11-30" in text and "RuntimeError" in text
    assert "s3cret" not in text and "api_key=[redacted]" in text


async def test_Should_WriteTheAlertInEachChannelsLanguage_When_RunFails(tmp_path):
    sent: list = []
    ctx = _ctx(tmp_path, sent)
    ctx.cfg.notifiers[0]["languages"] = ["de", "en"]
    ctx.cfg.notifiers[2] |= {"enabled": True, "languages": ["fr"]}
    await send_failure_alert(ctx, date(2026, 11, 30), RuntimeError("boom"))
    by_host = {host: json.dumps(body, ensure_ascii=False) for host, body in sent}
    telegram, slack = by_host["api.telegram.org"], by_host["hooks.slack.example"]
    assert "Herald: Das Briefing vom 2026-11-30 ist fehlgeschlagen" in telegram
    assert "(Lauf test-run)" in telegram and "Bericht: " in telegram
    assert "Herald : échec du briefing du 2026-11-30" in slack and "RuntimeError: boom" in slack


async def test_Should_WriteTheAlertInPortuguese_When_TheChannelKeepsTheDefaultLanguage(tmp_path):
    sent: list = []
    ctx = _ctx(tmp_path, sent)
    await send_failure_alert(ctx, date(2026, 11, 30), RuntimeError("boom"))
    assert "Herald: o briefing de 2026-11-30 falhou" in sent[0][1]["text"]
    assert "Relatório: " in sent[0][1]["text"]
