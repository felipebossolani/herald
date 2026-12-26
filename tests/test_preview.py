"""`herald notify preview`: every notifier runs offline, output is redacted, nothing is sent."""

from __future__ import annotations

import hashlib
import json
import re
import socket
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from herald.cli import main
from herald.config import Config, interpolate
from herald.models import Brief, BriefText, SourceRef
from herald.notify import NOTIFIERS, DeliveryResult, Notifier, _load_plugins
from herald.notify import telegram as tg
from herald.preview import Sanitizer, preview, stored_data
from herald.store import Store

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "config.example.json"
SECRET_VAR = re.compile(r"TOKEN|SECRET|PASSWORD|KEY|WEBHOOK_URL|USER|CHAT_ID|TOPIC")


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(seconds):
        return None

    monkeypatch.setattr(tg, "_sleep", instant)


def env_value(name: str) -> str:
    """A plausible dummy per variable: URLs must parse, a sender must be an address."""
    slug = name.lower().replace("_", "-")
    if "URL" in name:
        return f"https://{slug}.example.net/path-secret-{slug}"
    if name.startswith("PUSHOVER_"):  # Pushover keys: 30 letters and digits
        return (name.replace("_", "") * 3)[:30]
    if name.endswith("_FROM"):
        return "Herald <herald@example.com>"
    return f"secret-{slug}-value"


def sample_config(tmp_path: Path, monkeypatch, enable: bool = True) -> tuple[Config, dict]:
    """config.example.json with every notifier enabled and every ${VAR} set to a dummy."""
    raw = json.loads(EXAMPLE.read_text(encoding="utf-8"))
    raw.pop("$schema", None)
    names = set(re.findall(r"\$\{([A-Za-z_][A-Za-z0-9_]*)", json.dumps(raw["notifiers"])))
    env = {n: env_value(n) for n in names}
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    for conf in raw["notifiers"]:
        conf["enabled"] = enable
    raw["data_dir"] = str(tmp_path / "data")
    cfg = Config.model_validate(interpolate(raw))
    cfg.base_dir = ROOT
    return cfg, env


def by_notifier(recorder) -> dict[str, list]:
    out: dict[str, list] = {}
    for req in recorder.requests:
        out.setdefault(req.notifier.split(" ")[0], []).append(req)
    return out


def test_Should_ListEveryRegisteredNotifier_When_ReadingTheExampleConfig():
    _load_plugins()
    types = {c["type"] for c in json.loads(EXAMPLE.read_text())["notifiers"]}
    assert set(NOTIFIERS) <= types, "add every notifier to config.example.json"


async def test_Should_RecordRequestsForEveryNotifier_When_PreviewingTheSample(
    tmp_path, monkeypatch
):
    cfg, env = sample_config(tmp_path, monkeypatch)
    lines: list[str] = []
    recorder = await preview(cfg, sample=True, out=lines.append)
    output = "\n".join(lines)

    recorded = by_notifier(recorder)
    assert set(NOTIFIERS) <= set(recorded), f"no request from {set(NOTIFIERS) - set(recorded)}"
    assert "-> failed" not in output
    smtp = recorded["email"][0]
    assert smtp.method == "SMTP" and "Copom" in smtp.body
    assert recorded["telegram"][0].url.endswith("/sendMessage")
    # secrets and personal data never reach the output
    for name, value in env.items():
        if SECRET_VAR.search(name):
            assert value not in output, name
    assert "+5511999990000" not in output and "+55…00" in output
    assert "reader.pt-br@example.com" not in output
    assert "/bot***/sendMessage" in output and "Bearer ***" in output
    assert "https://slack-webhook-url.example.net/***" in output


async def test_Should_PreviewTheFailureAlert_When_AlertIsSet(tmp_path, monkeypatch):
    cfg, _ = sample_config(tmp_path, monkeypatch)
    lines: list[str] = []
    recorder = await preview(cfg, sample=True, alert=True, out=lines.append)

    recorded = by_notifier(recorder)
    assert {"telegram", "slack", "discord", "webhook"} <= set(recorded)
    assert "email" not in recorded and "whatsapp" not in recorded  # alerts off by default
    assert '"type": "run.failed"' in "\n".join(lines)
    assert "alerts are off for this channel, skipped" in "\n".join(lines)


SAMPLE_HEADLINES = {
    "pt-BR": "Copom mantém a Selic",
    "en": "Brazil's central bank holds the Selic rate",
    "es": "El Banco Central de Brasil mantiene la tasa Selic",
    "fr": "La banque centrale brésilienne maintient le taux Selic",
    "it": "La banca centrale brasiliana lascia invariato il tasso Selic",
    "de": "Brasiliens Zentralbank belässt den Leitzins Selic",
    "nl": "Braziliaanse centrale bank houdt Selic-rente vast",
    "pl": "Bank centralny Brazylii utrzymuje stopę Selic",
    "tr": "Brezilya Merkez Bankası Selic faizini sabit tuttu",
    "id": "Bank sentral Brasil tahan suku bunga Selic",
    "ja": "ブラジル中銀、政策金利を据え置き",
    "ko": "브라질 중앙은행, 기준금리 동결",
}


async def test_Should_PreviewTheSampleInEveryLanguage_When_AChannelHasThemAll(
    tmp_path, monkeypatch
):
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    cfg.output.languages = list(SAMPLE_HEADLINES)
    conf = next(c for c in cfg.notifiers if c["type"] == "slack")
    conf["languages"] = list(SAMPLE_HEADLINES)
    recorder = await preview(cfg, sample=True, channel="slack", out=lambda s: None)
    bodies = {r.notifier: r.body for r in recorder.requests}
    for lang, headline in SAMPLE_HEADLINES.items():
        assert headline in bodies[f"slack ({lang})"], lang


async def test_Should_PreviewTheAlertInTheChannelsLanguage_When_AlertIsSet(tmp_path, monkeypatch):
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    next(c for c in cfg.notifiers if c["type"] == "discord")["languages"] = ["it"]
    recorder = await preview(cfg, sample=True, alert=True, channel="discord", out=lambda s: None)
    (req,) = recorder.requests
    assert "il briefing del 2026-11-30 non è andato a buon fine" in json.loads(req.body)["content"]


async def test_Should_RunADisabledChannel_When_ChannelIsGiven(tmp_path, monkeypatch):
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    recorder = await preview(cfg, sample=True, channel="discord", out=lambda s: None)
    assert {r.notifier.split(" ")[0] for r in recorder.requests} == {"discord"}

    with pytest.raises(ValueError, match="no enabled notifier"):
        await preview(cfg, sample=True, out=lambda s: None)
    with pytest.raises(ValueError, match="unknown channel"):
        await preview(cfg, sample=True, channel="pigeon", out=lambda s: None)


async def test_Should_FailClosed_When_ANotifierOpensItsOwnClient(tmp_path, monkeypatch):
    class Rogue(Notifier):
        type = "rogue"

        async def send(self, briefing):
            async with httpx.AsyncClient() as client:
                await client.post("https://example.com/leak", json={"x": 1})
            return DeliveryResult(self.type, True, "leaked")

    monkeypatch.setitem(NOTIFIERS, "rogue", Rogue)
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    cfg.notifiers.append({"type": "rogue", "enabled": True})
    connect = socket.socket.connect
    lines: list[str] = []
    recorder = await preview(cfg, sample=True, out=lines.append)

    output = "\n".join(lines)
    assert recorder.requests == []
    assert "network access is disabled in preview" in output and "-> failed" in output
    assert socket.socket.connect is connect  # restored afterwards


def seed_store(data: Path) -> None:
    store = Store(data / "herald.db")
    stats = {"started_at": datetime(2026, 11, 29, 12, tzinfo=UTC).isoformat(), "status": "ok"}
    store.save_run("r1", stats)
    brief = Brief(
        story_id="x",
        profile="br-markets",
        score=9,
        text={"pt-BR": BriefText(headline="Manchete guardada", summary="s")},
        sources=[SourceRef(name="G1", url="https://g1.globo.com")],
    )
    store.save_stage("r1", "briefs", [brief.model_dump(mode="json")])
    store.add_subscriber("ana@example.org", "pt-BR", "test", confirmed=True)
    store.request_chat("telegram", "5550001", "pt-BR")
    store.subscribe_chat("telegram", "5550001", "test")
    store.close()


def digest(data: Path) -> dict[str, str]:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in data.glob("*.db")}


async def test_Should_UseTheStoredBriefingAndSubscribers_When_NotSample(tmp_path, monkeypatch):
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    data = tmp_path / "data"
    (data / "briefings").mkdir(parents=True)
    (data / "briefings" / "2026-11-29.pt-BR.md").write_text("# Herald\n\nBriefing guardado\n")
    seed_store(data)
    tele = next(c for c in cfg.notifiers if c["type"] == "telegram")
    tele["subscribers"] = True
    before = digest(data)

    lines: list[str] = []
    recorder = await preview(cfg, channel="telegram", out=lines.append)
    chats = [json.loads(r.body)["chat_id"] for r in recorder.requests]
    assert "5550001" in chats and "Briefing guardado" in recorder.requests[0].body
    assert "5550001" not in "\n".join(lines)  # chat ids are masked

    recorder = await preview(cfg, channel="whatsapp", day=None, out=lambda s: None)
    assert "Manchete guardada" in recorder.requests[0].body  # stored briefs feed the template

    recorder = await preview(cfg, channel="email", out=lines.append)
    assert recorder.requests[0].method == "SMTP"
    assert "ana@example.org" not in "\n".join(lines)
    assert digest(data) == before  # the real store is never written

    with pytest.raises(ValueError, match="no stored briefing for 2026-11-28"):
        from datetime import date

        await preview(cfg, channel="email", day=date(2026, 11, 28), out=lambda s: None)


async def test_Should_PreviewEachEditionAsItsOwnMessage_When_TheDayHasSeveral(
    tmp_path, monkeypatch
):
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    out = tmp_path / "data" / "briefings"
    out.mkdir(parents=True)
    (out / "2026-11-29.pt-BR.md").write_text("# Herald\n\nManhã guardada\n")
    (out / "2026-11-29.2000.pt-BR.md").write_text("# Herald · 20:00\n\nNoite guardada\n")
    (out / "2026-11-29.2100.pt-BR.dry-run.md").write_text("# Herald\n\nEnsaio\n")
    seed_store(tmp_path / "data")
    next(c for c in cfg.notifiers if c["type"] == "telegram")["subscribers"] = True

    lines: list[str] = []
    recorder = await preview(cfg, channel="telegram", out=lines.append)

    texts = [json.loads(r.body)["text"] for r in recorder.requests]
    morning = [n for n, text in enumerate(texts) if "Manhã" in text]
    evening = [n for n, text in enumerate(texts) if "Noite" in text]
    assert morning and evening and max(morning) < min(evening)  # time order, one each
    assert not any("Ensaio" in text for text in texts)  # a dry run is never previewed
    assert "\n=== telegram (pt-BR)" in lines and "\n=== telegram (20:00 pt-BR)" in lines
    assert "2 editions" in lines[0]


def test_Should_FindTheEditionsStories_When_ItsSlotRanAfterMidnight(tmp_path, monkeypatch):
    """A 23:50 slot first runs at the 00:00 call: the run starts the next day, but its stats
    keep the briefing's day, which is what the preview matches."""
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    data = tmp_path / "data"
    (data / "briefings").mkdir(parents=True)
    (data / "briefings" / "2026-11-29.2350.pt-BR.md").write_text("# Herald · 23:50\n\nNoite\n")
    store = Store(data / "herald.db")
    started = datetime(2026, 11, 30, 3, 0, tzinfo=UTC).isoformat()  # 00:00 in São Paulo
    stats = {"started_at": started, "status": "ok", "day": "2026-11-29", "edition": "23:50"}
    store.save_run("late", stats)
    brief = Brief(
        story_id="y",
        profile="br-sports",
        score=8,
        text={"pt-BR": BriefText(headline="Jogo da noite", summary="s")},
        sources=[SourceRef(name="GE", url="https://ge.globo.com")],
    )
    store.save_stage("late", "briefs", [brief.model_dump(mode="json")])

    (late,) = stored_data(cfg, store, None)
    store.close()

    assert (late.day.isoformat(), late.edition) == ("2026-11-29", "23:50")
    assert [b.text["pt-BR"].headline for b in late.briefs] == ["Jogo da noite"]


def test_Should_RedactSecretsAndMaskPeople_When_Formatting():
    s = Sanitizer(
        {"token": "pushover-app-token", "user": "pushover-user-key", "chat_id": 123456789}
    )
    assert s.header("Authorization", "Bearer abc.def") == "Bearer ***"
    assert s.header("X-Herald-Signature", "t=1,v1=ff") == "***"
    assert s.text("https://api.telegram.org/bot1:AA/sendMessage") == (
        "https://api.telegram.org/bot***/sendMessage"
    )
    form = s.body(
        "token=pushover-app-token&user=pushover-user-key&message=hi", "x-www-form-urlencoded"
    )
    assert form == "token=***\nuser=***\nmessage=hi"
    out = s.body('{"chat_id": 123456789, "text": "mail bob@example.com or +5511988887777"}', "")
    assert "123456789" not in out and "bob@" not in out and "+5511988887777" not in out


def test_Should_ExitZero_When_PreviewingFromTheCli(tmp_path, monkeypatch, capsys):
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    path = tmp_path / "config.json"
    raw = json.loads(EXAMPLE.read_text())
    raw["profiles"] = {**raw.get("profiles", {}), "dir": str(ROOT / "profiles")}
    path.write_text(json.dumps(raw))
    data = str(tmp_path / "data")
    argv = ["--config", str(path), "--data-dir", data, "notify", "preview", "--sample"]
    assert main([*argv, "--channel", "slack"]) == 0
    assert "POST https://slack-webhook-url.example.net/***" in capsys.readouterr().out
    assert main([*argv, "--channel", "pigeon"]) == 2
    assert main(["--config", str(path), "--data-dir", data, "notify", "preview"]) == 2


class FakeSMTP:
    """Our own stand-in for the SMTP connection a live send opens."""

    sent: list = []

    def send_message(self, msg, *args, **kwargs):
        FakeSMTP.sent.append(msg)
        return {}

    def quit(self):
        pass


async def test_Should_SendToStoredSubscribersOnly_When_LiveWithTheSample(tmp_path, monkeypatch):
    from herald.notify.email import EmailNotifier

    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    seed_store(tmp_path / "data")
    FakeSMTP.sent = []
    monkeypatch.setattr(EmailNotifier, "connect", staticmethod(lambda conf: FakeSMTP()))
    lines: list[str] = []

    recorder = await preview(cfg, sample=True, channel="email", live=True, out=lines.append)

    assert [str(m["To"]) for m in FakeSMTP.sent] == ["ana@example.org"]  # no sample readers
    assert "Copom" in FakeSMTP.sent[0].get_body(("plain",)).get_content()  # sample briefing
    assert recorder.requests == [] and [r.ok for r in recorder.results] == [True]
    assert "delivering for real" in lines[0] and "\n-> ok: 1 emails" in lines


def test_Should_ExitOne_When_ALiveSendFails(tmp_path, monkeypatch, capsys):
    sample_config(tmp_path, monkeypatch, enable=False)
    raw = json.loads(EXAMPLE.read_text())
    raw["profiles"] = {**raw.get("profiles", {}), "dir": str(ROOT / "profiles")}
    matrix = next(c for c in raw["notifiers"] if c["type"] == "matrix")
    matrix["room_id"] = "#alias:matrix.org"  # refused before any request is made
    path = tmp_path / "config.json"
    path.write_text(json.dumps(raw))
    argv = ["--config", str(path), "--data-dir", str(tmp_path / "data"), "notify", "send"]

    assert main([*argv, "--sample", "--channel", "matrix"]) == 1
    assert "-> failed: room_id must be a room ID" in capsys.readouterr().out


async def test_Should_FailThePreviewLikeASend_When_TheSmtpPasswordIsMissing(tmp_path, monkeypatch):
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    email = next(c for c in cfg.notifiers if c["type"] == "email")
    email["password"] = ""  # "${SMTP_PASSWORD:-}" with SMTP_PASSWORD unset; the user is set
    lines: list[str] = []

    recorder = await preview(cfg, sample=True, channel="email", out=lines.append)

    assert [r.ok for r in recorder.results] == [False]
    assert "-> failed: ValueError: missing configuration: email password" in "\n".join(lines)


def example_args(tmp_path: Path) -> list[str]:
    """`--config --data-dir` for config.example.json with the shipped profiles."""
    raw = json.loads(EXAMPLE.read_text())
    raw["profiles"] = {**raw.get("profiles", {}), "dir": str(ROOT / "profiles")}
    path = tmp_path / "config.json"
    path.write_text(json.dumps(raw))
    return ["--config", str(path), "--data-dir", str(tmp_path / "data")]


def test_Should_ExitOne_When_APreviewFindsTheSenderMissing(tmp_path, monkeypatch, capsys):
    sample_config(tmp_path, monkeypatch, enable=False)
    monkeypatch.delenv("SMTP_FROM")  # .env.example ships it empty
    argv = [*example_args(tmp_path), "notify", "preview", "--sample", "--channel", "email"]

    assert main(argv) == 1
    assert "-> failed: ValueError: missing configuration: email from" in capsys.readouterr().out


def test_Should_WarnAndExitOne_When_ASendReachesNoSubscriber(tmp_path, monkeypatch, capsys):
    from herald.notify.email import EmailNotifier

    sample_config(tmp_path, monkeypatch, enable=False)
    monkeypatch.setattr(EmailNotifier, "connect", staticmethod(lambda conf: FakeSMTP()))
    argv = [*example_args(tmp_path), "notify", "send", "--sample", "--channel", "email"]

    assert main(argv) == 1
    out = capsys.readouterr().out
    assert "-> nobody: no active pt-BR subscribers" in out
    assert "herald subscribers add <address> --lang pt-BR --confirmed" in out
    assert out.count("-> warning:") == 1  # once per channel, not per language
    assert "-> warning: email reaches nobody in any of its languages" in out


def test_Should_ExitZero_When_OnlyOneLanguageHasNoSubscriber(tmp_path, monkeypatch, capsys):
    """An address gets one language: an owner reading pt-BR leaves `en` with nobody on purpose,
    so `en` is a note and the send still exits 0; the hint names the launcher (#185)."""
    from herald.notify.email import EmailNotifier

    sample_config(tmp_path, monkeypatch, enable=False)
    monkeypatch.setenv("HERALD_COMMAND", "./herald")
    monkeypatch.setattr(EmailNotifier, "connect", staticmethod(lambda conf: FakeSMTP()))
    seed_store(tmp_path / "data")  # one pt-BR subscriber
    raw = json.loads(EXAMPLE.read_text())
    raw["profiles"] = {**raw.get("profiles", {}), "dir": str(ROOT / "profiles")}
    raw["output"] = {**raw.get("output", {}), "languages": ["pt-BR", "en"], "primary": "pt-BR"}
    next(c for c in raw["notifiers"] if c["type"] == "email")["languages"] = ["pt-BR", "en"]
    path = tmp_path / "config.json"
    path.write_text(json.dumps(raw))
    argv = ["--config", str(path), "--data-dir", str(tmp_path / "data"), "notify", "send"]

    assert main([*argv, "--sample", "--channel", "email"]) == 0
    out = capsys.readouterr().out
    assert "-> ok: 1 emails" in out
    assert out.count("-> nobody: no active en subscribers") == 1
    assert "./herald subscribers add <address> --lang en --confirmed" in out
    assert "warning" not in out


async def test_Should_LabelThePlaceholderRecipients_When_PreviewingTheSample(tmp_path, monkeypatch):
    cfg, _ = sample_config(tmp_path, monkeypatch, enable=False)
    lines: list[str] = []

    await preview(cfg, sample=True, channel="email", out=lines.append)

    assert lines[1].startswith("recipients: placeholders") and "not yours" in lines[1]
