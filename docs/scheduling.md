# Scheduling

Herald is a job, not a server: run it once a day with cron, Docker or GitHub Actions. For the
long-running Telegram bot, see [Channels](channels.md#telegram-bot-for-subscribers).

## cron

On the machine where your keys or CLI login live, save the time in `config.json` and let cron
call Herald every 15 minutes:

```bash
herald schedule set 06:15        # the start time, in config.json's timezone
herald schedule days 1-5         # optional: Monday to Friday; every day by default
```

```
*/15 * * * *  cd /path/to/herald && PATH=$HOME/.local/bin:/usr/bin:/bin uv run herald run --scheduled >> data/cron.log 2>&1
```

This needs `crontab` and a running cron daemon, which some Linux servers lack: install `cron`
(Debian, Ubuntu) or `cronie` (Fedora, RHEL, Arch) and enable its service. Until then nothing runs,
whatever `herald schedule` says.

Each call works out what is due in `config.json`'s `timezone` and runs it. A time is due from
that moment until 3 hours later, for its categories that have not run that day
(`data/herald.db` keeps the day each category last ran), so a call missed because the machine was
off or a run was still going catches up at the next one, and a time near midnight works across
the date change. A run that fails is tried once more at a later call within those 3 hours; if
that fails too, its categories wait for the next day. `days` takes cron's weekday syntax (`1-5`,
`0,6`; `0` or `7` is Sunday); `herald schedule days all` goes back to every day. Changing the
time later is one `herald schedule` command: the cron line never changes, and no category runs
twice in a day (one that already ran waits for the next day). `run --scheduled` without a time
in `config.json` stops with a hint to run `herald schedule set HH:MM`. It takes no `--dry-run`:
to try what an edition would send, run `herald run --dry-run --profile <category>`.

A call with nothing due exits at once with code 0 and logs at most one line an hour,
`not due: next edition <day> <time> <zone>; nothing to do`, so `data/cron.log` shows that cron is
calling. One scheduled run goes at a time: a call that finds another one still going (it holds
`data/schedule.lock`) logs `busy: ...`, exits 0, and what is due runs at the next call. Log lines
are stamped in the briefing's time zone, with its UTC offset.

Cron reads its schedule in the machine's time zone, usually UTC on a server, and most cron
versions can't be told another one; this way neither that zone nor a daylight saving change moves
the briefing, and the weekdays are yours, not the server's. With a call every 15 minutes, a time
on a quarter hour (06:00, 06:15, 06:30, 06:45) starts on the minute; any other time starts at the
next quarter hour.

Cron does not load your shell profile, so `PATH` must include `uv` (and `claude`/`codex` if you
use them). Set `schedule.skip_non_business_days` to `true` to skip B3 holidays.

**Start early enough.** A run takes a while: it fetches every source, embeds the stories and, with
an AI provider, waits for the model. With no AI, a few hundred sources take 4 to 7 minutes on 2
vCPUs, and the same setup can vary by half from one run to the next, mostly in the fetch
([Getting started](getting-started.md#how-it-works)). Measure it instead of guessing: every
run report starts with `took 12m 05s`, and `herald runs` lists each run's duration. Run
`HERALD_AI_PROVIDER=none herald --dry-run` (free), then one real run, which reuses the embeddings of
the first and so shows less than a scheduled run takes. Take the first one's time, add the real
run's `score` and `enrich` times from the log, add a
margin (a third, at least five minutes), and start that much before the time you want to read
it. Keep an eye on `took` in `data/cron.log` as you add
categories or languages.

### Per-category times

A category can have its own time; the others use the default one. For example sports at 07:00,
once the night's results are in, Brazil markets at 20:00, after the close, and the rest at 06:15:

```bash
herald schedule                          # every category: on/off, time (own or default), days
herald schedule set 06:15                # the default time
herald schedule set br-sports 07:00      # category ids, numbers or groups, as in `categories`
herald schedule set sports 07:00         # a group sets every category in it
herald schedule reset br-sports          # back to the default time
herald schedule days 1-5                 # or: herald schedule days all
```

`herald schedule` shows the days only for the categories that are on, and `not scheduled` for all of
them while there is no default time.

They are saved in `config.json`:

```json
"schedule": {"time": "06:15", "days": "1-5", "categories": {"br-sports": "07:00", "br-markets": "20:00"}}
```

Each distinct time is one edition: a run of the enabled categories that use it, and only of them,
so it fetches only the sources that feed them. Categories that share a time go out together. The
default edition also carries the calendars (the Upcoming section); when no enabled category uses
the default time, the earliest edition does. `days` applies to every edition. When two editions
are due at the same call, they run one after the other.

- **Delivery.** Each edition is its own message. One other than the default says which in its
  title or email subject, such as `Herald — Wednesday, December 2, 2026 · 20:00`. Telegram bot
  subscribers get only the editions with a category they follow, plus the calendar from the
  edition that carries it.
- **No repeats.** A story published in one edition is not repeated in a later one, the same way
  stories are not repeated on later days.
- **Files.** The default edition writes `data/briefings/<date>.<lang>.md`, as before; the others
  `<date>.<HHMM>.<lang>.md`, such as `2026-12-02.2000.pt-BR.md`; a category moved to a time
  that already went out that day gets the time of the call that runs it, so no edition
  overwrites another (a dry run adds `.dry-run`). The
  bot's `/today` and the MCP `herald_briefing` tool return every edition of the latest day, in
  time order; `herald notify preview` shows each one as its own message; with `site` on, each
  edition gets its own page.
- `herald runs` shows the categories each run covered; `all enabled` is a run of every category
  that was on at the time.
- Turning categories on and off stays with `herald categories`. A category that is off keeps its
  own time, which applies again once it is back on; `schedule set` on one that is off saves the
  time and says so.

### One run a day at a fixed time

Crontabs written before `run --scheduled` keep working: one run of every enabled category, in the
hour that starts at `--at`, whatever `schedule` says.

```
10 * * * *  cd /path/to/herald && PATH=$HOME/.local/bin:/usr/bin:/bin uv run herald run --at 06:10 --days 1-5 >> data/cron.log 2>&1
```

`--at 06:10` runs the briefing only in the hour that starts at 06:10 in `config.json`'s
`timezone`, and `--days 1-5` only from Monday to Friday there. For every day, leave `--days` out:
every day is the default. Don't write `--days *` in a crontab: cron runs the line with `sh` in
your home folder, which expands a bare `*` to the file names there, and every call fails; quote it
(`--days "*"`) if you must spell it. Every other call exits at once with code 0 and logs one line,
`not due: runs at 06:10 <zone> ...`. Keep the cron minute equal to the `--at` minute so the run
starts on time. Only when one of the two zones is offset by a half hour (India, Iran,
Newfoundland, central Australia) is the cron minute different: convert it, for example with
`date -d 'TZ="Asia/Kolkata" 06:10' +%M` on Linux.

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
[Getting started](getting-started.md#run-the-docker-image), set the time with the same
`docker run` line ending in `schedule set 06:15`, and schedule that line (without `-it`) from
cron every 15 minutes with `run --scheduled` as [above](#cron), for example:

```
*/15 * * * *  cd /path/to/herald && docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta run --scheduled >> data/cron.log 2>&1
```

## GitHub Actions

`.github/workflows/daily.yml` runs at 06:00 BRT on weekdays (the `cron` line is in UTC): one run
a day with every category, whatever `schedule` says. Per-category times need a machine with cron.
To turn it on in your fork:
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
