<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/lockup-dark.svg">
    <img src="docs/brand/lockup.svg" alt="Herald" width="300">
  </picture>
</p>

**Your morning herald.** An open-source daily briefing curated by AI. Brazil-first, with Latin American, full US,
European, Asia-Pacific, Middle East, African and global coverage of tech, AI, fintech, payments, crypto, markets, economy, politics,
regulation and sports, plus science, health, climate and energy, culture and startups. You pick the categories you follow. Every edition comes in Brazilian
Portuguese and English.

🇧🇷 [Leia em português](README.pt-BR.md) · Website: [felipebossolani.github.io/herald](https://felipebossolani.github.io/herald/)

Herald reads a few hundred sources: news sites, newsletters, and official data from BCB, IBGE,
CVM, SEC, the Fed and others. It discards most of it without spending a token, merges the same
story told by many outlets, asks a cheap model to score what is left, and has a strong model
write short, factual entries in both languages. Sources are attached by code, never invented by
the model. A typical full run with API keys costs well under US$ 1.

## How it works

Herald is a **job, not a server**. Each run collects the last N hours of news, builds the
briefing, delivers it to the channels you enabled, records what was published and exits. You
run it once a day with a scheduler (cron, systemd, Docker, GitHub Actions).

```
06:00  scheduler starts `herald`
       fetch ~690 sources → normalize → drop already published → pre-filter (no LLM)
       → cluster → score (cheap model) → select (thresholds, caps, diversity)
       → write (strong model, pt-BR + en in one call) → render Markdown
       → deliver (Telegram, email, Slack, Discord, Teams, Google Chat, webhook, static site)
       → record history → exit
```

Every briefing is also saved to `data/briefings/<date>.pt-BR.md` and `.en.md`, and every run
writes a report to `data/reports/`:

```
Herald run 20261130T090002-1a2b3c  window=24h  status=ok  (America/Sao_Paulo)
funnel  fetched 4,112 → normalized 4,020 → unseen 3,870 → prefiltered 392 → clusters 268 → scored 268 → selected 30 → enriched 30
sources 3 skipped · 21 empty · 4 error · 262 ok
ai      scoring    claude-haiku-5-5        12 calls    71,204 in (48,000 cached) / 11,890 out  $0.0127
ai      enrichment claude-opus-5-5         30 calls   118,330 in (0 cached) / 24,770 out  $0.9687
total   $0.9814
```

(Illustrative numbers. Costs come from the `ai.pricing` table in your config.)

Design details: [`docs/architecture.md`](docs/architecture.md) · Source status:
[`docs/sources-report.md`](docs/sources-report.md) · Privacy/LGPD:
[`docs/privacy.md`](docs/privacy.md) · Brand: [`docs/brand`](docs/brand/README.md)

## Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/felipebossolani/herald && cd herald
uv sync --extra embed            # 'embed' adds local multilingual embeddings (fastembed)

uv run herald init               # onboarding: creates config.json and .env, asks provider + categories
# fill in the provider's key in .env, if it needs one (see below)

uv run herald --dry-run          # writes data/briefings/<date>.*.md, sends nothing, records nothing
uv run herald                    # real run: delivers to enabled channels and records history
```

`herald init` asks two questions:
- which AI provider to use, saved as `HERALD_AI_PROVIDER` in `.env`;
- which categories to follow, saved as `profiles.enabled` in `config.json`.

For scripts, pass both as flags: `herald init --provider anthropic --categories br eu-politics sports`.

**Zero-cost smoke test**, with no keys at all: `HERALD_AI_PROVIDER=none uv run herald --dry-run`.
Pre-filter relevance becomes the score and entries use the feed text.

## 1. Choose your categories

A category is a topic in a region, for example "Brazil Markets" or "Europe Politics", or a topic
followed across regions, such as "Science", with Brazilian and global sources. Each one is a
profile in `profiles/` with its own relevance rules and scoring rubric. There are 34:

| Region | Categories |
|---|---|
| Brazil | `br-markets`, `br-economy`, `br-politics`, `br-regulatory`, `br-fintech`, `br-tech-startups`, `br-sports` |
| Latin America | `latam-economy`, `latam-politics`, `latam-tech` |
| United States | `us-markets`, `us-economy-fed`, `us-politics`, `us-regulatory`, `us-sports` |
| Europe | `eu-markets`, `eu-economy`, `eu-politics`, `eu-regulatory`, `eu-sports` |
| Asia-Pacific | `apac-economy`, `apac-tech`, `apac-politics` |
| Middle East and Africa | `mea-geopolitics`, `mea-economy`, `mea-fintech` |
| Global | `global-tech-ai`, `global-fintech-crypto`, `global-macro` |
| Topics | `science`, `health`, `climate-energy`, `culture`, `startups-vc` |

Change them at any time:

```bash
herald categories list                  # all categories, [x] = followed (--lang en for English names)
herald categories add sports            # add the three sports categories
herald categories remove us-sports
herald categories set br eu-politics    # replace the whole selection
```

Wherever a category id is accepted, you can also use:
- the number shown by `list`;
- a region: `br`, `latam`, `us`, `eu`, `apac`, `mea`, `global`;
- `topics` (the five topic categories);
- `sports` (the three sports categories);
- `all`.

Sources whose categories you don't follow are not fetched at all, so a smaller selection also
means a faster run. The example config follows the 13 business and politics categories, with no
Latin America, Europe, Asia-Pacific, Middle East and Africa, topics or sports.

## 2. Choose an AI provider

Set `HERALD_AI_PROVIDER` in `.env`. It applies to both stages in `config.example.json`. Models come
from `HERALD_SCORING_MODEL` and `HERALD_ENRICH_MODEL`; leave them empty to use the provider
default. If a provider block has no `api_key`, Herald reads the provider's environment variable.

| `HERALD_AI_PROVIDER` | Auth | Default models (scoring / writing) | Notes |
|---|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY` | `claude-haiku-5-5` / `claude-opus-5-5` | System prompt cached across batches; `effort` sets reasoning depth |
| `openai` | `OPENAI_API_KEY` | set explicitly | Chat Completions; `base_url` for any compatible server |
| `openrouter` | `OPENROUTER_API_KEY` | set explicitly (from the OpenRouter catalog) | One key, many vendors |
| `opencode` | `OPENCODE_API_KEY` | set explicitly (from the Go plan model list) | OpenCode Go subscription; set `base_url` to `https://opencode.ai/zen/v1` for Zen |
| `gemini` | `GEMINI_API_KEY` | set explicitly | `google-genai` |
| `ollama` | none | set explicitly | Local models (`http://localhost:11434/v1`) |
| `claude-code` | your `claude` login | `haiku` / `opus` | Uses your Claude subscription through the installed CLI |
| `codex` | your `codex` login | account default | Uses your ChatGPT subscription through the installed CLI |
| `none` | | | No LLM |

Scoring and writing can use different providers: edit `ai.scoring` and `ai.enrichment` in
`config.json`.

### Using a Claude or ChatGPT subscription (`claude-code`, `codex`)

Herald runs the unmodified CLI you installed and signed in to, as a subprocess, and reads its
JSON output. It never reads or stores the CLI's credentials.

- Each call starts in an empty temporary directory with every tool disabled: no shell, files,
  web, MCP servers, plugins or hooks. Text from a feed cannot make the agent do anything.
- Usage counts against your plan's limits. The cost report shows `$0.0000`.
- `claude-code` removes `ANTHROPIC_*` variables from the child process, so the subscription is
  used even if `.env` also has an API key.
- Herald must run **on the machine where the CLI is signed in**, so GitHub Actions won't work
  with these providers. They also don't work inside the Docker image, which has no signed-in
  CLI: run Herald on the host (cron) with these providers.
- **Unattended runs:** a browser sign-in expires after a while. For a daily job, run
  `claude setup-token` once in a terminal, keep the token in a file only you can read, export it
  as `CLAUDE_CODE_OAUTH_TOKEN` in the cron script, and set `"use_oauth_token_env": true` in both
  `ai.scoring` and `ai.enrichment`. Herald then lets the CLI read that variable; it never reads
  or stores the value itself. Without the flag the variable is removed like the others.
- This is for personal use. Anthropic's terms reserve subscription logins for individual use,
  so a briefing you send to other people should use an API key.

## 3. Receive the briefing

Turn on one or more channels in the `notifiers` list in `config.json` (`"enabled": true`). Each
channel picks its own `languages`.

| Channel | You get | Config keys |
|---|---|---|
| `telegram` | A message from your own bot, split at story boundaries; with `subscribers`, a personal briefing for everyone who subscribed to the bot ([below](#telegram-bot-for-subscribers)) | `bot_token`, `chat_id`, `subscribers`, `privacy_url` |
| `email` | A daily email to confirmed subscribers (double opt-in, LGPD), over SMTP or the Resend API ([below](#email-subscribers)) | `transport`, `from`, `unsubscribe_base_url`, `privacy_url`, `logo_url`; SMTP: `smtp_host`, `smtp_port`, `starttls`/`ssl`, `username`, `password`; Resend: `api_key` |
| `slack` | A post in a channel | `webhook_url` (incoming webhook) |
| `discord` | A post in a channel; link previews suppressed | `webhook_url` |
| `teams` | Adaptive Cards in a Microsoft Teams channel through a Workflows webhook ([below](#microsoft-teams-workflows-webhook)) | `webhook_url`, `interval_s` |
| `google_chat` | Cards in a Google Chat space, one thread per day ([below](#google-chat-space-webhook)) | `webhook_url`, `interval_s` |
| `webhook` | Versioned JSON events for any agent platform or your own service ([below](#webhook-for-agents)) | `url`, `auth`, `headers`, `events`, `format`/`template` |
| `whatsapp` | An approved template (date, story count, top 3 headlines, optional link) or the full text, through Meta's official Cloud API ([below](#whatsapp-official-cloud-api)) | `phone_number_id`, `access_token`, `recipients`, `template`, `mode` |
| `matrix` | A message in a room on any homeserver, HTML formatted, split under the event size limit ([below](#matrix)) | `homeserver`, `access_token`, `room_id` |
| `ntfy` | A phone push: date, story count, top 3 headlines, a link to the page ([below](#phone-push-ntfy-and-pushover)) | `server`, `topic`, `token`, `priority` |
| `pushover` | The same push through Pushover ([below](#phone-push-ntfy-and-pushover)) | `token`, `user`, `device`, `priority` |
| static site | HTML pages plus RSS, Atom and JSON Feed per language ([below](#static-site-and-feeds)) | `site.enabled`, `base_url`, `feed_days` |

**When a run fails** you get a short alert instead of silence: Telegram, Slack, Discord, Teams,
Google Chat, Matrix, ntfy and Pushover channels that are enabled receive the error (the push channels at a
higher priority) and the path of the run report (Telegram only at `chat_id`, never bot
subscribers), and each webhook
receives a `run.failed` event (drop it from its `events` to opt out). Email (your subscribers)
and WhatsApp never get alerts unless you set `"alerts": true` on them (for WhatsApp, see the
24-hour caveat [below](#whatsapp-official-cloud-api)); set `"alerts": false` to silence a
channel. A run also counts as failed when the AI provider
answers none of the scoring or writing calls (expired sign-in, no credit), so you never get an
empty briefing.

### Test a channel without an account

`herald notify preview` prints the exact requests each enabled channel would send (method, URL,
headers and body, or the email for SMTP) without touching the network. Every channel runs its
normal code against a recording fake that answers like the vendor; any other connection attempt
is refused. Tokens, signatures and webhook URLs are redacted, and phone numbers, chat ids and
email addresses are masked, so the output is safe to paste in an issue.

```bash
# the latest stored briefing, every enabled channel
uv run herald notify preview
# a bundled sample briefing (and sample subscribers), one channel even if it is disabled
WHATSAPP_TOKEN=dummy WHATSAPP_PHONE_NUMBER_ID=123 \
  uv run herald --config config.example.json notify preview --sample --channel whatsapp
# the failed-run alert instead of the briefing
uv run herald notify preview --sample --alert
```

Credentials only need to be set, not valid, so you can check what WhatsApp or any other channel
would send before you open a vendor account. Without `--sample` it reads
`data/briefings/<date>.<lang>.md` (`--date`, default the latest), the stories of that day's run
and a read-only copy of your subscribers; nothing is written. `--sample` ignores `--date`.

`herald notify send` takes the same options and delivers for real, printing only the outcome of
each delivery (exit code 1 when one fails). With `--sample` it sends the sample briefing but never
sample subscribers: recipients come from your store, so use a throwaway `--data-dir` for a test.
The per-channel steps for a release are in [`docs/release-checklist.md`](docs/release-checklist.md).

### Telegram in five minutes

1. In Telegram, message **@BotFather**, send `/newbot` and pick a name. It replies with a token
   like `123456:ABC...`.
2. Open your new bot and send it any message, so it is allowed to write to you.
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser and copy the number in
   `"chat":{"id": ...}`.
4. Add both values to `.env`:
   ```
   TELEGRAM_BOT_TOKEN=123456:ABC...
   TELEGRAM_CHAT_ID=12345678
   ```
5. Set `"enabled": true` on the `telegram` block in `config.json`, then run `uv run herald`
   without `--dry-run`, which sends nothing.

### Telegram bot for subscribers

The same bot can take subscribers: anyone who opens it can subscribe, pick categories and ask
for the latest briefing, and each subscriber gets the daily briefing in their language with only
the categories they follow.

1. Set `"subscribers": true` (and `"enabled": true`) on the `telegram` block. `chat_id` becomes
   optional: if set, it still gets the full briefing in its `languages` plus the failure alerts.
   Subscribers get every language in `output.languages`, whichever they chose.
2. Start the bot, which answers commands over long polling (no public URL needed):
   ```bash
   uv run herald bot telegram
   ```
3. Run the daily briefing on the same machine (or Docker volume), since subscribers live in
   `data/subscribers.db`. The GitHub Actions workflow does not keep that file.

| Command | What it does |
|---|---|
| `/start` | Explains what the bot sends and stores, with a confirm button (double opt-in). Only `/start confirm` from the same chat within 24 hours subscribes, so a link cannot skip the explanation |
| `/stop` | Unsubscribe |
| `/today` | The latest briefing, limited to your categories |
| `/categories` | The categories this Herald publishes, marked with the ones you follow |
| `/follow <id>`, `/unfollow <id>` | Change your categories; ids or groups (`br`, `us`, `eu`, `global`, `sports`, `all`). While you follow everything, the first `/follow` narrows to what you pick |
| `/lang pt` or `/lang en` | Language of the briefing and the replies |
| `/privacy`, `/export`, `/delete` | What is stored, a copy of it, and erasure |
| `/help` | The list of commands |

The bot reads only commands sent to it in private chats and replies in the subscriber's
language. If someone blocks the bot, the next delivery marks that chat unsubscribed. As the
operator you can answer data requests with `herald subscribers export|unsubscribe|delete
telegram:<chat_id>`. Consent and retention rules are in [`docs/privacy.md`](docs/privacy.md).

To keep the bot running, use a systemd user unit, `~/.config/systemd/user/herald-bot.service`:

```ini
[Unit]
Description=Herald Telegram bot
After=network-online.target

[Service]
WorkingDirectory=%h/herald
ExecStart=%h/.local/bin/uv run herald bot telegram
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now herald-bot
loginctl enable-linger "$USER"      # keep it running after you log out
journalctl --user -u herald-bot -f  # logs
```

Or with Docker (it shares the `herald-data` volume with the daily run):

```bash
docker compose --profile bot up -d bot
docker compose logs -f bot
```

### WhatsApp (official Cloud API)

Herald talks only to Meta's official WhatsApp Business Cloud API
(`POST https://graph.facebook.com/<version>/<phone_number_id>/messages`). There is no WhatsApp
Web automation and no unofficial library: those break the terms of service and get numbers
banned.

**The 24-hour rule.** A business can send free-form messages only within 24 hours of the
recipient's last message to it (the customer service window). Outside that window, which is
the normal case for a morning briefing, only an **approved template** goes through. So there are
two modes:

- `"mode": "template"` (default): a short template with the date, the story count, the top 3
  headlines and, optionally, a button that opens the briefing's page.
- `"mode": "text"`: the full briefing as plain text, split under the 4096-character limit. Meta
  delivers it only to recipients who wrote to your number in the last 24 hours; everyone else
  gets error 131047 (re-engagement required).

**Set up Meta (once):**

1. Create a Meta Business account and an app of type *Business* at
   [developers.facebook.com](https://developers.facebook.com/), then add the **WhatsApp**
   product. Meta gives you a free **test number** for development. It can send only to
   the numbers you add and verify in *WhatsApp > API Setup*; any other number gets error 131030.
2. Copy the **Phone number ID** from *API Setup*. The temporary access token there expires in
   about a day. For daily runs, create a **System User** in Business Settings, give it the app
   and the WhatsApp account, and generate a token with `whatsapp_business_messaging` and
   `whatsapp_business_management`.
3. In WhatsApp Manager, create a template named `herald_daily` with category *Utility* (Meta may
   reclassify it as *Marketing*, which costs more) and one translation per briefing language:
   *English (US)* (`en_US`) and/or *Portuguese (BR)* (`pt_BR`). The body must have exactly five
   variables, in this order: date, story count, headlines 1 to 3. Suggested text:

   ```
   Your Herald briefing for {{1}} is ready: {{2}} stories.

   1. {{3}}
   2. {{4}}
   3. {{5}}

   Reply STOP to stop receiving it.
   ```

   ```
   Seu Herald de {{1}} está pronto: {{2}} notícias.

   1. {{3}}
   2. {{4}}
   3. {{5}}

   Responda PARAR para não receber mais.
   ```

   Optional link button: if you publish the static site with `site.base_url`, add a *Visit
   website* button with a dynamic URL `<site.base_url>/{{1}}` (example value
   `2026-11-30.en.html`) and set `"url_button": true`. The URL prefix in the template must be
   exactly `site.base_url` without its trailing slash, followed by `/`. Herald sends only the page
   name (`<date>.<lang>.html`) and Meta appends it. `url_button` needs `site.base_url`, and a
   template without that button rejects the extra parameter (error 132000). Review can take up
   to 24 hours.
4. Add the values to `.env` and enable the `whatsapp` block in `config.json`:
   ```
   WHATSAPP_TOKEN=EAAG...
   WHATSAPP_PHONE_NUMBER_ID=106540352242922
   ```
   ```json
   {
     "type": "whatsapp", "enabled": true, "languages": ["pt-BR"],
     "phone_number_id": "${WHATSAPP_PHONE_NUMBER_ID}", "access_token": "${WHATSAPP_TOKEN}",
     "recipients": ["+5511999990000"], "mode": "template", "template": "herald_daily"
   }
   ```

Other keys: `api_version` (Graph API version, default `v27.0`), `template_languages` (Herald
language to Meta code, default `{"pt-BR": "pt_BR", "en": "en_US"}`), `url_button` (default
`false`) and `alert_template` (below). Each recipient gets every language in `languages`, so set
one language per block.

**Alerts.** WhatsApp gets run-failure alerts only with `"alerts": true`. Without more setup the
alert is a free-form text, and Meta rejects it (error 131047) unless the recipient wrote to your
number in the last 24 hours, which is usually not the case. For alerts that always arrive, create
a second *Utility* template, for example `herald_alert` with the text
`Herald failed on {{1}}: {{2}}. Check the run report.`, and set
`"alert_template": "herald_alert"`. Its two variables are the date and the alert text (on one
line, at most 500 characters).

**Recipients and consent.** Write numbers in E.164 (`+` country code, area code, number, as in
`+5511999990000`). Add a number only after that person has explicitly agreed to receive the
briefing on WhatsApp. Keep a record of when and how they agreed. Herald does not yet handle
`STOP` / `PARAR` replies automatically (that comes with the interactive bot). Until then, when
someone opts out, remove their number from `recipients` the same day.

**Errors.** Meta error codes become a readable line in the run report: 131047 (24-hour window
closed), 131026 (undeliverable), 131030 (not on the test number's list), 132001 (template missing
or not approved in that language), 132000/132018 (variables do not match the template), 190
(token expired) and 130429 (rate limit). 429 and 5xx answers, connection failures and Meta's
transient codes (2, 4, 80007, 130429, 131000, 131016, 131056, 133004) are retried at most twice
with backoff, honoring `Retry-After`. A timeout after the request was sent is not retried, so
nobody gets the message twice, and redirects are never followed. Phone numbers are masked in
logs and reports, and the token is never logged.

**Cost.** Meta charges per delivered template message, at a rate that depends on the
recipient's country and the template category (utility is cheaper than marketing). Free-form
replies inside the 24-hour window count as service messages, and each number gets 1,000 free
service messages a month. The test number is free. See
[WhatsApp pricing](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing)
for current rates.

### Matrix

Herald posts to a Matrix room on any homeserver through the client-server API
(`PUT /_matrix/client/v3/rooms/{roomId}/send/m.room.message/{txnId}`). Each message is an
`m.text` event with an HTML `formatted_body` and a plain-text `body`. A long briefing is split at
story boundaries, so each event stays well under Matrix's 64 KiB event limit.

1. Create a user for the bot on your homeserver, log in once, and copy its access token (in
   Element: *Settings > Help & About > Access Token*). A dedicated bot account is better than
   your own, because the token can do anything that account can.
2. Invite the bot to the room and join with it. Copy the **room ID**, which starts with `!`
   (in Element: *Room settings > Advanced*). An alias like `#news:example.org` is not accepted.
3. Add the token to `.env` and enable the `matrix` block in `config.json`:
   ```
   MATRIX_TOKEN=syt_...
   ```
   ```json
   {
     "type": "matrix", "enabled": true, "languages": ["pt-BR"],
     "homeserver": "https://matrix.org", "access_token": "${MATRIX_TOKEN}",
     "room_id": "!abcdefghijklmnop:matrix.org"
   }
   ```

Each event's transaction id comes from the day, language, part and text. A retried request, or a
rerun of the same briefing, is deduplicated by the homeserver instead of posted twice. 429
answers (honoring `Retry-After` or `retry_after_ms`), 5xx answers, timeouts and connection
failures are retried at most twice. Redirects are never followed, and the token is never logged.
The homeserver must use `https://`; plain `http://` is accepted only for localhost and
private-network hosts, so the token never crosses the internet in cleartext. Matrix gets run-failure alerts by default (`"alerts": false` turns them off). Encrypted rooms are
not supported: use a room without end-to-end encryption. To try it against a local homeserver,
see [`docs/matrix.md`](docs/matrix.md).

### Phone push (ntfy and Pushover)

The lightest option: one short push per language when the briefing is ready, such as
"Your Herald for Monday, November 30, 2026 is ready" with the story count and the top 3
headlines. With `site.base_url` set, tapping it opens the day's page.

**ntfy.** Install the ntfy app, subscribe to a topic, and put the same topic in the `ntfy`
block. On the public server (`https://ntfy.sh`, the default) anyone who knows the topic name can
read it, so pick a long, random one and keep it in `.env`. For your own server, set `server`
and, if it requires a login, an access token (`tk_...`) in `NTFY_TOKEN`. Herald posts JSON to
the server root (`topic`, `title`, `message`, `click`, `tags`, `priority`).

```
NTFY_TOPIC=herald-7f3a9c2e1b
NTFY_TOKEN=
```
```json
{
  "type": "ntfy", "enabled": true, "languages": ["pt-BR"],
  "server": "https://ntfy.sh", "topic": "${NTFY_TOPIC}", "token": "${NTFY_TOKEN:-}",
  "priority": 3, "alert_priority": 4
}
```

**Pushover.** Create an application at [pushover.net](https://pushover.net/apps/build) to get
an API token, and copy your user key from the dashboard (both are 30 letters and digits). Herald
posts to `https://api.pushover.net/1/messages.json` with the title, the message (cut at 1024
characters) and, with `site.base_url`, the page link. `device` limits the push to one of your
devices, and `sound` picks a sound.

```
PUSHOVER_TOKEN=azGDORePK8gMaC0QOYAMyEEuzJnyUi
PUSHOVER_USER=uQiRzpo4DXghDmr9QzzfQu27cmVRsG
```
```json
{
  "type": "pushover", "enabled": true, "languages": ["pt-BR"],
  "token": "${PUSHOVER_TOKEN}", "user": "${PUSHOVER_USER}", "priority": 0, "alert_priority": 1
}
```

Both get run-failure alerts by default, at `alert_priority` (ntfy `4`, high; Pushover `1`,
high); `"alerts": false` turns them off. Pushover's emergency priority (`2`) is not used, because
it needs acknowledgment receipts. Connection failures are retried at most twice. For ntfy, so are
429 and 503 answers, honoring `Retry-After`; other 5xx answers are not retried, because the push
may already be out. Pushover retries 5xx answers at least 5 seconds apart, as its API asks; its
429 means the monthly quota is used up, so it is not retried. A timeout after the request was
sent is not retried, so nobody gets the push twice, and redirects are never followed. The ntfy
server must use `https://`; plain `http://` is accepted only for localhost and private-network
hosts. Tokens, keys and the ntfy topic are kept out of logs and reports.

### Microsoft Teams (Workflows webhook)

Herald posts Adaptive Cards to a Teams channel through a Workflows (Power Automate) webhook. The
old Office 365 connector webhooks (`*.webhook.office.com`, MessageCard) were retired by Microsoft
in May 2026; Herald refuses those URLs with a hint to create a Workflows webhook instead.

1. In Teams, open the channel, choose **⋯ > Workflows** and pick the template
   **Post to a channel when a webhook request is received**. Choose the team and channel and
   finish. Teams shows the webhook URL: copy it. Anyone with the URL can post to the channel, so
   treat it as a secret.
2. Add it to `.env` and enable the `teams` block in `config.json`:
   ```
   TEAMS_WEBHOOK_URL=https://...powerplatform.com/.../triggers/manual/paths/invoke?...&sig=...
   ```
   ```json
   { "type": "teams", "enabled": true, "languages": ["pt-BR"], "webhook_url": "${TEAMS_WEBHOOK_URL}" }
   ```

Teams rejects messages over 28 KB, so the briefing usually arrives as a few cards, each holding
whole sections. Cards go out one second apart (`interval_s`), because each webhook call starts a
separate flow run and calls sent together can land out of order. Posts show the Workflows
identity; Teams does not let a webhook pick its own name or icon.

Run-failure alerts are on by default (`"alerts": false` to turn them off). A Workflows call is not
idempotent: Herald retries only connection failures and 429 (honoring `Retry-After`), never 5xx
or timeouts, so a card is never posted twice. Errors show the flow's error code (for example
`WorkflowNotFound` after the flow was deleted), the `sig` in the URL is redacted, and redirects
are never followed.

### Google Chat (space webhook)

Herald posts the briefing to a Google Chat space through the space's incoming webhook, one card
per section. Webhooks need a Google Workspace account whose admin allows them.

1. In Google Chat, open the space, click its name and choose **Apps & integrations > Webhooks >
   Add webhook**. Name it (for example Herald) and save. Copy the URL: it carries a `key` and a
   `token`, and anyone with it can post to the space, so treat it as a secret.
2. Add it to `.env` and enable the `google_chat` block in `config.json`:
   ```
   GOOGLE_CHAT_WEBHOOK_URL=https://chat.googleapis.com/v1/spaces/AAAA.../messages?key=...&token=...
   ```
   ```json
   { "type": "google_chat", "enabled": true, "languages": ["pt-BR"], "webhook_url": "${GOOGLE_CHAT_WEBHOOK_URL}" }
   ```

All messages of a day (every language and a failure alert) go into one thread, keyed
`herald-<date>`. In a space without threads they simply follow each other. Chat caps a message at
32,000 bytes, so a long briefing is split into several messages at section boundaries, sent 1.1
seconds apart (`interval_s`) because Chat accepts one message per second per space.

Run-failure alerts are on by default (`"alerts": false` to turn them off). Herald retries only
connection failures and 429 (up to 3 attempts, honoring `Retry-After`), never 5xx or timeouts,
because the message may already be in the space. Every message also carries a `requestId` that
stays the same across those retries, so Chat can return the message it already created instead
of posting it twice. Errors show Google's status (for example
`UNAUTHENTICATED` for a wrong key or token), the `key` and `token` are redacted, and redirects are
never followed.

### Email subscribers

Email goes only to people who confirmed their subscription:

```bash
uv run herald subscribers add someone@example.com --lang pt-BR --source "site form"
uv run herald subscribers confirm <token>       # usually triggered by the confirmation link
uv run herald subscribers list|export|unsubscribe|delete|prune
```

See [`docs/privacy.md`](docs/privacy.md) for consent, unsubscribe and retention rules.

The email is a responsive HTML page in the Herald look (serif type on paper, one warm accent)
that reads well in Gmail, Outlook and Apple Mail, light or dark, with a plain-text alternative
and a preview line made of the first headlines. The logo is a PNG: set `logo_url`, or publish
the [static site](#static-site-and-feeds) with `site.base_url` and Herald uses the copy it puts
next to the briefings. Without either, the email shows the name as text. Every email carries an
unsubscribe link and `List-Unsubscribe` headers; with an `https://` `unsubscribe_base_url`,
Gmail and Yahoo show a one-click unsubscribe button (RFC 8058).

Two transports send the same message:

| `transport` | Keys | Notes |
|---|---|---|
| `smtp` (default) | `smtp_host`, `smtp_port`, `starttls` or `ssl`, `username`, `password` | Any provider or your own server |
| `resend` | `api_key: "${RESEND_API_KEY}"` | [Resend](https://resend.com) API; retries 429, 5xx and network errors with an idempotency key, so a retry within Resend's 24-hour idempotency window never sends the email twice |

```json
{ "type": "email", "enabled": true, "transport": "resend", "api_key": "${RESEND_API_KEY}",
  "from": "Herald <briefing@news.example.com>",
  "unsubscribe_base_url": "${HERALD_UNSUBSCRIBE_URL}", "privacy_url": "https://example.com/privacy" }
```

**Bounces.** When the server refuses an address for good (an SMTP `5xx` such as "user unknown",
or Resend rejecting the `to` address), Herald marks the subscriber `bounced` and stops mailing
it; the run stays green and says how many bounced. A temporary refusal (`4xx`) is not retried:
that address misses today's email, the delivery is reported as failed and the subscriber stays
active for the next run. Policy and authentication refusals (`5.7.x`, `530`, `535`) blame the
sender, not the address, so they fail the delivery without marking anyone; the same goes for a
run in which nothing was delivered at all. Run reports show only status codes (such as
`SMTP 550 5.1.1`), never the server's reply text or addresses. To bring an address back, add it
again with `--confirmed`.

Before the first send, set up SPF, DKIM and DMARC for the `from` domain and test locally with
Mailpit: [`docs/email.md`](docs/email.md) has the DNS records and a deliverability checklist.

### Webhook for agents

The `webhook` channel POSTs versioned JSON events that any agent platform (or your own service)
can consume. Add one entry per target; each has its own `languages`, `events`, auth and format.

```json
{
  "type": "webhook",
  "enabled": true,
  "name": "agent",
  "languages": ["en"],
  "url": "${HERALD_WEBHOOK_URL}",
  "auth": { "type": "hmac", "secret": "${HERALD_WEBHOOK_SECRET}" },
  "events": ["briefing.published", "run.failed"],
  "format": "full"
}
```

Each delivery (`"format": "full"`, the default) is an envelope:

```json
{
  "spec": "herald.event/v1",
  "id": "evt_3f1c...",
  "type": "briefing.published",
  "created_at": "2026-11-30T09:00:12Z",
  "data": {
    "date": "2026-11-30", "language": "en", "title": "Herald — Monday, November 30, 2026",
    "url": null, "markdown": "# Herald — ...", "story_count": 12,
    "sections": [{ "profile": "markets-br", "name": "Brazil markets", "stories": [
      { "score": 8.5, "headline": "...", "summary": "...", "why_it_matters": "...",
        "sources": [{ "name": "Valor", "url": "https://...", "paywall": true }] }
    ] }]
  }
}
```

- **Events:** `briefing.published` (one per language) and `run.failed` (`date`, `language`,
  `run_id` and the error with secrets redacted). `events` defaults to both.
- **`id`** is the same for the same day, type and language (for `run.failed`: the same run), so
  drop events whose `id` you have already seen. The `X-Herald-Event` and `X-Herald-Event-Id`
  headers carry the type and id in every format.
- **Auth:** `{"type": "hmac", "secret": ...}` adds `X-Herald-Signature: t=<ts>,v1=<hex>`, an
  HMAC-SHA256 of `"<ts>." + body`; `{"type": "standard-webhooks", "secret": "whsec_..."}` signs
  per [Standard Webhooks](https://www.standardwebhooks.com/) (`webhook-id` = the event `id`,
  `webhook-timestamp`, `webhook-signature: v1,<base64>`), which OpenBot and Hermes accept;
  `{"type": "bearer", "token": ...}` sends
  `Authorization: Bearer <token>`; `headers` adds static headers. Values come from `.env` as
  `${VAR}`. If any of them is still an unresolved `${VAR}`, nothing is sent and the run report
  says which variable is missing. A top-level `secret` (older configs) still means HMAC.
- **Format:** `"full"` (the envelope), `"markdown"` or `"text"` (`{id, type, title, markdown}`
  or `{..., text}`), or a `template` for platforms that want their own shape, such as
  `"template": "{\"message\": \"$text\"}"`. Variables: `$date`, `$language`, `$title`,
  `$markdown`, `$text`, `$url`, `$count`, inserted JSON-escaped; any other `$` stays as is
  (write `$date`, not `${date}`, which is read as an environment variable). The result must be
  valid JSON or the delivery fails. `$url` and `data.url` link to the briefing's page when `site.base_url`
  is set.
- **Size cap:** `max_body_bytes` (optional, per target; OpenBot accepts 65536). A larger body is
  sent as `markdown` instead, cut at a section boundary and ending with a link to the full
  briefing when `site.base_url` is set; if even that is too large, nothing is sent and the run
  report says why.
- **Delivery:** `timeout_s` (default 10). Up to 3 retries with exponential backoff (2, 4, 8 s,
  or the receiver's `Retry-After`) on 5xx, 429 and network errors; never on other 4xx.
  Redirects are not followed: a 3xx counts as a failure.
  Failures go to the run report.

The JSON Schema is [`docs/schemas/herald-event-v1.json`](docs/schemas/herald-event-v1.json);
signature checks in Python and Node are in [`docs/webhooks.md`](docs/webhooks.md). To try it
without any agent platform, run the local receiver and point `url` at it:

```bash
uv run herald dev sink --port 8787 --secret "$HERALD_WEBHOOK_SECRET" --out herald-sink
# HERALD_WEBHOOK_URL=http://127.0.0.1:8787/ in .env, then: uv run herald
```

It checks the signature (`--standard-webhooks-secret` for Standard Webhooks, `--token` for
bearer), validates the envelope, prints one line per
event and saves each one as JSON in `--out`.

Step-by-step recipes for agent platforms (OpenBot, Hermes, OpenClaw, Claude Desktop / Claude
Code, n8n) are in [`docs/integrations/README.md`](docs/integrations/README.md).

### Static site and feeds

With `site.enabled`, every briefing is also published to `site.dir` (default `docs/briefings`)
as plain HTML that any static host can serve: one page per day and language
(`2026-11-30.en.html`), its Markdown source (`2026-11-30.en.md`) and an `index.html` archive,
plus the PNG logos the email uses (`email-logo.png`, `email-logo-dark.png`).

Set `site.base_url` to the public URL of that folder and each language also gets three feeds,
one entry per day, with the latest `site.feed_days` briefings (default 30):

| File | Format |
|---|---|
| `<lang>/feed.xml` | RSS 2.0 |
| `<lang>/atom.xml` | Atom 1.0 |
| `<lang>/feed.json` | JSON Feed 1.1 |

```json
"site": {
  "enabled": true,
  "dir": "docs/briefings",
  "base_url": "https://you.github.io/herald/briefings",
  "feed_days": 30
}
```

For example, `https://you.github.io/herald/briefings/en/feed.xml`. Every page links its feeds
from `<head>`, so feed readers find them from the page address. Without `base_url` there are no
feeds, since feeds need absolute links. Pages and feeds are rebuilt from the Markdown sources on
every run; delete a `.md` file and its page goes too. An entry's update time changes only when
its text changes (tracked in `.feed-state.json`), so readers don't see old days as new. The
folder also gets a `.nojekyll`: when it is the root of a GitHub Pages branch deploy, Pages then
serves the files as they are instead of rendering the `.md` files over the `.html` pages (with
a parent folder such as `/docs` as the source, put a `.nojekyll` there). The daily GitHub
Actions workflow commits the folder.

**GitHub Pages.** `.github/workflows/pages.yml` publishes the project site (`site/`), the
brand assets and `docs/briefings` (as `briefings/`) on every push to `main` that touches them
and after each daily run. Turn it on once in Settings → Pages → Source: "GitHub Actions",
then set `base_url` to `https://<user>.github.io/<repo>/briefings`.

## 4. Schedule it

**cron** (on the machine where your keys or CLI login live):

```
0 6 * * 1-5  cd /path/to/herald && PATH=$HOME/.local/bin:/usr/bin:/bin uv run herald >> data/cron.log 2>&1
```

This runs at 06:00 in the server's time zone, Monday to Friday. Cron does not load your shell
profile, so `PATH` must include `uv` (and `claude`/`codex` if you use them). Set
`schedule.skip_non_business_days` to `true` to skip B3 holidays.

**Docker**:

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
Changes per version are in [`CHANGELOG.md`](CHANGELOG.md).

**GitHub Actions**: `.github/workflows/daily.yml` runs at 06:00 BRT on weekdays. To turn it on:
- set the repository variable `HERALD_DAILY=true`;
- add `HERALD_CONFIG_JSON` and your API keys as secrets.

It works with API-key providers only, and never caches subscriber data. You can also start it
by hand.

## Day to day

```
herald [--config config.json] [--data-dir DIR] [--log-level INFO] run [--hours 24] [--profile ID ...] [--dry-run]
herald init [--provider NAME] [--categories ID ...]          # onboarding
herald categories list|set|add|remove [ID ...]               # the categories you follow
herald --hours 6                                             # catch up on the last 6 hours
herald history "Copom" [--days 30] [--profile br-economy]   # search past briefings
herald runs                                                  # recent runs
herald sources add URL [URL...] [--yes] [--file F]           # find the feed, AI fills the entry, confirm
herald sources validate [--only ID] [--status unchecked]     # re-check feeds, update status + report
herald sources report                                        # regenerate docs/sources-report.md
herald sources health [--runs 14] [--apply]                  # flaky vs dead sources; --apply marks dead
herald subscribers add|confirm|unsubscribe|list|export|delete|prune [EMAIL|TOKEN|telegram:CHAT_ID]
herald bot telegram                                          # Telegram bot for subscribers (long polling)
herald notify preview [--channel TYPE] [--date YYYY-MM-DD] [--lang L] [--sample] [--alert]  # what each channel would send, offline
herald notify send [--channel TYPE] [--date YYYY-MM-DD] [--lang L] [--sample] [--alert]     # send it for real (release checks)
herald dev sink [--port 8787] [--secret S | --standard-webhooks-secret S | --token T] [--out DIR]  # local webhook receiver
```

Stories already published are not repeated on later days. `herald --hours 12` is shorthand for
`herald run --hours 12`.

## Adding a source

Sources live in `sources/*.yaml`, grouped by region and topic. The catalog includes:
- Brazilian, US and European outlets (national papers, broadcasters, business and tech press);
- Brazilian regional papers and portals from every macro-region, plus state governments' news
  agencies and state courts (TJs, TCEs), tagged with their `state`;
- Asia-Pacific English-language editions from China, Hong Kong, Japan, India, Korea, Taiwan,
  Southeast Asia and Australia, plus the region's central banks (`sources/apac.yaml`; paywalled
  outlets such as Nikkei Asia, SCMP and AFR are used for headline and lede only);
- Middle East and Africa English-language outlets from the Gulf, Israel, Iran, Turkey, Egypt,
  South Africa, Nigeria and Kenya, fintech and startup press, and the Central Bank of Kenya
  (`sources/mea.yaml`; paywalled outlets such as Haaretz and Al-Monitor are used for headline and
  lede only);
- official data from central banks, statistics offices and regulators;
- Latin American papers of record, economic press, central banks and statistics offices of
  Argentina, Mexico, Chile, Colombia, Peru and Uruguay, plus regional outlets
  (`sources/latam.yaml`);
- sports outlets from the three regions;
- science, health, climate and energy, culture and startup/VC outlets, Brazilian and global
  (`sources/topics.yaml`);
- communities.

Live status for each source is in [`docs/sources-report.md`](docs/sources-report.md).

**The quick way: give Herald the site.**

```bash
uv run herald sources add https://www.nexojornal.com.br https://example.com/feed/
```

For each URL, Herald:
1. finds the feed (the URL itself, the page's RSS autodiscovery, then common paths such as
   `/feed`);
2. checks robots.txt and refuses sources that disallow it or are already in the catalog;
3. reads the latest headlines.

The configured AI provider (`ai.scoring`) then proposes:
- the name and country;
- the `tier`;
- `paywall`;
- the `route` (only category ids that exist, otherwise `auto`);
- the catalog file.

You see the entry and confirm before it is appended. `--yes` skips the question and `--file`
picks the catalog file. Without an AI provider the entry gets defaults from the feed to edit by
hand. A `paywall: true` suggestion carries a note to verify it.

**By hand:** put an entry in the file that fits:

```yaml
- id: my-outlet
  name: My Outlet
  site: https://myoutlet.com.br
  type: rss
  feed_url: https://myoutlet.com.br/feed/   # optional: the validator can discover it from `site`
  status: unchecked
  tier: 2                       # 1 always fetched, 2 capped harder, 3 disabled by default
  paywall: false                # true: headline + lede + metadata only, never the article page
  lang: pt-BR
  state: RS                     # optional: Brazilian UF, for `sources.states`
  route: [br-markets, br-economy]   # fixed profile, list of candidates, or "auto"
```

Then validate it:

```bash
uv run herald sources validate --only my-outlet
```

The validator does three things:
- finds the feed when only `site` is set;
- checks that the feed is alive and recent;
- writes the `status` (`ok`, `no_feed`, `dead`, `scrape_needed`, `blocked`, `unchecked`) and
  updates `docs/sources-report.md`.

Only `ok` and `unchecked` sources within `sources.max_tier` are fetched. Entries marked
`pinned: true` keep a researched status and note unless the source starts working again.

**Follow your state.** Regional and state-level sources carry a `state` tag (a Brazilian UF
such as `RS`). Set `sources.states` in config.json, for example `"states": ["RS", "SC"]`, and
Herald fetches the tagged sources of those states (including tier 3 local portals) and skips
the tagged sources of every other state. Untagged sources are not affected. The default, `[]`,
keeps every state within `max_tier`.

**Sources that stop working.** Some feeds fail now and then (rate limits, timeouts); that is
noise. `herald sources health` reads the outcome of each source in the last runs and sorts them
into healthy, flaky (some errors), silent (never any items) and dead (an error in each of the last
5 runs). The run report names dead sources on a `health` line. `--apply` marks them `dead` in the
catalog, so they stop being fetched; pinned entries are left alone, and `herald sources validate`
brings a source back once it works again.

**Useful RSS options** (under `options:`):
- `feeds`: extra feed URLs for the same source;
- `timezone`: for dates without an offset;
- `allow_undated`: for feeds without item dates.

**Sites without a feed** use `html_list` with CSS selectors:

```yaml
  type: html_list
  options:
    list_url: https://portal.febraban.org.br/
    item: article.fbr-card
    title: .fbr-card__title
    date: time.fbr-card__date
    date_format: '%d/%m/%Y'
```

**Plugin types:**
- Feeds and pages: `rss` (with full-text extraction for non-paywalled sources), `html_list`.
- Communities: `hackernews`, `lobsters`, `reddit` (official OAuth API), `github_trending`,
  `github_releases`, `google_news`, `gdelt`.
- Official data: `bcb_focus`, `bcb_sgs`, `bcb_copom`, `bcb_normativos`, `ibge_releases`,
  `camara`, `senado`, `cvm_filings`, `sec_edgar`, `fred`, `federal_register`, `congress`.

Herald respects robots.txt and rate limits on every redirect hop, and sends a descriptive
User-Agent. It never bypasses paywalls. Sources that refuse automated access are marked `blocked`
and left alone.

### Optional API credentials

| Variable | Unlocks |
|---|---|
| `FRED_API_KEY` | FRED series, plus BLS/BEA release dates in the upcoming section |
| `CONGRESS_API_KEY` | US Congress bills |
| `SEC_USER_AGENT` | SEC 8-K filings (must contain your contact details, as SEC requires) |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | Reddit via the official API |
| `GITHUB_TOKEN` | Higher GitHub API rate limits |

Without them the affected sources are skipped and reported as `skipped`.

## Tuning the content

**Profiles** live in `profiles/*.md`. Each one has:
- YAML front matter: pre-filter keywords, exclusions, a description used for embedding
  similarity, the score threshold and item caps;
- a body with `# Relevant`, `# Ignore`, `# Scoring rubric (0–10)` and `# Output` sections. The
  rubric decides what the model considers important.

Per-profile `threshold` and `max_items` overrides go in `config.json`.

**How many stories, and from which categories.** The briefing size follows the categories you
follow. With `digest.max_items: "auto"` (the default) you get two slots per category, between 20
and 50: 50 with all 34 categories, 20 with five. Set a number instead to fix the size. Slots are
filled in this order:
1. The same story from several outlets, even in different languages, is merged into one entry
   that lists every outlet. The scoring model makes this call once per run.
2. Every category you follow gets `digest.min_per_category` slots (default 1), if it has a story
   above its threshold.
3. The remaining slots go to the highest scores, up to each category's `max_items`.

The shipped profiles are the 34 categories listed in
[Choose your categories](#1-choose-your-categories). To add a category, add a profile file with a
`category:` region (`brazil`, `latam`, `us`, `europe`, `apac`, `mea`, `global`, `topics`). Then add it to `digest.profile_order` and
to a digest group.

**Watchlists** in `config.json` cover B3/US tickers, companies, people and keywords. Matching
items always reach the scorer. Watchlists also decide which companies get CVM material facts and
SEC 8-Ks fetched.

**Upcoming section.** It covers:
- Copom (dates from config, since BCB has no public calendar API);
- Boletim Focus (Mondays, shifted on B3 holidays);
- IBGE releases;
- FOMC;
- BLS/BEA releases;
- manual events such as earnings.

```json
"calendars": {
  "copom_dates": ["2027-01-27", "2027-03-17"],
  "manual": [{"date": "2027-02-05", "country": "BR", "kind": "earnings", "title": "Itaú (ITUB4): 4Q26 results"}]
}
```

**Politics** draws on outlets across the spectrum. Each politics source carries a `spectrum`
label, and every run reports the label mix of candidates and selected stories. Entries report
facts common to the coverage and attribute claims.

**Wire copies** are detected from bylines and collapsed into one story that credits the agency
(Agência Brasil, Estadão Conteúdo, Folhapress, Reuters, AP, Bloomberg, AFP, EFE).

### Configuration reference

`config.json` plus `.env`. Any string can reference environment variables as `${VAR}` or
`${VAR:-default}`, so secrets stay out of `config.json`. The full schema with defaults is in
`src/herald/config.py`.

| Section | Controls |
|---|---|
| `window_hours`, `timezone`, `schedule` | Time window, local time, skipping B3/NYSE holidays |
| `sources` | Catalog files, `max_tier`, enable/disable lists, `states` to follow, per-tier caps, rate limits |
| `profiles` | The categories you follow (`enabled`, managed by `herald init` / `herald categories`); per-category `threshold`/`max_items` overrides |
| `watchlists` | Tickers, companies, people, keywords; CVM/SEC filings |
| `prefilter`, `embeddings`, `cluster`, `routing` | The cheap relevance stage and clustering |
| `ai.scoring`, `ai.enrichment`, `ai.pricing` | Providers, models, price table for the cost report |
| `digest` | Briefing size (`max_items`, `"auto"` by default), per-category floor (`min_per_category`), section order, Brazil/Latin America/US/Europe/Asia-Pacific/Middle East and Africa/global/topics/sports groups (optional caps), diversity |
| `output` | Languages (`["pt-BR", "en"]`) and the primary language |
| `history` | Repeat-suppression window and retention |
| `calendars` | Upcoming-section providers, Copom dates, manual events |
| `site` | Static HTML site and feeds; `base_url` (its public URL) turns on the feeds and links webhook events, the WhatsApp button and the push notifications to each page; `feed_days` |
| `notifiers` | Delivery channels |

## MCP server

`herald-mcp` lets chat bots and agents use Herald. It works with OpenBot, OpenClaw, Hermes,
Claude Desktop, Claude Code and n8n; each has a recipe in
[`docs/integrations/README.md`](docs/integrations/README.md).

**Tools for bots:**

| Tool | What it does |
|---|---|
| `herald_briefing(date?, language?, category?)` | The latest briefing, or one day's; whole or one category |
| `herald_history_search(query, days?)` | Search stories already published |
| `herald_categories()` | Every category and whether you follow it |
| `herald_follow(categories)` / `herald_unfollow(categories)` | Change what you follow (ids or groups such as `br`, `sports`) |

**Tools for agents** that drive a run step by step: `herald_fetch`, `herald_prefilter`,
`herald_cluster`, `herald_score`, `herald_select`, `herald_enrich`, `herald_render`, `herald_run`,
`herald_get_run` and `herald_list_runs`.

**Two transports:**
- stdio (default), for a bot on the same machine: the bot starts `herald-mcp` itself;
- HTTP, for a bot elsewhere: `herald-mcp --http [--host 127.0.0.1] [--port 8765]` serves
  `http://HOST:PORT/mcp`. It refuses to start without `HERALD_MCP_TOKEN` (16+ characters, in
  `.env`), and every request must send `Authorization: Bearer <token>`. Keep it on `127.0.0.1`
  behind a reverse proxy with TLS if the bot is on another machine.

**OpenClaw:**

```bash
# same machine (stdio)
openclaw mcp set herald '{"command":"/path/to/herald/.venv/bin/herald-mcp",
  "env":{"HERALD_CONFIG":"/path/to/herald/config.json"}}'
# remote (HTTP); HERALD_MCP_TOKEN must be set in OpenClaw's environment
openclaw mcp set herald '{"url":"https://herald.example.com/mcp","transport":"streamable-http",
  "headers":{"Authorization":"Bearer ${HERALD_MCP_TOKEN}"}}'
openclaw mcp doctor herald --probe
```

**Hermes** (`~/.hermes/config.yaml`, then `/reload mcp`):

```yaml
mcp_servers:
  herald:
    command: "/path/to/herald/.venv/bin/herald-mcp"
    env:
      HERALD_CONFIG: "/path/to/herald/config.json"
  # or remote:
  # herald:
  #   url: "https://herald.example.com/mcp"
  #   headers:
  #     Authorization: "Bearer ${HERALD_MCP_TOKEN}"   # token in ~/.hermes/.env
```

**Claude Desktop / Claude Code:**

```json
{ "mcpServers": { "herald": { "command": "/path/to/herald/.venv/bin/herald-mcp",
  "env": { "HERALD_CONFIG": "/path/to/herald/config.json" } } } }
```

To deliver the briefing through a bot at a fixed time, schedule a job in the bot that calls
`herald_briefing` and sends the result to its channel. Herald's own run must finish before that
time.

## Development

Tests run in an isolated container with no network access. They use recorded fixtures only:

```bash
docker build --target test -t herald:test .
docker run --rm --network none herald:test            # ruff check + ruff format --check + pytest
```

Locally, the same checks are:

```bash
uv sync
uv run pytest -q
uv run ruff check src tests && uv run ruff format src tests
```

**End-to-end tests (local).** `scripts/e2e-local.sh <channel|all>` starts local stand-ins from
`docker-compose.e2e.yml` (Mailpit, a Conduit Matrix homeserver, a self-hosted ntfy server and
`herald dev sink` with HMAC and Standard Webhooks secrets). For each channel (`email`, `matrix`,
`ntfy`, `webhook-hmac`, `webhook-standard-webhooks`) it runs `herald notify send --sample` with
only that notifier enabled, checks the delivery through the stand-in's API and prints PASS or
FAIL. It needs Docker, `curl` and `openssl`, binds to 127.0.0.1 only, cleans up after itself and never runs
in CI. Channels that need real accounts are listed in
[`docs/release-checklist.md`](docs/release-checklist.md).

**New source type:** subclass `herald.sources.base.Source`, set `type`, implement
`async fetch(since) -> list[Item]`, decorate it with `@register` and add a fixture-based test.

**New notifier:** subclass `herald.notify.Notifier` and implement `async send(briefing)`.

**New AI provider:** implement `complete()` (see `herald.ai.base.LLM`) and register it in
`make_llm`.

## License

MIT © Felipe Bossolani
