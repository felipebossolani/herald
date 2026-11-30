# Release checklist

Every delivery path is proven on its own before a release that changes it: one channel, a real
run, nothing else in the loop. Some paths are covered by the local end-to-end harness; the rest
need the owner's real accounts. Tracking issue: #21.

## How each check runs

Every check has two steps:

1. **Preview, offline.** `herald notify preview --sample --channel <type>` prints the exact
   requests the channel would send, with the network disabled. Credentials only need to be set.
2. **Live send.** `herald notify send --sample --channel <type>` delivers the bundled sample
   briefing for real through the same notifier code, prints `-> ok` or `-> failed` per delivery
   and exits 1 when one fails. Add `--alert` to send the failed-run alert instead.

`--channel` picks every notifier of that type in the config, enabled or not, and nothing else.
If your config has two notifiers of one type (two webhooks, say), use a copy with only the one
under test. Subscribers come from the store, never from samples: run live sends with a throwaway
`--data-dir` so only the configured operator chat (`chat_id`, `room_id`, topic) is reached, and
add a test subscriber there when the channel mails a list (email). Never point a live check at
the production `data/`.

The commands below assume `D="$(mktemp -d)"` and the real `.env` loaded.

## Covered by the local harness

`scripts/e2e-local.sh <channel|all>` starts local stand-ins from `docker-compose.e2e.yml`
(Mailpit, a Conduit Matrix homeserver, a self-hosted ntfy server and two `herald dev sink`
receivers), then, one channel at a time with a config holding only that notifier
(`scripts/e2e/<channel>.json`) and a fresh data volume, runs
`herald notify send --sample` in the runtime image and checks the delivery through the
stand-in's own API. It prints PASS/FAIL per channel and exits non-zero on a failure. It needs
Docker, `curl` and `openssl`, generates fresh webhook secrets per run, opens ports on 127.0.0.1 only and removes everything afterwards
(`E2E_KEEP=1` keeps the stand-ins up to look around). It is opt-in and never runs in CI.

| Channel | Stand-in | Asserted through |
|---|---|---|
| `email` (SMTP) | Mailpit | `GET /api/v1/messages`: the test subscriber got a `Herald …` subject |
| `matrix` | Conduit (bot user and room registered by the script) | `GET /rooms/{room}/messages`: an `m.text` event with the sample headline |
| `ntfy` | self-hosted ntfy | `GET /<topic>/json?poll=1`: a message with the top headline |
| `webhook-hmac` | `herald dev sink --secret` | a `briefing.published` envelope saved by the sink (it answers 401 on a bad signature) |
| `webhook-standard-webhooks` | `herald dev sink --standard-webhooks-secret` | same, with Standard Webhooks signing |

- [ ] `scripts/e2e-local.sh all` prints PASS for every channel on the release commit.

The harness proves Herald's side of each protocol. It does not replace the real-account checks
below for hosted services (ntfy.sh, a public homeserver, a real SMTP provider).

## Needs the owner's live accounts

- [x] **Telegram**: validated for 0.1.0-beta on 2026-11-30.
  ```bash
  uv run herald notify preview --sample --channel telegram
  uv run herald --data-dir "$D" notify send --sample --channel telegram
  ```
- [x] **OpenBot via MCP**: validated for 0.1.0-beta on 2026-11-30 (see
  [integrations/openbot.md](integrations/openbot.md)). Re-check: `uv run herald-mcp --http`, then
  ask the OpenBot agent for `herald_briefing`.
- [ ] **OpenBot webhook push** (Standard Webhooks), per [integrations/openbot.md](integrations/openbot.md):
  ```bash
  uv run herald --config config.openbot.json notify preview --sample --channel webhook
  uv run herald --config config.openbot.json --data-dir "$D" notify send --sample --channel webhook
  ```
- [ ] **Hermes webhook push**, per [integrations/hermes.md](integrations/hermes.md) (a config copy
  with only the Hermes webhook):
  ```bash
  uv run herald --config config.hermes.json notify preview --sample --channel webhook
  uv run herald --config config.hermes.json --data-dir "$D" notify send --sample --channel webhook
  ```
- [ ] **Generic webhook** against a request bin and each remaining recipe in
  [integrations/](integrations/): same two commands with that recipe's config copy.
- [ ] **WhatsApp** (Cloud API, approved template):
  ```bash
  uv run herald notify preview --sample --channel whatsapp
  uv run herald --data-dir "$D" notify send --sample --channel whatsapp
  ```
- [ ] **Slack**:
  ```bash
  uv run herald notify preview --sample --channel slack
  uv run herald --data-dir "$D" notify send --sample --channel slack
  ```
- [ ] **Discord**:
  ```bash
  uv run herald notify preview --sample --channel discord
  uv run herald --data-dir "$D" notify send --sample --channel discord
  ```
- [ ] **Microsoft Teams** (Workflows webhook):
  ```bash
  uv run herald notify preview --sample --channel teams
  uv run herald --data-dir "$D" notify send --sample --channel teams
  ```
- [ ] **Google Chat** (space webhook):
  ```bash
  uv run herald notify preview --sample --channel google_chat
  uv run herald --data-dir "$D" notify send --sample --channel google_chat
  ```
- [ ] **Pushover**:
  ```bash
  uv run herald notify preview --sample --channel pushover
  uv run herald --data-dir "$D" notify send --sample --channel pushover
  ```
- [ ] **Email through Resend** (config copy with `"transport": "resend"` and a verified domain):
  ```bash
  uv run herald --config config.resend.json notify preview --sample --channel email
  uv run herald --config config.resend.json --data-dir "$D" subscribers add you@your-domain --lang pt-BR --confirmed
  uv run herald --config config.resend.json --data-dir "$D" notify send --sample --channel email
  ```
  Also send once to [mail-tester.com](https://www.mail-tester.com/) (see [email.md](email.md)).
- [ ] **Matrix and ntfy on hosted services** (a public homeserver, ntfy.sh): same commands with
  `--channel matrix` and `--channel ntfy`.
- [ ] **Static site and feeds on GitHub Pages**: the `pages` workflow publishes; open the day's
  page and validate the RSS, Atom and JSON Feed URLs.
- [ ] **Failure alert, forced.** First per channel, then a real failed run:
  ```bash
  uv run herald notify preview --sample --alert
  uv run herald --data-dir "$D" notify send --sample --alert --channel telegram
  # a real failure: an invalid AI key makes scoring fail and the run sends the alert
  ANTHROPIC_API_KEY=invalid HERALD_AI_PROVIDER=anthropic uv run herald --data-dir "$D" run --hours 6
  ```
- [ ] **Docker image from GHCR on a clean machine** (no checkout, only a config and `.env`):
  ```bash
  docker run --rm --env-file .env -v "$PWD/config.json:/app/config.json:ro" \
    ghcr.io/felipebossolani/herald:<version> notify preview --sample --channel telegram
  docker run --rm --env-file .env -v "$PWD/config.json:/app/config.json:ro" \
    -v herald-check:/app/data ghcr.io/felipebossolani/herald:<version> run
  docker volume rm herald-check
  ```
- [ ] **Credentials rotated before the public launch.**
