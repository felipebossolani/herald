"""Generic agent webhook: herald.event/v1 envelope, auth modes, payload shaping, retries, sink."""

import base64
import http.client
import json
import secrets
import threading
from datetime import date

import httpx
import pytest
from jsonschema import Draft202012Validator

from herald.devsink import load_schema, make_sink
from herald.notify import alert_all
from herald.notify.markup import to_plain_text
from herald.notify.webhook import (
    TEMPLATE_VARS,
    WebhookNotifier,
    event_id,
    sign,
    sw_headers,
    sw_key,
    sw_sign,
    sw_verify,
    verify,
)
from herald.pipeline.run import send_failure_alert
from tests.conftest import FIXTURES, make_ctx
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


async def test_Should_GiveEachEditionItsOwnEventIdAndPage_When_ADayHasSeveral(tmp_path):
    """A receiver that drops repeated ids must still get the 20:00 edition of `run --scheduled`."""
    rx = FakeReceiver()
    n = notifier(tmp_path, rx)
    n.ctx.cfg.site.base_url = "https://me.github.io/herald"
    evening = briefing()
    evening.edition, evening.title = "20:00", "Herald · 20:00"

    await n.send(briefing())
    await n.send(evening)

    first, second = (body(r) for r in rx.requests)
    assert first["id"] != second["id"]
    assert first["id"] == event_id("2026-11-30", "briefing.published", "pt-BR")  # as before
    assert second["data"]["url"] == "https://me.github.io/herald/2026-11-30.2000.pt-BR.html"
    assert second["data"]["title"] == "Herald · 20:00"


@pytest.mark.parametrize(
    "conf",
    [lambda s: {"secret": s}, lambda s: {"auth": {"type": "hmac", "secret": s}}],
    ids=["legacy-secret", "auth-hmac"],
)
async def test_Should_SignBodyWithHmac_When_HmacAuthConfigured(tmp_path, fake_secrets, conf):
    secret = fake_secrets.hex()
    rx = FakeReceiver()
    assert (await notifier(tmp_path, rx, **conf(secret)).send(briefing())).ok
    req = rx.requests[0]
    assert verify(secret, req.headers["X-Herald-Signature"], req.content)
    assert not verify(fake_secrets.hex(), req.headers["X-Herald-Signature"], req.content)


def test_Should_RejectSignature_When_TimestampIsStale(fake_secrets):
    key = fake_secrets.hex()
    header = sign(key, b"{}", ts=1_000)
    assert verify(key, header, b"{}", now=1_100)
    assert not verify(key, header, b"{}", now=1_000 + 301)
    assert not verify(key, "garbage", b"{}")


async def test_Should_SendBearerTokenAndStaticHeaders_When_Configured(tmp_path, fake_secrets):
    token = fake_secrets.bearer()
    rx = FakeReceiver()
    n = notifier(
        tmp_path,
        rx,
        auth={"type": "bearer", "token": token},
        headers={"X-Agent-Id": "herald-bot"},
    )
    assert (await n.send(briefing())).ok
    headers = rx.requests[0].headers
    assert headers["Authorization"] == f"Bearer {token}" and headers["X-Agent-Id"] == "herald-bot"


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


async def test_Should_RetryWithExponentialBackoff_When_ServerErrorsThenSucceeds(
    tmp_path, fake_secrets
):
    secret = fake_secrets.hex()
    rx = FakeReceiver(503, "error")
    n = notifier(tmp_path, rx, secret=secret)
    res = await n.send(briefing())
    assert res.ok and "after 3 attempts" in res.detail
    assert n.sleeps == [2.0, 4.0] and len(rx.requests) == 3
    assert all(verify(secret, r.headers["X-Herald-Signature"], r.content) for r in rx.requests)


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


async def test_Should_FailWithoutFollowing_When_ReceiverRedirects(tmp_path, fake_secrets):
    seen = []

    def redirect(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(301, headers={"Location": "https://elsewhere.example/"})

    ctx = make_ctx(tmp_path, httpx.MockTransport(redirect))
    ctx.fetcher.client.follow_redirects = True  # even if the shared client follows redirects
    n = WebhookNotifier({"url": URL, "secret": fake_secrets.hex()}, ctx)
    res = await n.send(briefing())
    assert not res.ok and "HTTP 301" in res.detail and len(seen) == 1


@pytest.mark.parametrize("value", ["nan", "inf", "-inf"])
async def test_Should_FallBackToBackoff_When_RetryAfterIsNotFinite(tmp_path, value):
    rx = FakeReceiver(429, retry_after=value)
    n = notifier(tmp_path, rx)
    assert (await n.send(briefing())).ok
    assert n.sleeps == [2.0]


def test_Should_RejectSignature_When_HeaderHasNonAscii(fake_secrets):
    body, key = b"{}", fake_secrets.hex()
    assert not verify(key, sign(key, body).split("v1=")[0] + "v1=\u00e9\u00e9", body)


async def test_Should_RedactStaticHeaderValues_When_ReceiverEchoesThem(tmp_path, fake_secrets):
    def echo(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text=f"bad key {request.headers['X-Api-Key']}")

    key = fake_secrets.api_key("agent")
    ctx = make_ctx(tmp_path, httpx.MockTransport(echo))
    n = WebhookNotifier({"url": URL, "headers": {"X-Api-Key": key}}, ctx)
    res = await n.send(briefing())
    assert not res.ok and key not in res.detail


async def test_Should_RedactTokenFromErrors_When_ReceiverEchoesIt(tmp_path, fake_secrets):
    def echo(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text=f"bad header {request.headers['Authorization']}")

    token = fake_secrets.bearer()
    ctx = make_ctx(tmp_path, httpx.MockTransport(echo))
    n = WebhookNotifier({"url": URL, "auth": {"type": "bearer", "token": token}}, ctx)
    res = await n.send(briefing())
    assert not res.ok and token not in res.detail


async def test_Should_SkipBriefing_When_EventsExcludeIt(tmp_path):
    rx = FakeReceiver()
    res = await notifier(tmp_path, rx, events=["run.failed"]).send(briefing())
    assert res.ok and "skipped" in res.detail and rx.requests == []


async def test_Should_SendRedactedRunFailedEvent_When_RunFails(tmp_path, fake_secrets):
    rx = FakeReceiver()
    ctx = make_ctx(tmp_path, rx.transport)
    ctx.cfg.notifiers = [{"type": "webhook", "enabled": True, "url": URL, "name": "agent"}]
    key = fake_secrets.hex()
    err = RuntimeError(f"GET https://api.example/x?api_key={key} failed")
    await send_failure_alert(ctx, date(2026, 11, 30), err)
    event = body(rx.requests[0])
    SCHEMA.validate(event)
    assert event["type"] == "run.failed" and event["data"]["run_id"] == "test-run"
    assert "RuntimeError" in event["data"]["error"] and key not in rx.requests[0].content.decode()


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


async def test_Should_VerifyValidateAndStoreEvents_When_SinkReceivesThem(
    tmp_path, sink, fake_secrets
):
    secret = fake_secrets.hex()
    url, lines = sink(secret=secret)
    n = live_notifier(tmp_path, url, secret=secret)
    assert (await n.send(briefing())).ok
    assert (await n.alert(date(2026, 11, 30), "boom", "RuntimeError: boom")).ok
    saved = sorted((tmp_path / "sink").glob("evt_*.json"))
    assert len(saved) == 2
    types = {json.loads(p.read_text())["type"] for p in saved}
    assert types == {"briefing.published", "run.failed"}
    assert lines[0].startswith("briefing.published evt_") and "1 stories" in lines[0]
    assert lines[1].startswith("run.failed evt_") and "RuntimeError: boom" in lines[1]


async def test_Should_RejectWithoutRetry_When_SinkSignatureOrTokenIsWrong(
    tmp_path, sink, fake_secrets
):
    url, lines = sink(secret=fake_secrets.hex())
    res = await live_notifier(tmp_path, url, secret=fake_secrets.hex()).send(briefing())
    assert not res.ok and "HTTP 401" in res.detail and "signature" in lines[0]
    token = fake_secrets.bearer()
    url, lines = sink(token=token)
    wrong = {"type": "bearer", "token": fake_secrets.bearer()}
    res = await live_notifier(tmp_path, url, auth=wrong).send(briefing())
    assert not res.ok and "HTTP 401" in res.detail
    right = {"type": "bearer", "token": token}
    assert (await live_notifier(tmp_path, url, auth=right).send(briefing())).ok


async def test_Should_RejectInvalidEnvelope_When_SinkValidatesSchema(tmp_path, sink):
    url, lines = sink()
    async with httpx.AsyncClient() as client:
        resp = await client.post(url, json={"spec": "herald.event/v1", "id": "x"})
    assert resp.status_code == 400 and "schema" in resp.json()["detail"]
    assert list((tmp_path / "sink").iterdir()) == []


@pytest.mark.parametrize("header", ["X-Herald-Signature", "Authorization"])
def test_Should_Answer401_When_SinkAuthHeaderHasNonAscii(sink, fake_secrets, header):
    if header == "X-Herald-Signature":
        url, _ = sink(secret=fake_secrets.hex())
    else:
        url, _ = sink(token=fake_secrets.bearer())
    port = int(url.rstrip("/").rsplit(":", 1)[1])
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request("POST", "/", body=b"{}", headers={header: "t=1,v1=\u00e9\u00e8"})
    assert conn.getresponse().status == 401
    conn.close()


# --- Standard Webhooks (symmetric v1) ---
# Known-answer tests use the spec's public test vectors, kept in their own fixture file (the only
# key-shaped value in the repository, allowlisted in .gitleaks.toml). Everything else signs and
# verifies with a secret generated at runtime.
SW = json.loads((FIXTURES / "vectors" / "standard-webhooks.json").read_text())
SW_SECRET = SW["secret"]
SW_MSG_ID = SW["msg_id"]
SW_TS = SW["timestamp"]
SW_PAYLOAD = SW["payload"].encode()
SW_SIGNATURE = SW["signature"]
SW_HEADERS = {"webhook-id": SW_MSG_ID, "webhook-timestamp": str(SW_TS)}


def test_Should_MatchSpecTestVectors_When_SigningWithStandardWebhooks():
    key = sw_key(SW_SECRET)
    assert sw_sign(key, SW_MSG_ID, SW_TS, SW_PAYLOAD) == SW_SIGNATURE
    assert sw_sign(key, SW_MSG_ID, SW_TS, bytes(range(256))) == SW["binary_payload_signature"]
    assert sw_key(SW_SECRET.removeprefix("whsec_")) == key  # the prefix is optional
    assert sw_headers(key, SW_MSG_ID, SW_PAYLOAD, ts=SW_TS) == {
        **SW_HEADERS,
        "webhook-signature": SW_SIGNATURE,
    }


@pytest.mark.parametrize("nbytes", [22, 23], ids=["two-pad", "one-pad"])
def test_Should_DecodeSecret_When_Base64PaddingIsMissing(nbytes):
    padded = base64.b64encode(secrets.token_bytes(nbytes)).decode()
    unpadded = padded.rstrip("=")
    assert unpadded != padded
    assert sw_key("whsec_" + unpadded) == sw_key("whsec_" + padded)


def test_Should_VerifySpecVector_When_TimestampIsWithinTolerance():
    headers = {**SW_HEADERS, "webhook-signature": SW_SIGNATURE}
    assert sw_verify(SW_SECRET, headers, SW_PAYLOAD, now=SW_TS)
    assert sw_verify(SW_SECRET, headers, SW_PAYLOAD, now=SW_TS + 300)
    assert not sw_verify(SW_SECRET, headers, SW_PAYLOAD, now=SW_TS + 301)
    assert not sw_verify(SW_SECRET, headers, SW_PAYLOAD, now=SW_TS - 301)
    assert not sw_verify(SW_SECRET, headers, SW_PAYLOAD + b" ", now=SW_TS)


@pytest.mark.parametrize(
    ("signature", "ok"),
    [
        (SW["one_char_off_signature"], False),
        ("v2," + SW_SIGNATURE[3:], False),  # unknown version
        (f"{SW['other_signature']} {SW_SIGNATURE} v2,x", True),
        ("v1 v1,not-base64! v1,a,b " + SW_SIGNATURE, True),  # malformed entries are skipped
        ("", False),
    ],
    ids=["one-char-off", "unknown-version", "multi-sig", "malformed-skipped", "empty"],
)
def test_Should_CheckEverySignatureEntry_When_HeaderHasAList(signature, ok):
    headers = {**SW_HEADERS, "webhook-signature": signature}
    assert sw_verify(SW_SECRET, headers, SW_PAYLOAD, now=SW_TS) is ok


@pytest.mark.parametrize("missing", ["webhook-id", "webhook-timestamp", "webhook-signature"])
def test_Should_RejectSignature_When_StandardHeaderIsMissing(missing):
    headers = {**SW_HEADERS, "webhook-signature": SW_SIGNATURE}
    del headers[missing]
    assert not sw_verify(SW_SECRET, headers, SW_PAYLOAD, now=SW_TS)


async def test_Should_SignWithStandardWebhooks_When_AuthTypeIsStandardWebhooks(
    tmp_path, fake_secrets
):
    secret = fake_secrets.whsec()
    rx = FakeReceiver(503)
    n = notifier(tmp_path, rx, auth={"type": "standard-webhooks", "secret": secret})
    assert (await n.send(briefing())).ok
    assert len(rx.requests) == 2
    for req in rx.requests:  # the id stays the same across retries
        assert req.headers["webhook-id"] == req.headers["X-Herald-Event-Id"]
        assert sw_verify(secret, req.headers, req.content)
        assert "X-Herald-Signature" not in req.headers
    assert not sw_verify(fake_secrets.whsec(), rx.requests[0].headers, rx.requests[0].content)


@pytest.mark.parametrize("secret", ["not base64!", "whsec_", "${HERALD_SW_SECRET}"])
async def test_Should_FailWithoutSending_When_StandardWebhooksSecretIsBad(tmp_path, secret):
    rx = FakeReceiver()
    n = notifier(tmp_path, rx, auth={"type": "standard-webhooks", "secret": secret})
    res = await n.send(briefing())
    assert not res.ok and rx.requests == []
    assert "whsec_" in res.detail or "not resolved" in res.detail


async def test_Should_RedactStandardWebhooksSecret_When_ReceiverEchoesIt(tmp_path, fake_secrets):
    secret = fake_secrets.whsec()

    def echo(request: httpx.Request) -> httpx.Response:
        return httpx.Response(403, text=f"secret {secret}")

    ctx = make_ctx(tmp_path, httpx.MockTransport(echo))
    n = WebhookNotifier({"url": URL, "auth": {"type": "standard-webhooks", "secret": secret}}, ctx)
    res = await n.send(briefing())
    assert not res.ok and secret not in res.detail


# --- max_body_bytes ---

BIG_MD = "# Herald — 30/11\n\nIntro.\n\n" + "\n\n".join(
    f"## Section {i}\n\n### Story {i}\n\n" + "x" * 3000 for i in range(30)
)


async def test_Should_FallBackToTruncatedMarkdown_When_BodyExceedsMaxBodyBytes(tmp_path):
    rx = FakeReceiver()
    n = notifier(tmp_path, rx, max_body_bytes=65536)
    n.ctx.cfg.site.base_url = "https://me.github.io/herald"
    res = await n.send(briefing("en", md=BIG_MD))
    assert res.ok, res.detail
    req = rx.requests[0]
    assert len(req.content) <= 65536
    got = body(req)
    assert set(got) == {"id", "type", "title", "markdown"}
    md = got["markdown"]
    assert md.startswith("# Herald — 30/11\n\nIntro.")
    assert "[Full briefing](https://me.github.io/herald/2026-11-30.en.html)" in md
    shown = md.count("## Section ")
    assert 0 < shown < 30 and f"{shown} of 30 sections" in md
    assert md.split("\n\n---\n\n")[0].endswith("x" * 3000)  # whole sections only


async def test_Should_KeepFullEnvelope_When_BodyFitsMaxBodyBytes(tmp_path):
    rx = FakeReceiver()
    assert (await notifier(tmp_path, rx, max_body_bytes=65536).send(briefing())).ok
    assert body(rx.requests[0])["spec"] == "herald.event/v1"


async def test_Should_TruncateWithoutLink_When_BaseUrlIsUnset(tmp_path):
    rx = FakeReceiver()
    res = await notifier(tmp_path, rx, max_body_bytes=20000).send(briefing("pt-BR", md=BIG_MD))
    assert res.ok, res.detail
    md = body(rx.requests[0])["markdown"]
    assert "de 30 seções" in md and "](" not in md
    assert len(rx.requests[0].content) <= 20000


async def test_Should_FailWithoutSending_When_EvenTruncatedBodyIsTooLarge(tmp_path):
    rx = FakeReceiver()
    res = await notifier(tmp_path, rx, max_body_bytes=200).send(briefing(md=BIG_MD))
    assert not res.ok and "max_body_bytes 200" in res.detail and "not sent" in res.detail
    assert rx.requests == []


async def test_Should_VerifyStandardWebhooks_When_SinkHasSecret(tmp_path, sink, fake_secrets):
    secret = fake_secrets.whsec()
    url, lines = sink(sw_secret=secret)
    auth = {"type": "standard-webhooks", "secret": secret}
    assert (await live_notifier(tmp_path, url, auth=auth).send(briefing())).ok
    assert lines[0].startswith("briefing.published evt_")
    bad = {"type": "standard-webhooks", "secret": fake_secrets.whsec()}
    res = await live_notifier(tmp_path, url, auth=bad).send(briefing())
    assert not res.ok and "HTTP 401" in res.detail and "Standard Webhooks" in lines[-1]
    res = await live_notifier(tmp_path, url, secret=fake_secrets.hex()).send(briefing())
    assert not res.ok and "HTTP 401" in res.detail


def test_Should_RefuseToStart_When_SinkStandardWebhooksSecretIsMalformed(tmp_path):
    with pytest.raises(ValueError, match="whsec_"):
        make_sink(port=0, out=tmp_path / "sink", sw_secret="whsec_")
