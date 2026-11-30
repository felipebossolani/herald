<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/lockup-dark.svg">
    <img src="docs/brand/lockup.svg" alt="Herald" width="300">
  </picture>
</p>

**Your morning herald.** An open-source daily briefing curated by AI. Brazil-first, with full US,
European and global coverage of tech, AI, fintech, payments, crypto, markets, economy, politics,
regulation and sports. You pick the categories you follow. Every edition comes in Brazilian
Portuguese and English.

🇧🇷 [Leia em português](README.pt-BR.md)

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
       fetch ~470 sources → normalize → drop already published → pre-filter (no LLM)
       → cluster → score (cheap model) → select (thresholds, caps, diversity)
       → write (strong model, pt-BR + en in one call) → render Markdown
       → deliver (Telegram, email, Slack, Discord, webhook, static site) → record history → exit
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

A category is a topic in a region, for example "Brazil Markets" or "Europe Politics". Each one is a
profile in `profiles/` with its own relevance rules and scoring rubric. There are 20:

| Region | Categories |
|---|---|
| Brazil | `br-markets`, `br-economy`, `br-politics`, `br-regulatory`, `br-fintech`, `br-tech-startups`, `br-sports` |
| United States | `us-markets`, `us-economy-fed`, `us-politics`, `us-regulatory`, `us-sports` |
| Europe | `eu-markets`, `eu-economy`, `eu-politics`, `eu-regulatory`, `eu-sports` |
| Global | `global-tech-ai`, `global-fintech-crypto`, `global-macro` |

Change them at any time:

```bash
herald categories list                  # all categories, [x] = followed (--lang en for English names)
herald categories add sports            # add the three sports categories
herald categories remove us-sports
herald categories set br eu-politics    # replace the whole selection
```

Wherever a category id is accepted, you can also use:
- the number shown by `list`;
- a region: `br`, `us`, `eu`, `global`;
- `sports` (the three sports categories);
- `all`.

Sources whose categories you don't follow are not fetched at all, so a smaller selection also
means a faster run. The example config follows the 13 business and politics categories, with no
Europe or sports.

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
| `telegram` | A message from your own bot, split at story boundaries | `bot_token`, `chat_id` |
| `email` | A daily email to confirmed subscribers (double opt-in, LGPD) | `smtp_host`, `smtp_port`, `starttls`/`ssl`, `username`, `password`, `from`, `unsubscribe_base_url`, `privacy_url` |
| `slack` | A post in a channel | `webhook_url` (incoming webhook) |
| `discord` | A post in a channel; link previews suppressed | `webhook_url` |
| `webhook` | Versioned JSON events for any agent platform or your own service ([below](#webhook-for-agents)) | `url`, `auth`, `headers`, `events`, `format`/`template` |
| static site | Markdown pages under `docs/briefings` for GitHub Pages | `site.enabled` |

**When a run fails** you get a short alert instead of silence: Telegram, Slack and Discord
channels that are enabled receive the error and the path of the run report, and each webhook
receives a `run.failed` event (drop it from its `events` to opt out). Email (your subscribers)
never gets alerts unless you set `"alerts": true` on it; set `"alerts": false` to silence a
channel. A run also counts as failed when the AI provider
answers none of the scoring or writing calls (expired sign-in, no credit), so you never get an
empty briefing.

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

### Email subscribers

Email goes only to people who confirmed their subscription:

```bash
uv run herald subscribers add someone@example.com --lang pt-BR --source "site form"
uv run herald subscribers confirm <token>       # usually triggered by the confirmation link
uv run herald subscribers list|export|unsubscribe|delete|prune
```

See [`docs/privacy.md`](docs/privacy.md) for consent, unsubscribe and retention rules.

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
  HMAC-SHA256 of `"<ts>." + body`; `{"type": "bearer", "token": ...}` sends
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

It checks the signature (or `--token` for bearer), validates the envelope, prints one line per
event and saves each one as JSON in `--out`.

Step-by-step recipes for agent platforms (OpenBot, Hermes, OpenClaw, Claude Desktop / Claude
Code, n8n) are in [`docs/integrations/README.md`](docs/integrations/README.md).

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
herald subscribers add|confirm|unsubscribe|list|export|delete|prune [EMAIL|TOKEN]
herald dev sink [--port 8787] [--secret S | --token T] [--out DIR]  # local webhook receiver
```

Stories already published are not repeated on later days. `herald --hours 12` is shorthand for
`herald run --hours 12`.

## Adding a source

Sources live in `sources/*.yaml`, grouped by region and topic. The catalog includes:
- Brazilian, US and European outlets (national papers, broadcasters, business and tech press);
- official data from central banks, statistics offices and regulators;
- sports outlets from the three regions;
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
and 50: 40 with all 20 categories, 20 with five. Set a number instead to fix the size. Slots are
filled in this order:
1. The same story from several outlets, even in different languages, is merged into one entry
   that lists every outlet. The scoring model makes this call once per run.
2. Every category you follow gets `digest.min_per_category` slots (default 1), if it has a story
   above its threshold.
3. The remaining slots go to the highest scores, up to each category's `max_items`.

The shipped profiles are the 20 categories listed in
[Choose your categories](#1-choose-your-categories). To add a category, add a profile file with a
`category:` region (`brazil`, `us`, `europe`, `global`). Then add it to `digest.profile_order` and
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
| `sources` | Catalog files, `max_tier`, enable/disable lists, per-tier caps, rate limits |
| `profiles` | The categories you follow (`enabled`, managed by `herald init` / `herald categories`); per-category `threshold`/`max_items` overrides |
| `watchlists` | Tickers, companies, people, keywords; CVM/SEC filings |
| `prefilter`, `embeddings`, `cluster`, `routing` | The cheap relevance stage and clustering |
| `ai.scoring`, `ai.enrichment`, `ai.pricing` | Providers, models, price table for the cost report |
| `digest` | Briefing size (`max_items`, `"auto"` by default), per-category floor (`min_per_category`), section order, Brazil/US/Europe/global/sports groups (optional caps), diversity |
| `output` | Languages (`["pt-BR", "en"]`) and the primary language |
| `history` | Repeat-suppression window and retention |
| `calendars` | Upcoming-section providers, Copom dates, manual events |
| `site` | Static Markdown site for GitHub Pages; `base_url` (its public URL) links webhook events to each page |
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

**New source type:** subclass `herald.sources.base.Source`, set `type`, implement
`async fetch(since) -> list[Item]`, decorate it with `@register` and add a fixture-based test.

**New notifier:** subclass `herald.notify.Notifier` and implement `async send(briefing)`.

**New AI provider:** implement `complete()` (see `herald.ai.base.LLM`) and register it in
`make_llm`.

## License

MIT © Felipe Bossolani
