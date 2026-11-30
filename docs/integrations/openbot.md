# OpenBot

Status: **MCP verified** (2026-11-29, OpenBot v0.81.1, streamable HTTP with a bearer header).
Webhook push: **not supported yet** (see below); use a scheduled routine instead.

Official docs used (OpenBot's docs live in its repository):
[webhooks](https://github.com/nightly-labs/openbot/blob/main/docs/webhooks.md),
[integrations](https://github.com/nightly-labs/openbot/blob/main/docs/architecture/integrations.md),
[glossary](https://github.com/nightly-labs/openbot/blob/main/docs/glossary.md),
[releases](https://github.com/nightly-labs/openbot/releases).

## What you get

- **Pull:** an OpenBot agent with Herald's MCP tools answers questions about today's briefing,
  one category of it or past stories, and can change what you follow.
- **Daily delivery:** an OpenBot routine runs at a fixed time, asks for the briefing and sends
  the answer where you choose.

## Pull: MCP

**1. Serve Herald over HTTP.** In Herald's `.env`, set `HERALD_MCP_TOKEN` (16+ characters,
`openssl rand -hex 32`), then:

```bash
uv run herald-mcp --http            # http://127.0.0.1:8765/mcp
```

If OpenBot runs on the same machine as Herald you can use STDIO instead: command
`/path/to/herald/.venv/bin/herald-mcp`, environment `HERALD_CONFIG=/path/to/herald/config.json`.

**2. Add the server in OpenBot.** Use **Add MCP server**:

- Transport: **Streamable HTTP**
- URL: `http://127.0.0.1:8765/mcp`
- Header: `Authorization` = `Bearer <HERALD_MCP_TOKEN>`

This is the combination verified on 2026-11-29. OpenBot masks stored header values for workspace
members.

**3. Give the tools to an agent.** MCP servers are assigned per agent. Give Herald to the agent
that should use it, and tell it which tools to use, read-only first: `herald_briefing`,
`herald_categories`, `herald_history_search`. Add `herald_follow` / `herald_unfollow` only for an
agent that may change what you follow. OpenBot's docs do not describe a per-tool allow list (only
per-server assignment); check your version's docs.

Then ask the agent: "Use herald_briefing for today's Brazilian markets section."

## Daily delivery: scheduled routine

Create a **Routine** for the agent above:

- Schedule: daily, at a time after Herald's run finishes, with your timezone
- Instruction: "Call herald_briefing and send me the five items that matter most, one line each,
  with links."
- **Send answers to:** the channel or chat where you want it

This uses only the MCP connection above, so it needs nothing from the webhook.

## Push: webhook (not supported yet)

OpenBot has webhook-triggered routines, but Herald cannot call them yet:

- OpenBot accepts only HMAC-signed requests: either its own headers (`X-OpenBot-Timestamp`,
  `X-OpenBot-Delivery-Id`, `X-OpenBot-Signature: sha256=<hex>` over
  `<timestamp>.<deliveryId>.<body>`) or the Standard Webhooks headers (`webhook-id`,
  `webhook-timestamp`, `webhook-signature`). There is no bearer token option.
- Herald's `webhook` notifier signs with `X-Herald-Signature` (`t=<ts>,v1=<hex>` over
  `<ts>.<body>`) or sends a bearer token, so OpenBot answers 401.
- OpenBot also caps the body at 64 KiB and expects `{"type": ..., "occurredAt"?: ..., "data"?: ...}`.

Until Herald can sign in one of those schemes, use the scheduled routine above. This page will
get the webhook recipe once it can.

## Troubleshooting

| Symptom | Cause |
|---|---|
| OpenBot cannot connect to the server | `herald-mcp --http` not running, or the URL does not end in `/mcp` |
| 401 from Herald | the header is missing `Bearer ` or the token differs from `HERALD_MCP_TOKEN` in Herald's `.env` |
| `herald-mcp --http` exits at start | `HERALD_MCP_TOKEN` unset or shorter than 16 characters |
| The agent does not see Herald's tools | the server is not assigned to that agent |
| `herald_briefing` says no briefing found | Herald has not run yet today, or the routine runs before Herald finishes; move the routine later |
| The routine answers in the wrong language | pass `language` explicitly: "Call herald_briefing with language en" |

## Testing without OpenBot

Check the MCP side with the MCP Inspector before adding the server to OpenBot:

```bash
npx @modelcontextprotocol/inspector
# Transport: Streamable HTTP, URL: http://127.0.0.1:8765/mcp,
# header Authorization: Bearer <HERALD_MCP_TOKEN>; then list tools and call herald_briefing
```

`herald dev sink` only applies to webhook push, which OpenBot cannot receive from Herald yet.
