"""Generic agent webhook: herald.event/v1 envelope, auth modes, payload shaping, retries, sink."""

import http.client
import json
import threading
from datetime import date

import httpx
import pytest
from jsonschema import Draft202012Validator

from herald.devsink import load_schema, make_sink
from herald.notify import alert_all
from herald.notify.markup import to_plain_text
from herald.notify.webhook import TEMPLATE_VARS, WebhookNotifier, sign, verify
from herald.pipeline.run import send_failure_alert
from tests.conftest import make_ctx
from tests.fakes.webhook import FakeReceiver
from tests.test_notify import briefing

URL = "https://agent.example/hooks/herald"
SCHEMA = Draft202012Validator(load_schema())


def notifier(tmp_path, receiver: FakeReceiver, **conf) -> WebhookNotifier:
    ctx = make_ctx(tmp_path, receiver.transport)
    n = WebhookNotifier({"url": URL, **conf}, ctx)
    n.sleeps = []

    async def sleep(s: float) -> None:
        n.sleeps.append(s)

    n.sleep = sleep
    return n


def body(request: httpx.Request) -> dict:
    return json.loads(request.content)


async def test_Should_PostSchemaValidEnvelope_When_BriefingPublished(tmp_path):
    rx = FakeReceiver()
    n = notifier(tmp_path, rx)
    n.ctx.cfg.site.base_url = "https://me.github.io/herald/"
    res = await n.send(briefing())
    assert res.ok, res.detail
    event = body(rx.requests[0])
    SCHEMA.validate(event)
    assert event["spec"] == "herald.event/v1" and event["type"] == "briefing.published"
    data = event["data"]
    assert data["date"] == "2026-11-30" and data["language"] == "pt-BR"
    assert data["url"] == "https://me.github.io/herald/2026-11-30.pt-BR.html"
    section = data["sections"][0]
    assert section["profile"] == "markets" and section["name"] == "Mercados"
    assert section["stories"][0]["headline"] == "h"
    assert section["stories"][0]["sources"][0]["url"] == "https://g1.globo.com"
    headers = rx.requests[0].headers
    assert headers["X-Herald-Event"] == "briefing.published"
    assert headers["X-Herald-Event-Id"] == event["id"]
    assert "Authorization" not in headers and "X-Herald-Signature" not in headers


async def test_Should_KeepEventIdStable_When_SameDayTypeAndLanguage(tmp_path):
    rx = FakeReceiver()
    n = notifier(tmp_path, rx)
    await n.send(briefing())
    await n.send(briefing())
    await n.send(briefing("en"))
    ids = [body(r)["id"] for r in rx.requests]
    assert ids[0] == ids[1] and ids[0] != ids[2]


@pytest.mark.parametrize(
    "conf",
    [{"secret": "s3cret"}, {"auth": {"type": "hmac", "secret": "s3cret"}}],
    ids=["legacy-secret", "auth-hmac"],
)
async def test_Should_SignBodyWithHmac_When_HmacAuthConfigured(tmp_path, conf):
    rx = FakeReceiver()
    assert (await notifier(tmp_path, rx, **conf).send(briefing())).ok
    req = rx.requests[0]
    assert verify("s3cret", req.headers["X-Herald-Signature"], req.content)
    assert not verify("other", req.headers["X-Herald-Signature"], req.content)


def test_Should_RejectSignature_When_TimestampIsStale():
    header = sign("k", b"{}", ts=1_000)
    assert verify("k", header, b"{}", now=1_100)
    assert not verify("k", header, b"{}", now=1_000 + 301)
    assert not verify("k", "garbage", b"{}")


async def test_Should_SendBearerTokenAndStaticHeaders_When_Configured(tmp_path):
    rx = FakeReceiver()
    n = notifier(
        tmp_path,
        rx,
        auth={"type": "bearer", "token": "tok-123"},
        headers={"X-Agent-Id": "herald-bot"},
    )
    assert (await n.send(briefing())).ok
    headers = rx.requests[0].headers
    assert headers["Authorization"] == "Bearer tok-123" and headers["X-Agent-Id"] == "herald-bot"


@pytest.mark.parametrize(
    "conf",
    [
        {"auth": {"type": "bearer", "token": "${AGENT_TOKEN}"}},
        {"auth": {"type": "hmac", "secret": "${MISSING}"}},
        {"headers": {"X-Api-Key": "${AGENT_KEY}"}},
        {"url": "${AGENT_URL}"},
    ],
    ids=["bearer", "hmac", "header", "url"],
)
async def test_Should_RefuseToSend_When_AnyValueUnresolved(tmp_path, conf):
    rx = FakeReceiver()
    res = await notifier(tmp_path, rx, **conf).send(briefing())
    assert not res.ok and "not resolved" in res.detail and "${" in res.detail
    assert rx.requests == []


async def test_Should_RenderJsonTemplate_When_TemplateConfigured(tmp_path):
    rx = FakeReceiver()
    tmpl = '{"message": "$title\\n\\n$text", "lang": "$language", "n": $count}'
    md = '# Title "quoted"\n\n**bold** [G1](https://g1.globo.com)\n'
    res = await notifier(tmp_path, rx, template=tmpl).send(briefing(md=md))
    assert res.ok, res.detail
    got = body(rx.requests[0])
    assert got["message"].endswith('Title "quoted"\n\nbold G1 (https://g1.globo.com)')
    assert got["lang"] == "pt-BR" and got["n"] == 1


@pytest.mark.parametrize(
    ("tmpl", "error"),
    [
        ('{"message": "$text"', "not valid JSON"),
        ('{"message": "${HERALD_MISSING}"}', "template not resolved: ${HERALD_MISSING}"),
    ],
)
async def test_Should_FailWithoutSending_When_TemplateIsBad(tmp_path, tmpl, error):
    rx = FakeReceiver()
    res = await notifier(tmp_path, rx, template=tmpl).send(briefing())
    assert not res.ok and error in res.detail and rx.requests == []


@pytest.mark.parametrize("fmt", ["markdown", "text"])
async def test_Should_SendOnlyTheBriefingText_When_FormatIsMarkdownOrText(tmp_path, fmt):
    rx = FakeReceiver()
    assert (await notifier(tmp_path, rx, format=fmt).send(briefing())).ok
    got = body(rx.requests[0])
    assert set(got) == {"id", "type", "title", fmt}
    assert ("**negrito**" in got[fmt]) is (fmt == "markdown")


async def test_Should_RetryWithExponentialBackoff_When_ServerErrorsThenSucceeds(tmp_path):
    rx = FakeReceiver(503, "error")
    n = notifier(tmp_path, rx, secret="k")
    res = await n.send(briefing())
    assert res.ok and "after 3 attempts" in res.detail
    assert n.sleeps == [2.0, 4.0] and len(rx.requests) == 3
    assert all(verify("k", r.headers["X-Herald-Signature"], r.content) for r in rx.requests)


async def test_Should_HonorRetryAfter_When_RateLimited(tmp_path):
    rx = FakeReceiver(429, retry_after="7")
    n = notifier(tmp_path, rx)
    assert (await n.send(briefing())).ok
    assert n.sleeps == [7.0]


async def test_Should_GiveUpAfterThreeRetries_When_ServerKeepsFailing(tmp_path):
    rx = FakeReceiver(503, 503, 503, 503, 503)
    n = notifier(tmp_path, rx)
    res = await n.send(briefing())
    assert not res.ok and "HTTP 503" in res.detail and "after 4 attempts" in res.detail
    assert len(rx.requests) == 4 and n.sleeps == [2.0, 4.0, 8.0]


@pytest.mark.parametrize("status", [400, 401])
async def test_Should_NotRetry_When_ClientError(tmp_path, status):
    rx = FakeReceiver(status)
    n = notifier(tmp_path, rx)
    res = await n.send(briefing())
    assert not res.ok and f"HTTP {status}" in res.detail
    assert len(rx.requests) == 1 and n.sleeps == []


def test_Should_KeepOtherDollarSignsLiteral_When_RenderingTemplate():
    # e.g. an env value with `$` interpolated into the template by the config loader
    tmpl = '{"k": "pa$$w0rd $secret $dates", "d": "$date"}'
    n = WebhookNotifier({"url": URL, "template": tmpl}, None)
    out = json.loads(n._body("run.failed", "evt_x", {}, {v: "X" for v in TEMPLATE_VARS}))
    assert out == {"k": "pa$$w0rd $secret $dates", "d": "X"}


async def test_Should_FailWithoutFollowing_When_ReceiverRedirects(tmp_path):
    seen = []

    def redirect(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(301, headers={"Location": "https://elsewhere.example/"})

    ctx = make_ctx(tmp_path, httpx.MockTransport(redirect))
    ctx.fetcher.client.follow_redirects = True  # even if the shared client follows redirects
    n = WebhookNotifier({"url": URL, "secret": "k"}, ctx)
    res = await n.send(briefing())
    assert not res.ok and "HTTP 301" in res.detail and len(seen) == 1


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
async def test_Should_FallBackToBackoff_When_RetryAfterIsNotFinite(tmp_path, value):
    rx = FakeReceiver(429, retry_after=value)
    n = notifier(tmp_path, rx)
    assert (await n.send(briefing())).ok
    assert n.sleeps == [2.0]


def test_Should_RejectSignature_When_HeaderHasNonAscii():
    body = b"{}"
    assert not verify("k", sign("k", body).split("v1=")[0] + "v1=\u00e9\u00e9", body)


async def test_Should_RedactStaticHeaderValues_When_ReceiverEchoesThem(tmp_path):
    def echo(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text=f"bad key {request.headers['X-Api-Key']}")

    ctx = make_ctx(tmp_path, httpx.MockTransport(echo))
    n = WebhookNotifier({"url": URL, "headers": {"X-Api-Key": "key-777"}}, ctx)
    res = await n.send(briefing())
    assert not res.ok and "key-777" not in res.detail


async def test_Should_RedactTokenFromErrors_When_ReceiverEchoesIt(tmp_path):
    def echo(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text=f"bad header {request.headers['Authorization']}")

    ctx = make_ctx(tmp_path, httpx.MockTransport(echo))
    n = WebhookNotifier({"url": URL, "auth": {"type": "bearer", "token": "tok-999"}}, ctx)
    res = await n.send(briefing())
    assert not res.ok and "tok-999" not in res.detail


async def test_Should_SkipBriefing_When_EventsExcludeIt(tmp_path):
    rx = FakeReceiver()
    res = await notifier(tmp_path, rx, events=["run.failed"]).send(briefing())
    assert res.ok and "skipped" in res.detail and rx.requests == []


async def test_Should_SendRedactedRunFailedEvent_When_RunFails(tmp_path):
    rx = FakeReceiver()
    ctx = make_ctx(tmp_path, rx.transport)
    ctx.cfg.notifiers = [{"type": "webhook", "enabled": True, "url": URL, "name": "agent"}]
    err = RuntimeError("GET https://api.example/x?api_key=s3cret failed")
    await send_failure_alert(ctx, date(2026, 11, 30), err)
    event = body(rx.requests[0])
    SCHEMA.validate(event)
    assert event["type"] == "run.failed" and event["data"]["run_id"] == "test-run"
    assert (
        "RuntimeError" in event["data"]["error"] and "s3cret" not in rx.requests[0].content.decode()
    )


@pytest.mark.parametrize(
    "conf", [{"events": ["briefing.published"]}, {"alerts": False}], ids=["events", "alerts"]
)
async def test_Should_NotAlert_When_RunFailedIsFilteredOut(tmp_path, conf):
    rx = FakeReceiver()
    ctx = make_ctx(tmp_path, rx.transport)
    ctx.cfg.notifiers = [{"type": "webhook", "enabled": True, "url": URL, **conf}]
    assert await alert_all(ctx, date(2026, 11, 30), "failed") == []
    assert rx.requests == []


def test_Should_StripMarkup_When_ConvertingToPlainText():
    out = to_plain_text("# T\n\n**b** *i* [A \\[x\\]](https://a.example)\n\n---")
    assert out == "T\n\nb i A [x] (https://a.example)\n\n—"


# --- herald dev sink: real HTTP on 127.0.0.1, works under --network none ---


@pytest.fixture
def sink(tmp_path):
    def start(**kw):
        lines: list[str] = []
        server = make_sink(port=0, out=tmp_path / "sink", log=lines.append, **kw)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        started.append(server)
        return f"http://127.0.0.1:{server.server_port}/", lines

    started: list = []
    yield start
    for server in started:
        server.shutdown()
        server.server_close()


def live_notifier(tmp_path, url: str, **conf) -> WebhookNotifier:
    ctx = make_ctx(tmp_path, httpx.AsyncHTTPTransport())
    return WebhookNotifier({"url": url, **conf}, ctx)


async def test_Should_VerifyValidateAndStoreEvents_When_SinkReceivesThem(tmp_path, sink):
    url, lines = sink(secret="s3cret")
    n = live_notifier(tmp_path, url, secret="s3cret")
    assert (await n.send(briefing())).ok
    assert (await n.alert(date(2026, 11, 30), "boom", "RuntimeError: boom")).ok
    saved = sorted((tmp_path / "sink").glob("evt_*.json"))
    assert len(saved) == 2
    types = {json.loads(p.read_text())["type"] for p in saved}
    assert types == {"briefing.published", "run.failed"}
    assert lines[0].startswith("briefing.published evt_") and "1 stories" in lines[0]
    assert lines[1].startswith("run.failed evt_") and "RuntimeError: boom" in lines[1]


async def test_Should_RejectWithoutRetry_When_SinkSignatureOrTokenIsWrong(tmp_path, sink):
    url, lines = sink(secret="right")
    res = await live_notifier(tmp_path, url, secret="wrong").send(briefing())
    assert not res.ok and "HTTP 401" in res.detail and "signature" in lines[0]
    url, lines = sink(token="tok")
    res = await live_notifier(tmp_path, url, auth={"type": "bearer", "token": "bad"}).send(
        briefing()
    )
    assert not res.ok and "HTTP 401" in res.detail
    ok = await live_notifier(tmp_path, url, auth={"type": "bearer", "token": "tok"}).send(
        briefing()
    )
    assert ok.ok


async def test_Should_RejectInvalidEnvelope_When_SinkValidatesSchema(tmp_path, sink):
    url, lines = sink()
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json={"spec": "herald.event/v1", "id": "x"})
    assert resp.status_code == 400 and "schema" in resp.json()["detail"]
    assert list((tmp_path / "sink").iterdir()) == []


@pytest.mark.parametrize("header", ["X-Herald-Signature", "Authorization"])
def test_Should_Answer401_When_SinkAuthHeaderHasNonAscii(sink, header):
    url, _ = sink(secret="k") if header == "X-Herald-Signature" else sink(token="tok")
    port = int(url.rstrip("/").rsplit(":", 1)[1])
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("POST", "/", body=b"{}", headers={header: "t=1,v1=\u00e9\u00e8"})
    assert conn.getresponse().status == 401
    conn.close()
