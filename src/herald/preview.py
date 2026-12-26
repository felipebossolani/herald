"""`herald notify preview`: print the exact requests each notifier would send, offline.

Every notifier runs unchanged against a recording `httpx.MockTransport` that answers like the
vendor (and a recording SMTP connection for email). For the whole preview every socket connect
and DNS lookup is refused, so a notifier that opens its own client fails closed instead of
sending. Subscribers come from an in-memory copy of the store (or sample ones with `--sample`):
the real files are opened read-only and never written.

`herald notify send` runs the same selection for real (`live=True`): the network is open, each
notifier uses a real client and SMTP connection, and only the outcome of each delivery is
printed. Subscribers still come from the read-only copy of the store, never from samples, so a
live send reaches only addresses and chats that really opted in (point `--data-dir` at a
throwaway directory for a test). It exists for the release checklist and the local end-to-end
harness (`scripts/e2e-local.sh`).
"""

from __future__ import annotations

import json
import re
import socket
import sqlite3
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit
from zoneinfo import ZoneInfo

import httpx

from .ai.base import Meter
from .config import Config, herald_command
from .http import Fetcher
from .i18n import alert_text
from .models import Brief, RunStats
from .notify import DeliveryResult, reached_nobody
from .store import SUBSCRIBERS_SCHEMA, Store

SAMPLE = Path(__file__).with_name("preview_sample.json")
SAMPLE_ERROR = "RuntimeError: sample failure shown by `herald notify preview --alert`"

# keys whose values are credentials, and keys whose values identify a person; in the config a
# target URL (Slack, Discord, generic webhook) is a credential too, in a request body it is not
SECRET_KEY = re.compile(r"token|secret|password|passwd|api_?key|^key$|^user$|signature", re.I)
# an ntfy topic works as a password on a public server
SECRET_CONF_KEY = re.compile(SECRET_KEY.pattern + r"|webhook_url|^url$|^topic$", re.I)
PERSONAL_KEY = re.compile(
    r"^(chat_id|to|recipient|recipients|phone|phone_number|email|user_id|wa_id|input)$", re.I
)
SECRET_HEADER = re.compile(r"authorization|signature|token|secret|api-?key", re.I)
HIDDEN_HEADERS = {"host", "accept", "accept-encoding", "connection", "content-length"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
PHONE = re.compile(r"\+[1-9]\d{7,14}\b")
MAILTO_TOKEN = re.compile(r"(subject=[A-Za-z]+%20)[^&>\s\"]+")
BOT_PATH = re.compile(r"/bot[^/\s]+/")
# like http.redact, but stops at `>` so `<...&token=x>, <mailto:...>` keeps its shape
QUERY_TOKEN = re.compile(r"([?&](?:token|access_token|api_?key|key|secret)=)[^&\s'\"<>]+", re.I)


class NetworkBlocked(RuntimeError):
    pass


@contextmanager
def no_network() -> Iterator[None]:
    """Refuse every socket connect and DNS lookup while the preview runs."""

    def refuse(*args: Any, **kwargs: Any) -> Any:
        raise NetworkBlocked("network access is disabled in preview")

    patched = [
        (socket.socket, "connect"),
        (socket.socket, "connect_ex"),
        (socket, "create_connection"),
        (socket, "getaddrinfo"),
    ]
    saved = [(obj, name, getattr(obj, name)) for obj, name in patched]
    for obj, name in patched:
        setattr(obj, name, refuse)
    try:
        yield
    finally:
        for obj, name, original in saved:
            setattr(obj, name, original)


def mask(value: str) -> str:
    """Keep enough of a phone number, chat id or address to recognize it, not to use it."""
    if "@" in value:
        local, _, domain = value.rpartition("@")
        return f"{local[:1]}…@{domain}"
    return f"{value[:3]}…{value[-2:]}" if len(value) > 6 else "…"


@dataclass
class Recorded:
    notifier: str
    method: str
    url: str
    headers: list[tuple[str, str]]
    body: str
    content_type: str = ""


@dataclass
class Recorder:
    """Collects what notifiers send; `current` names the notifier being previewed."""

    current: str = ""
    requests: list[Recorded] = field(default_factory=list)
    results: list[DeliveryResult] = field(default_factory=list)

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(
            Recorded(
                self.current,
                request.method,
                str(request.url),
                list(request.headers.items()),
                request.content.decode("utf-8", "replace"),
                request.headers.get("content-type", ""),
            )
        )
        return vendor_response(request)

    def smtp(self, conf: dict[str, Any]) -> RecordingSMTP:
        return RecordingSMTP(self, conf)


class RecordingSMTP:
    """Stands in for smtplib.SMTP: records each message, connects to nothing."""

    def __init__(self, recorder: Recorder, conf: dict[str, Any]) -> None:
        self.recorder = recorder
        self.url = f"smtp://{conf.get('smtp_host') or '?'}:{conf.get('smtp_port', 587)}"

    def send_message(self, msg: EmailMessage, *args: Any, **kwargs: Any) -> dict:
        plain = msg.get_body(preferencelist=("plain",))
        html = msg.get_body(preferencelist=("html",))
        body = plain.get_content() if plain is not None else ""
        if html is not None and html is not plain:
            body += f"\n[text/html alternative: {len(html.get_content().encode())} bytes]"
        headers = [(k, str(v)) for k, v in msg.items() if k.lower() != "content-type"]
        self.recorder.requests.append(
            Recorded(self.recorder.current, "SMTP", self.url, headers, body, "text/plain")
        )
        return {}

    def quit(self) -> None:
        pass


def vendor_response(request: httpx.Request) -> httpx.Response:
    """A plausible success answer, so each notifier takes its normal path."""
    host = request.url.host
    if host == "api.telegram.org":
        result = {"message_id": 1, "date": int(time.time()), "chat": {"id": 1, "type": "private"}}
        return httpx.Response(200, json={"ok": True, "result": result})
    if host == "graph.facebook.com":
        try:
            to = str(json.loads(request.content).get("to", ""))
        except (ValueError, AttributeError):
            to = ""
        return httpx.Response(
            200,
            json={
                "messaging_product": "whatsapp",
                "contacts": [{"input": to, "wa_id": to.lstrip("+")}],
                "messages": [{"id": "wamid.preview"}],
            },
        )
    if host.endswith("slack.com"):
        return httpx.Response(200, text="ok")
    if host.endswith(("discord.com", "discordapp.com")):
        return httpx.Response(204)
    # any other API: a JSON body with the success fields common vendors check
    return httpx.Response(
        200, json={"ok": True, "status": 1, "id": "preview", "event_id": "$preview"}
    )


class Sanitizer:
    """Redacts credentials and masks personal data in everything the preview prints."""

    def __init__(self, conf: dict[str, Any]) -> None:
        self.replace: dict[str, str] = {}
        self._collect(conf)

    def _collect(self, value: Any, key: str = "") -> None:
        if isinstance(value, dict):
            for k, v in value.items():
                # static headers of a webhook usually carry a credential
                self._collect(v, "secret" if key == "headers" else str(k))
        elif isinstance(value, list):
            for v in value:
                self._collect(v, key)
        elif isinstance(value, str | int) and not isinstance(value, bool):
            text = str(value)
            if len(text) < 4 or "${" in text:
                return
            if SECRET_CONF_KEY.search(key):
                parts = urlsplit(text)
                hidden = f"{parts.scheme}://{parts.netloc}/***" if parts.netloc else "***"
                self.replace[text] = hidden
            elif PERSONAL_KEY.match(key):
                self.replace[text] = mask(text)

    def text(self, text: str) -> str:
        for value in sorted(self.replace, key=len, reverse=True):
            text = text.replace(value, self.replace[value])
        text = BOT_PATH.sub("/bot***/", QUERY_TOKEN.sub(r"\1***", text))
        text = MAILTO_TOKEN.sub(r"\1***", text)
        text = EMAIL.sub(lambda m: mask(m.group(0)), text)
        return PHONE.sub(lambda m: mask(m.group(0)), text)

    def data(self, value: Any, key: str = "") -> Any:
        if isinstance(value, dict):
            return {k: self.data(v, str(k)) for k, v in value.items()}
        if isinstance(value, list):
            return [self.data(v, key) for v in value]
        if value is None or isinstance(value, bool) or not key:
            return value
        if SECRET_KEY.search(key):
            return "***"
        if PERSONAL_KEY.match(key):
            return mask(str(value))
        return value

    def header(self, name: str, value: str) -> str:
        if name.lower() in ("authorization", "proxy-authorization"):
            scheme = value.split(" ", 1)[0] if " " in value else ""
            return f"{scheme} ***".strip()
        if SECRET_HEADER.search(name):
            return "***"
        return self.text(value)

    def body(self, body: str, content_type: str) -> str:
        if "json" in content_type or body.lstrip().startswith(("{", "[")):
            try:
                data = json.loads(body)
            except ValueError:
                pass
            else:
                return self.text(json.dumps(self.data(data), indent=2, ensure_ascii=False))
        if "x-www-form-urlencoded" in content_type:
            pairs = parse_qsl(body, keep_blank_values=True)
            return "\n".join(self.text(f"{k}={self.data({k: v})[k]}") for k, v in pairs)
        return self.text(body)


def format_request(req: Recorded, sanitizer: Sanitizer) -> str:
    lines = [f"{req.method} {sanitizer.text(req.url)}"]
    for name, value in req.headers:
        if name.lower() not in HIDDEN_HEADERS:
            lines.append(f"  {name}: {sanitizer.header(name, value)}")
    if req.body:
        lines += ["", sanitizer.body(req.body, req.content_type)]
    return "\n".join(lines)


# briefing sources ---------------------------------------------------------------------------


@dataclass
class PreviewData:
    day: date
    markdown: dict[str, str]
    briefs: list[Brief]
    origin: str
    edition: str | None = None  # HH:MM of a `run --scheduled` edition other than the default


def sample_data() -> PreviewData:
    raw = json.loads(SAMPLE.read_text(encoding="utf-8"))
    return PreviewData(
        date.fromisoformat(raw["date"]),
        raw["markdown"],
        [Brief.model_validate(b) for b in raw["briefs"]],
        "bundled sample",
    )


def stored_data(cfg: Config, store: Store, day: date | None) -> list[PreviewData]:
    """The stored briefing of `day` (default: the latest), one per edition in time order."""
    from .pipeline.render import BRIEFING_NAME, briefing_files

    files = briefing_files(cfg)
    if day is None:
        if not files:
            raise ValueError(
                f"no stored briefing in data/briefings: run `{herald_command()}` or use --sample"
            )
        day = date.fromisoformat(files[0].name.split(".", 1)[0])
    editions: dict[str | None, dict[str, str]] = {}
    for f in files:
        m = BRIEFING_NAME.match(f.name)
        if m and m[1] == day.isoformat():
            edition = f"{m[2]}:{m[3]}" if m[2] else None
            editions.setdefault(edition, {})[m[4]] = f.read_text(encoding="utf-8")
    if not editions:
        raise ValueError(f"no stored briefing for {day} in data/briefings: try --sample")
    default = cfg.schedule.time or ""
    return [
        PreviewData(day, markdown, stored_briefs(cfg, store, day, edition), "stored run", edition)
        for edition, markdown in sorted(editions.items(), key=lambda e: e[0] or default)
    ]


def stored_briefs(cfg: Config, store: Store, day: date, edition: str | None = None) -> list[Brief]:
    """Briefs of the latest run of `edition` for `day` that got that far. A run's day is the
    briefing's (a slot near midnight runs after the date change); a run stored before it was
    kept counts by the local day it started."""
    tz = ZoneInfo(cfg.timezone)
    for run in store.list_runs(limit=500):
        try:
            started = datetime.fromisoformat(run["started_at"]).astimezone(tz).date()
            run_day = date.fromisoformat(run["day"]) if run.get("day") else started
        except (TypeError, ValueError):
            continue
        if (
            run_day == day
            and run.get("edition") == edition
            and (data := store.load_stage(run["id"], "briefs"))
        ):
            return [Brief.model_validate(b) for b in data]
    return []


def preview_store(cfg: Config, sample: bool, types: list[str]) -> Store:
    """In-memory store: a read-only copy of the real one, or sample subscribers."""
    store = Store(":memory:")
    if sample:
        for lang in cfg.output.languages:
            store.add_subscriber(f"reader.{lang.lower()}@example.com", lang, "preview", True)
            for kind in types:  # chat channels keep their subscribers under their own type
                chat_id = f"10000{cfg.output.languages.index(lang) + 1:04d}"
                store.request_chat(kind, chat_id, lang)
                store.subscribe_chat(kind, chat_id, "preview")
        return store
    path = cfg.path(cfg.data_dir)
    for name, conn, schema in (
        ("herald.db", store.db, None),
        ("subscribers.db", store.subs, SUBSCRIBERS_SCHEMA),
    ):
        file = path / name
        if not file.exists():
            continue
        src = sqlite3.connect(f"{file.resolve().as_uri()}?mode=ro", uri=True)
        try:
            src.backup(conn)
        finally:
            src.close()
        if schema:
            conn.executescript(schema)  # an older file may miss newer tables
    return store


# runner -------------------------------------------------------------------------------------


def failure_text(lang: str, day: date, run_id: str, data_dir: str) -> str:
    report = f"{data_dir}/reports/{run_id}.txt"
    return alert_text(lang, day, run_id, SAMPLE_ERROR, report)


async def preview(
    cfg: Config,
    *,
    channel: str | None = None,
    day: date | None = None,
    lang: str | None = None,
    sample: bool = False,
    alert: bool = False,
    live: bool = False,
    out: Callable[[str], None] = print,
) -> Recorder:
    """Run the selected notifiers offline and print every request; returns the recording.

    With `live` the notifiers really send (see the module docstring) and only results print.
    """
    from .notify import NOTIFIERS, Briefing, _load_plugins
    from .pipeline.context import RunContext
    from .pipeline.render import briefing_title
    from .profiles import load_profiles

    _load_plugins()
    if channel and channel not in NOTIFIERS:
        raise ValueError(f"unknown channel {channel!r}; known: {', '.join(sorted(NOTIFIERS))}")
    confs = [
        c
        for c in cfg.notifiers
        if (c.get("type") == channel if channel else c.get("enabled", False))
    ]
    if not confs:
        raise ValueError(
            f"no {channel!r} notifier in the config" if channel else "no enabled notifier"
        )
    store = preview_store(cfg, sample and not live, sorted(NOTIFIERS))
    editions = [sample_data()] if sample else stored_data(cfg, store, day)
    data = editions[0]
    recorder = Recorder()
    client = httpx.AsyncClient(
        transport=None if live else httpx.MockTransport(recorder.handle),
        timeout=cfg.sources.rate_limit.timeout_s,
        follow_redirects=True,
        headers={"User-Agent": cfg.sources.user_agent},
    )
    now = datetime.now(UTC)
    meter = Meter(cfg.ai.pricing)
    ctx = RunContext(
        cfg=cfg,
        profiles=load_profiles(cfg),
        store=store,
        fetcher=Fetcher(cfg.sources.user_agent, cfg.sources.rate_limit, client=client),
        embedder=None,
        scorer=None,  # type: ignore[arg-type]
        writer=None,  # type: ignore[arg-type]
        meter=meter,
        stats=RunStats(run_id="preview", started_at=now, window_hours=cfg.window_hours),
        since=now - timedelta(hours=cfg.window_hours),
        now=now,
        dry_run=True,
    )
    what = f"{data.origin} {data.day}, {sum(len(e.briefs) for e in editions)} stories"
    if len(editions) > 1:
        what += f" in {len(editions)} editions"
    what = "failure alert" if alert else what
    if live:
        out(f"herald notify send: {what}; delivering for real")
    else:
        out(f"herald notify preview: {what}; nothing is sent (network disabled)")
        if sample:  # an ok here proves the settings, not that a real subscriber exists
            out("recipients: placeholders (reader.<lang>@example.com, chat 10000...), not yours")
    try:
        with nullcontext() if live else no_network():
            for conf in confs:
                kind = conf.get("type", "?")
                cls = NOTIFIERS.get(kind)
                if cls is None:
                    out(f"\n=== {kind}: unknown notifier type, skipped")
                    continue
                notifier = cls(conf, ctx)
                if not live and callable(getattr(notifier, "connect", None)):
                    notifier.connect = recorder.smtp  # type: ignore[attr-defined]
                sanitizer = Sanitizer(conf)
                jobs: list[tuple[str, Any]] = []
                if alert:
                    if channel or notifier.wants_alerts:
                        code = notifier.languages[0]
                        text = failure_text(code, data.day, ctx.stats.run_id, cfg.data_dir)
                        jobs.append(("alert", notifier.alert(data.day, text, SAMPLE_ERROR)))
                    else:
                        out(f"\n=== {kind}: alerts are off for this channel, skipped")
                else:
                    for ed in editions:  # each edition is its own message, as when delivered
                        for code in notifier.languages:
                            if (lang and code != lang) or code not in ed.markdown:
                                continue
                            title = briefing_title(ed.day, code, ed.edition)
                            b = Briefing(
                                ed.day, code, ed.markdown[code], ed.briefs, title, ed.edition
                            )
                            label = f"{ed.edition} {code}" if ed.edition else code
                            jobs.append((label, notifier.send(b)))
                    if not jobs:
                        out(f"\n=== {kind}: no briefing in its languages, skipped")
                first_result = len(recorder.results)
                for label, job in jobs:
                    name = f"{kind} ({label})"
                    recorder.current = name
                    first = len(recorder.requests)
                    out(f"\n=== {name}")
                    try:
                        res = await job
                    except Exception as e:  # reported, never fatal
                        res = DeliveryResult(kind, False, f"{type(e).__name__}: {e}")
                    recorder.results.append(res)
                    for req in recorder.requests[first:]:
                        out("")
                        out(format_request(req, sanitizer))
                    built = len(recorder.requests) - first
                    if not built and not live:
                        out("(no request)")
                    if not res.ok:
                        out(f"\n-> failed: {sanitizer.text(res.detail)}")
                    elif res.empty:  # a note; the channel's warning comes once, below
                        out(f"\n-> nobody: {sanitizer.text(res.detail)}")
                    elif live:
                        out(f"\n-> ok: {sanitizer.text(res.detail)}")
                    else:  # the vendor's answer was made up: say what was built, not "delivered"
                        out(f"\n-> ok: {built} request{'s' if built != 1 else ''} built, not sent")
                if reached_nobody(recorder.results[first_result:]):
                    out(f"\n-> warning: {kind} reaches nobody in any of its languages")
    finally:
        await client.aclose()
        store.close()
    return recorder
