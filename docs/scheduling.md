# Scheduling

Herald is a job, not a server: run it once a day with cron, Docker or GitHub Actions. For the
long-running Telegram bot, see [Channels](channels.md#telegram-bot-for-subscribers).

## cron

On the machine where your keys or CLI login live:

```
0 6 * * 1-5  cd /path/to/herald && PATH=$HOME/.local/bin:/usr/bin:/bin uv run herald >> data/cron.log 2>&1
```

This runs at 06:00 in the server's time zone, Monday to Friday. Cron does not load your shell
profile, so `PATH` must include `uv` (and `claude`/`codex` if you use them). Set
`schedule.skip_non_business_days` to `true` to skip B3 holidays.

## Docker

From a clone, with `compose.yaml` (it builds the image locally):

```bash
cp config.example.json config.json && cp .env.example .env   # the files must exist before mounting
docker compose build
docker compose run --rm herald init                 # onboarding inside the container
docker compose run --rm herald                      # one run; schedule with cron/systemd
docker compose run --rm herald run --dry-run --hours 12
```

`config.json` and `.env` are mounted read-write, so `init` and `categories` can save your choices.
History, briefings and the embedding model live in the `herald-data` volume. Tagged releases
also publish a ready image, `ghcr.io/felipebossolani/herald:<version>`, built by
`.github/workflows/release.yml` after the isolated tests pass. The Docker image works with
API-key providers only; `claude-code` and `codex` need the host, where the CLI is signed in.
Changes per version are in [`CHANGELOG.md`](../CHANGELOG.md).

With the published image instead of a clone, set it up as in
[Getting started](getting-started.md#run-the-docker-image) and schedule the same `docker run`
line (without `-it`) from cron, for example:

```
0 6 * * 1-5  cd /path/to/herald && docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta >> data/cron.log 2>&1
```

## GitHub Actions

`.github/workflows/daily.yml` runs at 06:00 BRT on weekdays (the `cron` line is in UTC). To turn
it on in your fork:
- set the repository variable `HERALD_DAILY=true`;
- add your `config.json` as the `HERALD_CONFIG_JSON` secret;
- add each variable you filled in `.env` as a secret of the same name.

```bash
gh variable set HERALD_DAILY --body true
gh secret set HERALD_CONFIG_JSON < config.json
gh secret set ANTHROPIC_API_KEY    # prompts for the value
```

The workflow passes every variable of `.env.example` from the secret of the same name; a secret
you don't set arrives empty, which Herald treats as unset:

| Secrets | For |
|---|---|
| `HERALD_AI_PROVIDER`, `HERALD_SCORING_MODEL`, `HERALD_ENRICH_MODEL` | The AI provider (`anthropic` when unset) and its models |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `OPENCODE_API_KEY`, `GEMINI_API_KEY` | The provider's key |
| `FRED_API_KEY`, `CONGRESS_API_KEY`, `SEC_USER_AGENT` | US data APIs and the contact the SEC asks for |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | The Reddit sources |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Telegram |
| `SMTP_FROM`, `HERALD_UNSUBSCRIBE_URL`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `RESEND_API_KEY` | Email |
| `SLACK_WEBHOOK_URL`, `DISCORD_WEBHOOK_URL`, `TEAMS_WEBHOOK_URL`, `GOOGLE_CHAT_WEBHOOK_URL` | Slack, Discord, Teams, Google Chat |
| `HERALD_WEBHOOK_URL`, `HERALD_WEBHOOK_SECRET`, `HERALD_WEBHOOK_TOKEN` | The webhook |
| `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | WhatsApp |
| `MATRIX_TOKEN` | Matrix |
| `NTFY_TOPIC`, `NTFY_TOKEN`, `PUSHOVER_TOKEN`, `PUSHOVER_USER` | ntfy and Pushover |
| `GITHUB_TOKEN` | The GitHub source's rate limit: the workflow's own token, nothing to add |
| `HERALD_MCP_TOKEN` | Not used by the daily run |

It works with the API-key providers (`anthropic`, `openai`, `openrouter`, `opencode`,
`gemini`) and `none`; `claude-code` and `codex` need your signed-in CLI, and `ollama` a server
the runner can reach. Every channel works except email: subscriber data
(`data/subscribers.db`) is never cached on Actions, so send email from a host of your own. You
can also start it by hand: `gh workflow run daily.yml`, with `-f dry_run=true` to send nothing.
