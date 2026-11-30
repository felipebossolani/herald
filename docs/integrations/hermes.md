# Hermes Agent (Nous Research)

Status: **documented** (follows the official docs; not yet run against a real install).

Official docs used:
[MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp),
[MCP config reference](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/mcp-config-reference.md),
[webhooks](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/webhooks),
[cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron).

## What you get

- **Pull:** Hermes reads today's briefing, one category of it, or past stories, and can change
  what you follow, in any chat it is connected to.
- **Pull on a schedule:** a Hermes cron job asks for the briefing at a fixed time and delivers it
  to Telegram, Discord or another channel.
- **Push:** when Herald publishes, it POSTs to a Hermes webhook route; Hermes turns the event into
  a prompt and delivers the answer.

## Pull: MCP

Servers go under `mcp_servers` in `~/.hermes/config.yaml`. Reload with `/reload mcp` (a running
gateway also picks up changes to the file within about a minute).

**Same machine (stdio):**

```yaml
mcp_servers:
  herald:
    command: "/path/to/herald/.venv/bin/herald-mcp"
    env:
      HERALD_CONFIG: "/path/to/herald/config.json"
    tools:
      include: [herald_briefing, herald_categories, herald_history_search]
```

**Another machine (streamable HTTP).** Run `uv run herald-mcp --http` next to Herald (see the
[index](README.md#common-ground)) and put `HERALD_MCP_TOKEN` in `~/.hermes/.env`. A server with a
`url` uses streamable HTTP by default:

```yaml
mcp_servers:
  herald:
    url: "https://herald.example.com/mcp"
    headers:
      Authorization: "Bearer ${HERALD_MCP_TOKEN}"
    tools:
      include: [herald_briefing, herald_categories, herald_history_search]
```

If `HERALD_MCP_TOKEN` is unset, Hermes refuses to connect and names the variable.

**Tools to allow.** `tools.include` above keeps it read-only. Add `herald_follow` and
`herald_unfollow` when Hermes may change what you follow.

**Daily delivery without a webhook.** Schedule a job that calls the tool after Herald's run has
finished:

```bash
hermes cron create "30 7 * * *" "Call herald_briefing and send me the five items that matter most, one line each, with links." --name "Herald" --timezone "America/Sao_Paulo"
```

Delivery targets include `origin`, `telegram`, `telegram:<chat_id>` and `discord:#channel`; the
exact CLI flag for the target varies, so check your version's cron docs. Jobs fire only while the
gateway runs.

## Push: webhook

**1. Enable the webhook adapter** in `~/.hermes/.env`:

```bash
WEBHOOK_ENABLED=true
WEBHOOK_PORT=8644
WEBHOOK_SECRET=<openssl rand -hex 32>
```

**2. Add a route** for Herald in `~/.hermes/config.yaml`. The route URL is
`http://HOST:8644/webhooks/herald`. `prompt` is a template over the JSON body (`{data.title}`
reads `data.title` from Herald's envelope), and `deliver` picks where the answer goes:

```yaml
platforms:
  webhook:
    enabled: true
    extra:
      routes:
        herald:
          prompt: "Herald published {data.title} ({data.story_count} stories). Pick the five items that matter most for me, one line each, with links:\n\n{data.markdown}"
          deliver: "telegram"
```

The route uses `WEBHOOK_SECRET` as its secret. Hermes refuses to start a route without one; a
route-level `secret:` overrides it.

**3. Point Herald at the route.** Herald signs with its own `X-Herald-Signature` header, which is
not one of the schemes Hermes checks. Hermes also accepts a static token in `X-Gitlab-Token`,
compared with the route secret, so send the secret that way. In Herald's `.env`:
`HERMES_WEBHOOK_URL=http://127.0.0.1:8644/webhooks/herald` and `HERMES_WEBHOOK_SECRET` (the same
value as `WEBHOOK_SECRET`).

<!-- herald-config -->
```json
{
  "type": "webhook",
  "enabled": true,
  "name": "hermes",
  "languages": ["en"],
  "url": "${HERMES_WEBHOOK_URL}",
  "headers": { "X-Gitlab-Token": "${HERMES_WEBHOOK_SECRET}" },
  "events": ["briefing.published"],
  "format": "full"
}
```

A static token is not a body signature: anyone who sees the header can replay it. Keep Hermes on
`127.0.0.1` or behind TLS. If your Hermes version lets you pin a route's scheme (`signature:`),
pin it to the token scheme; check your version's docs for the value.

## Troubleshooting

| Symptom | Cause |
|---|---|
| `/reload mcp` reports a connection error | `herald-mcp --http` not running, URL not ending in `/mcp`, or `HERALD_MCP_TOKEN` missing from `~/.hermes/.env` |
| Herald tools missing in chat | a name in `tools.include` is misspelled, so nothing matches |
| Run report: `webhook:hermes HTTP 404` | Hermes answers 404 both for an unknown route and for a bad token: check the route name and that both secrets match |
| `HTTP 413` | body over 1 MB (`max_body_bytes`); use `"format": "text"` and `{text}` in the prompt |
| `HTTP 429` | more than 30 requests a minute on the route; Herald retries with backoff |
| The agent answers but nothing arrives | `deliver` defaults to `log`; set it to your channel |
| The prompt is cut | keep the prompt to the fields you need; `{__raw__}` (the whole body) is capped at 4000 characters |

The webhook agent gets only a small default tool set (web search, extract, vision, clarify), not
the Herald MCP tools; the briefing is already in the payload.

## Testing without Hermes

The sink does not check `X-Gitlab-Token`, so run it without auth just to see the payload:

```bash
uv run herald dev sink --port 8787 --out herald-sink
# HERMES_WEBHOOK_URL=http://127.0.0.1:8787/ in .env
uv run herald --data-dir /tmp/herald-try run --hours 6
```

It validates the envelope and saves it as `herald-sink/evt_<id>.json`. Replay it to Hermes:

```bash
curl -i -X POST http://127.0.0.1:8644/webhooks/herald \
  -H "Content-Type: application/json" -H "X-Gitlab-Token: $HERMES_WEBHOOK_SECRET" \
  --data-binary @herald-sink/evt_<id>.json
```
