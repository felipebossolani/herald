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

`.github/workflows/daily.yml` runs at 06:00 BRT on weekdays. To turn it on:
- set the repository variable `HERALD_DAILY=true`;
- add `HERALD_CONFIG_JSON` and your API keys as secrets.

It works with API-key providers only, and never caches subscriber data. You can also start it
by hand.
