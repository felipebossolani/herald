# Install Herald: runbook for coding agents

You are a coding agent with shell access, and the user asked you to install Herald on this
machine: a job that once a day reads news sources, has an AI model choose and write the stories,
and delivers one short briefing to the user's channels. Follow the steps in order. Reference docs:
https://herald.day/docs/ (as Markdown with `.md`, such as https://herald.day/docs/channels.md).

Work from the raw text of the whole file, down to Troubleshooting: the commands must be run
exactly as written. If a web tool summarized it, or your terminal cut it (it is almost 30 KB), run
`curl -fsSL https://herald.day/install.md -o ~/herald-install.md`, read that file in parts first,
and delete it at the end.

## Rules

- **The user's language.** Talk to the user in the language they write in. If their only
  message was the English install prompt, take the language from the system locale
  (`echo "${LC_ALL:-${LANG:-}}"`), or English when that prints nothing, `C`, `C.UTF-8` or `POSIX`
  (usual on servers), and offer to switch. Commands, file names and config keys stay as they are.
- **One question at a time**, each with a recommended default the user can accept with "ok".
- **Secrets never pass through you.** Never ask for API keys, tokens, passwords or webhook URLs
  in the chat. Never print, `cat`, `source` or open `.env`, and never show its lines. The user
  types secrets into `.env` in their own editor. To check a key, count it:
  `grep -c '^ANTHROPIC_API_KEY=.' .env` prints `1` when it has a value and `0` when it is empty.
- **Ask before anything that costs, sends or deletes.** Steps marked **(OK required)** spend
  model tokens, deliver real messages or delete data. Run them only after the user says yes to
  that step.
- **Exact commands.** Run them as written, from the Herald folder, `~/herald` (start with
  `cd ~/herald` if your shell does not keep the directory). Replace only what a step says to
  replace: the provider, categories, languages, channels, time zone, schedule or folder.
- **Ask, don't escalate.** Don't use `sudo` or install system packages yourself; tell the user
  what to run.
- **Look for a tool with `command -v`**; never run it just to see whether it exists.
- **Exit code 1 can be the expected answer.** `grep` exits 1 when it finds nothing, `command -v`
  when a tool is missing, and `crontab -l` with `no crontab for <user>`. Read the output too.
- Linux and macOS are supported; on Windows, run everything inside WSL 2.

## 1. Check the machine

These commands only read. Note the results; ask nothing yet, unless cron is missing.

```bash
uname -s
id -u
nproc
readlink /etc/localtime
docker version --format '{{.Server.Version}}'
for c in uv git claude codex ollama gh crontab; do command -v $c; done
grep -lxE 'crond?' /proc/[0-9]*/comm
```

- `id -u` printing `0` means root. Herald works as root, in root's home and crontab. If the machine
  has a normal user (`ls /home`), recommend once starting you again as that user; if not, or if
  they prefer root, go on.
- `readlink` ends with the machine's time zone, such as `America/Sao_Paulo`, for step 6. On
  servers it is usually UTC (`Etc/UTC`, `UTC`, `Etc/GMT`), which is rarely the user's zone.
- `docker version` printing a version means Docker works. "permission denied" means the user is not
  in the `docker` group; any other error, that Docker is missing or not running.
- **Cron** starts the daily run (step 10). macOS has it built in. Linux needs `crontab` among the
  paths the `for` line prints, and a running daemon, for which the `grep` prints a
  `/proc/<pid>/comm` line. If either is missing, nothing can be scheduled here: tell the user now
  which commands to run as root, wait until they say it is done, and check again. Or offer GitHub
  Actions (limits in step 10) or going on without a schedule.

  | System | Package | Service |
  |---|---|---|
  | Debian, Ubuntu | `apt install cron` | `systemctl enable --now cron` |
  | Fedora, RHEL | `dnf install cronie` | `systemctl enable --now crond` |
  | Arch | `pacman -S cronie` | `systemctl enable --now cronie` |
  | Alpine | built in | `rc-update add crond`, then `rc-service crond start` |

  Without systemd (some WSL and containers), Debian's is `service cron start`, after every boot.
- If `~/herald` already exists, ask before touching it: it may be an install to update
  ([Updating](#updating)).

## 2. Ask: the briefing language

Herald writes the briefing in `pt-BR` (Brazilian Portuguese), `en`, `es`, `fr`, `it`, `de` or, in beta, `nl`,
`pl`, `tr`, `id`, `ja` or `ko`.
Recommend the user's language when it is one of these, otherwise `en`. They may pick several;
each extra language adds writing cost. The first one is the primary language.

## 3. Ask: the AI provider

| Provider | What the user needs | Install path |
|---|---|---|
| `anthropic` (recommended) | An Anthropic API key. Defaults to `claude-haiku-5-5` and `claude-opus-5-5`; a run usually costs well under US$ 1 | Docker or uv |
| `openai`, `openrouter`, `opencode`, `gemini` | That provider's API key and the two model ids to use (step 7) | Docker or uv |
| `claude-code` | A Claude subscription, with the `claude` CLI signed in on this machine | uv |
| `codex` | A ChatGPT subscription, with the `codex` CLI signed in on this machine | uv |
| `ollama` | A local Ollama server with the models pulled (`ollama list`) | uv |
| `none` | Nothing: a free briefing with no AI, for a first look. Each story is its source's headline and feed excerpt, untranslated and cut short, and one without an excerpt has no text; only the headings follow the briefing language | Docker or uv |

- **No key yet.** If the user will add the key of an AI provider later, choose that provider
  anyway (step 7 runs on `none` until then). Choose `none` here only for a user who wants no AI.
- If the user has no API key but step 1 found `claude` or `codex`, offer their subscription. It is
  for personal use: a briefing sent to other people should use an API key.
- `claude-code`, `codex` and `ollama` use the uv path: the CLIs are not in the Docker image, and a
  container cannot reach a local Ollama server.
- The others use Docker when step 1 found it working, else the uv path: it needs `git`, and uv
  downloads Python 3.12 itself. If `uv` is missing too, recommend installing it for this user only
  (no `sudo`, into `~/.local/bin`) and run this once they say yes; they may prefer to install
  Docker (https://docs.docker.com/get-docker/):

  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

  Its `PATH` change reaches only new shells, so write `~/.local/bin/uv` wherever a command below
  says `uv`.

## 4. Set up the folder

Follow 4a or 4b, then 4c. The launcher, `~/herald/herald`, runs Herald with this folder's
`config.json`, `.env` and `data/`; every later step calls it as `./herald`.

### 4a. Docker

```bash
mkdir -p ~/herald/data
cd ~/herald
docker pull ghcr.io/felipebossolani/herald:beta
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/config.example.json > config.json
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/.env.example > .env
chmod 600 .env
```

```bash
cat > herald <<'EOF'
#!/bin/sh
# Runs Herald from the Docker image.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
exec docker run --rm --user "$(id -u):$(id -g)" -e HERALD_AI_PROVIDER -e HERALD_COMMAND=./herald \
  ${HERALD_DOCKER_NETWORK:+--network "$HERALD_DOCKER_NETWORK"} \
  -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" \
  ghcr.io/felipebossolani/herald:beta "$@"
EOF
chmod +x herald
```

`HERALD_DOCKER_NETWORK`, when set, puts the container on that Docker network (step 6).

### 4b. uv

```bash
git clone https://github.com/felipebossolani/herald ~/herald
cd ~/herald
git checkout "$(git tag --list 'v*-beta' --sort=-v:refname | head -n 1)"
uv sync --no-dev --extra embed
cp config.example.json config.json
cp .env.example .env
chmod 600 .env
```

The checkout picks the latest beta release; git's "detached HEAD" note is expected.

```bash
cat > herald <<'EOF'
#!/bin/sh
# Runs Herald from this clone with uv.
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin:$PATH"
export HERALD_COMMAND=./herald
if [ -r "$HOME/.config/herald/claude-token" ]; then
  CLAUDE_CODE_OAUTH_TOKEN=$(cat "$HOME/.config/herald/claude-token")
  export CLAUDE_CODE_OAUTH_TOKEN
fi
exec uv run --no-sync herald "$@"
EOF
chmod +x herald
```

If step 1 found `claude`, `codex` or `uv` in a folder that is not in the launcher's `PATH` line,
add it there, so scheduled runs find it.

### 4c. Check

```bash
./herald --version
```

## 5. Ask: the categories, then run init

A category is a topic in a region. The quickest answer is a group: `br` (Brazil), `latam`, `us`,
`eu`, `apac`, `oceania`, `mea` (Middle East and Africa), `ca` (Canada), `global` (tech and AI,
fintech and crypto, macro), `topics` (13 themes, from science and health to cybersecurity, games
and travel), `sports`, or `all`. Recommend the user's region plus `global`, such as `br global`;
fewer categories make a faster, cheaper run. The groups `br`, `latam`, `us`, `eu` and `oceania`
include that region's sports: say so, and if unwanted, remove it after init, such as
`./herald categories remove br-sports`. For all 52, with names in the primary language:

```bash
./herald categories list --lang en
```

Groups, ids and list numbers can be mixed. Then save the provider and the categories:

```bash
./herald init --provider anthropic --categories br global
```

Replace `anthropic` and `br global` with the user's choices. It saves them in `.env` and
`config.json`, and prints the categories and how many sources the run will fetch.

## 6. Ask: the channels, then save the settings

Several channels are fine. Recommend Telegram: free, set up in five minutes, and it gets the whole
briefing. "None for now" is fine too: every briefing is also saved in `data/briefings/`.

| Channel | `.env` keys the user fills | Other `config.json` fields (ask; not secret) | Guide |
|---|---|---|---|
| `telegram` | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | | `#telegram-in-five-minutes` |
| `slack`, `discord` | `SLACK_WEBHOOK_URL`, `DISCORD_WEBHOOK_URL` | | `#slack-and-discord` |
| `teams` | `TEAMS_WEBHOOK_URL` | | `#microsoft-teams-workflows-webhook` |
| `google_chat` | `GOOGLE_CHAT_WEBHOOK_URL` | | `#google-chat-space-webhook` |
| `matrix` | `MATRIX_TOKEN` | `homeserver`, `room_id` | `#matrix` |
| `ntfy` | `NTFY_TOPIC` (and `NTFY_TOKEN` for a server with login) | `server` | `#phone-push-ntfy-and-pushover` |
| `pushover` | `PUSHOVER_TOKEN`, `PUSHOVER_USER` | | `#phone-push-ntfy-and-pushover` |
| `webhook` | `HERALD_WEBHOOK_URL`, `HERALD_WEBHOOK_SECRET` | | `#webhook-for-agents` |
| `whatsapp` | `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | `recipients`, `template` | `#whatsapp-official-cloud-api` |
| `email` | `SMTP_FROM`; `SMTP_HOST`, plus `SMTP_USER` and `SMTP_PASSWORD` if the server needs a login, or `RESEND_API_KEY`; optional `HERALD_UNSUBSCRIBE_URL` | `transport`, `smtp_port`, `starttls`, `ssl` | `#email-subscribers` |

The guides are sections of https://herald.day/docs/channels/: give the user the full link.

WhatsApp needs a Meta business account and an approved template. Email needs an SMTP server (or a
Resend account) that accepts the sender address; mailing other people also needs the user's own
domain and an unsubscribe endpoint. Say so before the user picks them.

Then ask the briefing's time zone. Recommend the machine's (step 1) unless it is UTC; otherwise
ask where the user lives and use that zone's IANA name, such as `Europe/Lisbon`.

Save the languages from step 2, the channels and the time zone:

```bash
./herald config set languages en
./herald config set channels telegram
./herald config set timezone America/Sao_Paulo
```

Replace `en` with the languages, the primary one first (`en es` for several); `telegram` with
the chosen channels (`telegram slack` for several, `none` for none); and `America/Sao_Paulo`
with the zone. Every channel gets all the languages.

The fields in the table's "Other" column are the only hand edits: change them in that channel's
block in `notifiers` in `config.json` with your file-editing tool, and keep it valid JSON. For
email, ask the server's port and TLS: the block ships with `"smtp_port": 587` and
`"starttls": true`; port 465 needs `"ssl": true`, a server without TLS `"starttls": false`.

**Email only: the recipients.** Email goes only to confirmed subscribers, and none exist yet. Ask
for the address that should receive the briefing (recommend the user's own) and its language, then
add it; the user consents for their own address, hence `--confirmed`:

```bash
./herald subscribers add you@example.com --lang en --confirmed
```

Replace `you@example.com` and `en`. One address gets one language: adding it again with another
`--lang` switches it. With several languages, tell the user that the others reach nobody by email
until another address subscribes in them (`-> nobody:`, not an error). Other people should
subscribe themselves through the confirmation email
(https://herald.day/docs/channels/#email-subscribers).

**Docker path: services on this machine.** Inside the container, `localhost` and `127.0.0.1` are
the container itself. A service running here (an SMTP relay, a self-hosted ntfy server) is reached
at the Docker bridge's gateway address: use the one this prints (it varies) in `.env` or
`config.json`. The service must listen on that address or on `0.0.0.0`. If a send times out
(`ConnectTimeout`), a host firewall such as ufw is dropping it: the user must allow that port from
the Docker bridge (it needs `sudo`; tell them, don't run it).

```bash
docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}'
```

**Webhook with no receiver yet.** Herald's test receiver accepts any signature and saves each event
as a file in `data/sink/`. On the uv path, in the background:

```bash
mkdir -p data
nohup ./herald dev sink --port 8787 --out data/sink > data/sink.log 2>&1 &
```

The URL for step 7 is `http://127.0.0.1:8787/`. On the Docker path, the receiver runs in its own
container on a private Docker network that Herald joins, so no port opens on this machine:

```bash
docker network create herald-test
docker run -d --name herald-sink --network herald-test --user "$(id -u):$(id -g)" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta dev sink --host 0.0.0.0 --port 8787 --out /app/data/sink
```

The URL for step 7 is then `http://herald-sink:8787/`, and the commands that send to it in step 9
start with `HERALD_DOCKER_NETWORK=herald-test`. Never publish the receiver's port
(`-p 8787:8787`): it has no authentication, writes files, and Docker's published ports bypass host
firewalls, so the internet could reach it. If a host port is really needed, use
`-p 127.0.0.1:8787:8787`.

The user puts the URL in `HERALD_WEBHOOK_URL` and any value in `HERALD_WEBHOOK_SECRET` (step 7);
after the sample send in step 9, `ls data/sink` shows one `.json` file per event.

## 7. The user fills in .env

Send the user one message with:

- the file's full path (run `echo ~/herald/.env`), to open in their own editor;
- the keys to fill, one `KEY=value` per line, no spaces around `=`: the provider's key
  (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `OPENCODE_API_KEY` or
  `GEMINI_API_KEY`), the model ids for `openai`, `openrouter`, `opencode`, `gemini` and `ollama`
  (`HERALD_SCORING_MODEL` for a cheap model, `HERALD_ENRICH_MODEL` for a strong one; don't guess
  ids: https://herald.day/docs/providers/#choosing-model-ids says where each provider lists them), and the
  keys of each channel from step 6, each with its setup guide link;
- optional: `SEC_USER_AGENT` with their name and email if they follow US categories (the SEC
  asks automated clients for contact details), and the free `FRED_API_KEY` and
  `CONGRESS_API_KEY` for the US calendar;
- that they should never paste a key into this chat.

Wait until they say they are done, then check each required key, one command per key (optional
ones, such as `SMTP_USER` for a server without login, may stay empty):

```bash
grep -c '^ANTHROPIC_API_KEY=.' .env
```

`1` means set. On `0`, tell them which key is still empty and wait again.

**No key yet** (step 3): don't wait for it. Switch to `none`, so the checks below and any
scheduled run work for free meanwhile, and tell the user what that briefing is like:

```bash
./herald config set provider none
```

Only once they say the key is in, check it as above and switch back to their provider with
`./herald config set provider anthropic` (replace `anthropic`).

**`claude-code` only.** A browser sign-in expires, so a daily job needs a long-lived token. Ask
the user to run `claude setup-token` in their own terminal and save the token it prints in
`~/.config/herald/claude-token`, created like this:

```bash
mkdir -p ~/.config/herald
touch ~/.config/herald/claude-token
chmod 600 ~/.config/herald/claude-token
```

Check it without reading it, then set `"use_oauth_token_env": true` in both `ai.scoring` and
`ai.enrichment` of `config.json`. Only the `claude` CLI reads the token.

```bash
test -s ~/.config/herald/claude-token && echo set
```

## 8. Verify, at no cost

For each enabled channel, print what it would send, without sending:

```bash
./herald notify preview --sample --channel telegram
```

Replace `telegram` with each channel. It ends with `-> ok: N requests built, not sent` (exit 0), or
with `-> failed:` and the setting that is missing (exit 1). For email it checks the settings, not
the recipients: `./herald subscribers list` shows those. Don't paste the output; tell the user it
worked, or fix the error it names.

**Shared machine.** Skip this if `nproc` printed `1` in step 1. Ask whether this machine also runs
other work (services, CI runners, scheduled jobs); recommend "yes" for a server whose load you
don't know. Herald ranks the items for a few minutes with a thread per CPU, at most 4, which slows
that work down. On a yes, halve that: set `"threads"` in the `embeddings` block of `config.json` to
`2` with 4 CPUs or more, or to `1` with 2 or 3, with your file-editing tool, and keep it valid
JSON. The run takes longer.

Then build a briefing with no AI at all. It fetches and ranks every source, sends nothing and costs
nothing. It takes 3 to 8 minutes for 300 to 500 sources on 2 vCPUs, with a progress line at least
every 30 seconds; the first run also downloads the embedding model. If it takes longer, compare N
in its `embeddings: loading ... (N threads: <why>)` line with the CPUs the machine really has (a VPS
plan names them; on some LXC VPSes and in Docker inside a container, `nproc` shows the host's). If N
is higher, set `"threads"` to the real number, delete `data/herald.db` (it holds only that dry run,
whose cached embeddings would hide the difference) and run it again:

```bash
HERALD_AI_PROVIDER=none ./herald --dry-run
```

It ends with a run report (`status=ok`) and one `briefing <lang>:` line per language, pointing at
`data/briefings/<date>.<lang>.dry-run.md` (`/app/data` inside Docker is `~/herald/data`). Show the
user the `funnel` line and offer to show the briefing; before you do, say that without AI its
entries are cut feed excerpts and some have no text. Note the `took` time on the report's first
line: step 10 uses it. A `status=failed` report names the problem.

## 9. First send and first run (OK required)

Ask before each command and run it only after a yes. First the bundled sample briefing, to each
channel, to prove it arrives (no AI cost):

```bash
./herald notify send --sample --channel telegram
```

On the Docker path with the test receiver from step 6, for the webhook:

```bash
HERALD_DOCKER_NETWORK=herald-test ./herald notify send --sample --channel webhook
```

`-> ok:` means delivered; ask the user to confirm it arrived. For email, `-> nobody:` on one
language is expected when the user's address reads another (exit 0); `-> warning: email reaches
nobody` (exit 1) means the recipient from step 6 is missing.

Then the first real run. It uses the AI provider (with an API key, usually under US$ 1; with a
subscription, it counts against the plan), takes a few minutes, delivers to every enabled
channel and records what was published:

```bash
./herald
```

With the Docker test receiver, run it as `HERALD_DOCKER_NETWORK=herald-test ./herald`. A user who
would rather read it before anything is sent can have `./herald --dry-run` instead, which also
spends tokens. Show the report's `total` cost line, and note its `took` time for step 10.

**Only if the webhook went to the test receiver from step 6:** once the user has seen it work, stop
the receiver, with `docker rm -f herald-sink` and then `docker network rm herald-test` on the
Docker path, or `pkill -f '[h]erald dev sink'` on the uv path. Then, unless the user points
`HERALD_WEBHOOK_URL` at a real receiver now (https://herald.day/docs/webhooks/), turn the channel
off, or every run ends `partial` with a failed webhook delivery:

```bash
./herald config set channels telegram
```

Replace `telegram` with the channels from step 6 without `webhook` (`none` if there is no other).

## 10. Schedule it

Ask, one at a time: the delivery time (recommend 06:30) and the days (recommend weekdays, `1-5`;
or every day), both in the briefing's time zone from step 6.

Recommend this machine (cron) when it is on at that hour. Offer GitHub Actions when it is not,
unless the provider is `claude-code`, `codex` or `ollama` (they need this machine) or a channel
is `email` (its subscriber list lives in `data/`, which Actions doesn't keep).

### On this machine (cron)

If cron was missing in step 1, check again before adding the line below; if it is still missing,
use GitHub Actions or leave Herald unscheduled.

Start the run early enough to be done by the delivery time. Take the longest `took` of the runs in
steps 8 and 9 (`./herald runs` lists them), leaving out one from before a `threads` change; the
same setup can vary by half from one run to the next. Add 10 minutes for the AI calls, unless the
user wants no AI at all: the run in step 9 reused the embeddings of step 8, so it took less than a
scheduled run will. Then add a third (at least 5 minutes) and move the start back to the quarter
hour before it (:00, :15, :30 or :45), when cron calls. For example, 12 minutes with no AI to add
need 17: delivery 06:30, start 06:00. Once a pending key is in, check the `took` of the first
scheduled run with it.

Save the start time, and the days unless it is every day, in `config.json`:

```bash
./herald schedule set 06:00
```

```bash
./herald schedule days 1-5
```

Replace `06:00` with the start time and `1-5` with the days in cron weekday syntax (`1-5`,
`0,6`); for every day, skip `schedule days`. Then one fixed cron line calls Herald every 15
minutes, and `run --scheduled` runs the briefing when the saved time comes in the briefing's zone,
whatever the machine's zone and through daylight saving. Every other call exits at once and logs
at most one line an hour (`not due: ...`).

```bash
crontab -l
```

If it lists a Herald line from an earlier install (`run --at`), remove it first with the
`grep -v` command under Uninstalling, then:

```bash
(crontab -l 2>/dev/null; echo '*/15 * * * * "$HOME/herald/herald" run --scheduled >> "$HOME/herald/data/cron.log" 2>&1') | crontab -
```

Keep the user's other crontab lines. After the next quarter hour, `tail -n 1 data/cron.log` must
show a line; with no such file, cron isn't calling: check its daemon (step 1). Docker Desktop (on
macOS) must be running and the machine awake at the start time.

### On GitHub Actions

The workflow `.github/workflows/daily.yml` runs in the user's fork of the repository, with the
API-key providers or `none` and every channel except `email`. It reads each `.env` key from the
GitHub secret of the same name, and needs `gh`, signed in (`gh auth status`).

```bash
gh repo fork felipebossolani/herald --clone=false
```

Ask the user to open `https://github.com/<their user>/herald/actions` and enable workflows (a
fork starts with them off). Then, with their GitHub user in place of `OWNER`:

```bash
gh secret set HERALD_CONFIG_JSON --repo OWNER/herald < config.json
gh secret set HERALD_AI_PROVIDER --body anthropic --repo OWNER/herald
gh variable set HERALD_DAILY --body true --repo OWNER/herald
```

Replace `anthropic` with the chosen provider. Ask the user to run
`gh secret set NAME --repo OWNER/herald` in their own terminal for each key from step 7,
`HERALD_SCORING_MODEL` and `HERALD_ENRICH_MODEL` included (it prompts for the value), then check
the names, never the values:

```bash
gh secret list --repo OWNER/herald
```

It runs at 06:00 São Paulo time (`0 9 * * 1-5`, UTC) on weekdays. For another time, change the
`cron` line (UTC) and `TZ` in the fork's `daily.yml`. A test run on demand spends tokens but
sends nothing (OK required): `gh workflow run daily.yml --repo OWNER/herald -f dry_run=true`.

## 11. Tell the user what they have

Briefly:

- **Where things live** (`~/herald`): `config.json` (settings), `.env` (keys; only they edit it),
  the launcher `herald`, and `data/`: briefings in `data/briefings/<date>.<lang>.md` (a dry run's
  in `<date>.<lang>.dry-run.md`), run reports in `data/reports/`, the cron log in `data/cron.log`.
- **Schedule:** the delivery time, the start time, the time zone and days, and where it runs, or
  that nothing is scheduled. `grep 'status=' data/cron.log` shows each run's status and `took`; if
  that grows past the head start, start earlier (`./herald schedule set <time>`). A `partial` run
  went out but something failed, such as a channel, named on its `failures` line.
- **Per-category times** (cron only): a category can go out at its own time, as its own message,
  for example `./herald schedule set br-sports 07:00`; `./herald schedule` lists them all.
- **Changes:** `./herald categories list`, `add`, `remove` or `set`, and the `./herald config set`
  commands of step 6 for channels (those left out go off), languages and time zone. A new
  channel's keys go in `.env`; test it as in step 8. With email on, a new language reaches nobody
  by email until an address subscribes in it.
- **Email recipients:** `./herald subscribers add <address> --lang <language> --confirmed`,
  `./herald subscribers list`, `./herald subscribers unsubscribe <address>`.
- **Past runs:** `./herald runs` (dry runs are marked). Docs: https://herald.day/docs/
- **With `none`:** what that briefing is like (step 3), and how to set an AI provider (step 7).

## Updating

Docker:

```bash
docker pull ghcr.io/felipebossolani/herald:beta
```

uv (the latest beta release). If `command -v uv` prints nothing, write `~/.local/bin/uv` wherever a
command says `uv`:

```bash
cd ~/herald
git fetch --tags
git checkout "$(git tag --list 'v*-beta' --sort=-v:refname | head -n 1)"
uv sync --no-dev --extra embed
```

Then check with `./herald --version`. What changed:
https://github.com/felipebossolani/herald/blob/main/CHANGELOG.md

## Uninstalling (OK required)

This deletes the briefings, the history and any subscribers. Leave the Herald folder first: a
shell left inside a deleted folder fails later commands.

```bash
cd ~
crontab -l | grep -v 'herald/herald' | crontab -
[ -n "$(crontab -l 2>/dev/null)" ] || crontab -r
docker ps -aq --filter ancestor=ghcr.io/felipebossolani/herald:beta | xargs -r docker rm -f
docker network ls -q --filter name=^herald-test$ | xargs -r docker network rm
docker image rm ghcr.io/felipebossolani/herald:beta
pkill -f '[h]erald dev sink'
rm -rf ~/herald
rm -f ~/.config/herald/claude-token
rm -rf ~/.cache/huggingface ~/.cache/Microsoft/DeveloperTools/.onnxruntime
uv cache clean
```

The second `crontab` line removes a crontab left empty. Skip the lines that don't apply: the two
`crontab` lines when `command -v crontab` prints nothing; the `docker` lines on the uv path;
`pkill`, the `~/.cache` line and `uv cache clean` on the Docker path (`pkill` exits 1 when nothing
was running). Keep `~/.cache/huggingface` if the user runs other Hugging Face tools
(https://herald.day/docs/privacy/#files-outside-the-data-folder).

If you installed uv in step 3, remove it too, unless the user wants to keep it. First, with your
file-editing tool, delete only the line its installer added to the shell profiles
(`. "$HOME/.local/bin/env"` in `~/.profile`, `~/.bashrc` and `~/.zshrc`), or every new login shell
prints an error; delete `~/.zshrc` if the installer created it and it is now empty. Then:

```bash
rm -rf "$(~/.local/bin/uv python dir)" "$(~/.local/bin/uv tool dir)" "$(~/.local/bin/uv cache dir)"
rm -f ~/.local/bin/uv ~/.local/bin/uvx ~/.local/bin/env ~/.local/bin/env.fish
rm -f ~/.config/uv/uv-receipt.json ~/.config/fish/conf.d/uv.env.fish
```

On GitHub Actions, turn the job off with
`gh variable set HERALD_DAILY --body false --repo OWNER/herald`, or let the user delete the fork.

## Troubleshooting

- **`permission denied` on the Docker socket:** the user must join the `docker` group
  (`sudo usermod -aG docker $USER`, then log in again) or use the uv path.
- **`error: no categories found`:** `config.json` is not where the launcher mounts it; run
  `./herald` from `~/herald`.
- **A key is set but the run says it is missing:** a space around `=`, or quotes that don't
  match, in `.env`. Ask the user to check that line; don't read it yourself.
- **The AI calls fail** (`status=failed`, no stories scored): wrong key, no credit, or an expired
  CLI sign-in. The report in `data/reports/` says which provider failed.
- Anything else: https://github.com/felipebossolani/herald/issues
