# Herald

**Your morning herald.** An open-source, AI-curated daily briefing that is Brazil-first,
with full US and global coverage: tech, AI, fintech, payments, crypto, financial markets,
economy, politics and regulation. Output in Brazilian Portuguese and English.

Herald reads a few hundred sources (news sites, newsletters, official data from BCB, IBGE, CVM,
SEC, the Fed and others), throws away most of it without spending a token, asks a cheap model to
score what is left, merges the same story told by many outlets, and has a strong model write
short factual entries in both languages. A typical full-catalog run costs well under US$ 1.

```
fetch → normalize → drop already published → pre-filter (no LLM) → cluster → score (cheap model)
      → select (thresholds, caps, diversity) → enrich (strong model, pt-BR + en in one call)
      → render Markdown → deliver (Telegram, email, Slack, Discord, webhook, static site)
```

Design details: [`docs/architecture.md`](docs/architecture.md). Source status:
[`docs/sources-report.md`](docs/sources-report.md). Privacy/LGPD: [`docs/privacy.md`](docs/privacy.md).

## Quick start

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/felipebossolani/herald && cd herald
uv sync --extra embed            # 'embed' adds local multilingual embeddings (fastembed)
cp config.example.json config.json
cp .env.example .env             # add ANTHROPIC_API_KEY (or another provider) and channel tokens

uv run herald --dry-run          # writes data/briefings/<date>.pt-BR.md and .en.md, sends nothing
uv run herald                    # full run: delivers to enabled notifiers, records history
```

Zero-cost smoke test (no API keys): set `ai.scoring.provider` and `ai.enrichment.provider` to
`"none"` in `config.json`. Pre-filter relevance becomes the score and entries use the feed text.

## CLI

```
herald [--config config.json] [--data-dir DIR] [--log-level INFO] run [--hours 24] [--profile ID ...] [--dry-run]
herald history "Copom" [--days 30] [--profile br-economy]   # search past briefings
herald runs                                                  # recent runs
herald sources validate [--only ID] [--status unchecked]     # resolve feeds, write status + report
herald sources report                                        # regenerate docs/sources-report.md
herald subscribers add|confirm|unsubscribe|list|export|delete|prune [EMAIL|TOKEN]
```

`herald --hours 12` is shorthand for `herald run --hours 12`.

Each run prints a report and saves it under `data/reports/`:

```
Herald run 20261130T090002-1a2b3c  window=24h  status=ok  (America/Sao_Paulo)
funnel  fetched 4,112 → normalized 4,020 → unseen 3,870 → prefiltered 392 → clusters 268 → scored 268 → selected 30 → enriched 30
sources 3 skipped · 21 empty · 4 error · 262 ok
ai      scoring    claude-haiku-5-5        12 calls    71,204 in (48,000 cached) / 11,890 out  $0.0127
ai      enrichment claude-opus-5-5         30 calls   118,330 in (0 cached) / 24,770 out  $0.9687
total   $0.9814
```

(Illustrative numbers. Costs come from the `ai.pricing` table you maintain in the config.)

## Configuration

`config.json` plus `.env`. Any string can reference environment variables as `${VAR}` or
`${VAR:-default}`; secrets stay in `.env` or your secret manager. The full schema with defaults
is in `src/herald/config.py`; `config.example.json` is a working starting point.

| Section | What it controls |
|---|---|
| `window_hours`, `timezone`, `schedule` | Time window, local time, optional skip on B3/NYSE holidays |
| `sources` | Catalog files, `max_tier` (tier 3 is off by default), enable/disable lists, per-tier caps, rate limits |
| `profiles` | Which profiles run; per-profile `threshold`/`max_items` overrides |
| `watchlists` | B3/US tickers, companies, people, keywords. Matches always reach the scorer; CVM material facts and SEC 8-Ks are fetched for these companies |
| `prefilter`, `embeddings`, `cluster`, `routing` | Cheap relevance stage and clustering |
| `ai.scoring`, `ai.enrichment`, `ai.pricing` | Providers and models for each stage; price table for the cost report |
| `digest` | Global cap, profile order, groups (Brazil/US/global) with caps, diversity threshold |
| `output` | Languages (`["pt-BR", "en"]`), primary language |
| `history` | Repeat suppression window and retention |
| `calendars` | Upcoming-events providers, Copom dates, manual events (earnings) |
| `site` | Static Markdown site under `docs/briefings` for GitHub Pages (off by default) |
| `notifiers` | Telegram, email, Slack, Discord, webhook; each with its own `languages` |

### AI providers

Scoring and enrichment are configured separately, so a cheap model can score and a strong one
can write. `config.example.json` takes the provider from `HERALD_AI_PROVIDER` (both stages) and
the models from `HERALD_SCORING_MODEL` / `HERALD_ENRICH_MODEL`; an empty model means the
provider default. Without an `api_key` in the block, the provider's environment variable is used.

| `provider` | Auth | Default models (scoring / enrichment) | Notes |
|---|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY` | `claude-haiku-5-5` / `claude-opus-5-5` | System prompt cache-marked; `effort` sets reasoning depth |
| `openai` | `OPENAI_API_KEY` | set explicitly | Chat Completions; `base_url` for any compatible server |
| `openrouter` | `OPENROUTER_API_KEY` | set explicitly (e.g. `anthropic/...`, `openai/...` from the OpenRouter catalog) | OpenAI-compatible gateway |
| `opencode` | `OPENCODE_API_KEY` | set explicitly (from the Go plan model list) | OpenCode Go subscription; set `base_url` to `https://opencode.ai/zen/v1` for pay-as-you-go Zen |
| `gemini` | `GEMINI_API_KEY` | set explicitly | `google-genai` |
| `ollama` | none | set explicitly | Local OpenAI-compatible endpoint (`http://localhost:11434/v1`) |
| `claude-code` | your `claude` login | `haiku` / `opus` | Runs the installed Claude Code CLI (`claude -p`) |
| `codex` | your `codex` login | account default | Runs the installed Codex CLI (`codex exec`) |
| `none` | | | No LLM (dry runs, tests) |

```bash
HERALD_AI_PROVIDER=openrouter HERALD_SCORING_MODEL=<cheap model> HERALD_ENRICH_MODEL=<strong model> uv run herald --dry-run
HERALD_AI_PROVIDER=claude-code uv run herald --dry-run
```

**Subscription CLIs (`claude-code`, `codex`).** Herald runs the unmodified CLI you installed and
signed in to, as a subprocess, and reads its JSON output. It never touches the CLI's credentials.
Each call starts in an empty temporary directory with every tool disabled (no shell, files, web,
MCP servers, plugins or hooks), so text from a feed cannot make the agent do anything. Usage
counts against your own plan's limits, and the cost report shows `$0.0000`. This is for a
personal deployment: Anthropic's terms reserve subscription logins for individual use of their
own apps, so a briefing you send to other people should use an API key. `claude-code` removes
`ANTHROPIC_API_KEY` from the child environment so the subscription, not the key, is used. Codex
adds roughly 15k tokens of its own instructions to every call (mostly cached). Each call takes a
few seconds to start, so keep `concurrency` low. Both work best with `batch_size` at the default.

### Sources

Sources live in `sources/*.yaml`, one entry per source:

```yaml
- id: infomoney
  name: InfoMoney
  site: https://www.infomoney.com.br
  type: rss                     # plugin
  feed_url: https://www.infomoney.com.br/feed/
  status: ok                    # ok | no_feed | dead | scrape_needed | blocked | unchecked
  tier: 1                       # 1 always fetched, 2 capped harder, 3 disabled by default
  paywall: false                # true: headline + lede + metadata only, never the article page
  lang: pt-BR
  route: [br-markets, br-economy]   # fixed profile, list of candidates, or "auto"
```

Plugin types: `rss` (with full-text extraction for non-paywalled sources), `hackernews`,
`lobsters`, `reddit` (official OAuth API), `github_trending`, `github_releases`, `google_news`,
`gdelt`, `html_list` (CSS selectors for official sites without feeds), and official APIs:
`bcb_focus`, `bcb_sgs`, `bcb_copom`, `bcb_normativos`, `ibge_releases`, `camara`, `senado`,
`cvm_filings`, `sec_edgar`, `fred`, `federal_register`, `congress`.

Herald respects robots.txt and rate limits and identifies itself with a descriptive User-Agent.
Sources that refuse automated access are marked `blocked` and left alone. Two seed sources hit
this: Google News (robots.txt disallows `/rss`, and the feed terms restrict use to personal
readers) and Lobsters. Reddit is used only through its official API with your own app
credentials.

Run `herald sources validate` to re-check the catalog; it rewrites statuses and
`docs/sources-report.md`. No entry is dropped silently. Entries marked `pinned: true` keep a
status and note from manual research (e.g. "paywalled per-request feed") unless the source
starts working again.

Useful RSS options: `feeds` (extra feed URLs for the same source, e.g. two section feeds),
`timezone` (for feeds whose dates have no offset), `allow_undated` (feeds without item dates).

### Profiles

A profile is a Markdown file in `profiles/` with YAML front matter (pre-filter keywords,
exclusions, description used for embedding similarity, threshold, caps) and a body with
`# Relevant`, `# Ignore`, `# Scoring rubric (0–10)` and `# Output` sections. The output must
match `profiles/_schema.json` (headline, summary, why it matters); sources are added by code from
the story cluster, never invented by the model.

Shipped profiles: `br-markets`, `br-economy`, `br-politics`, `br-regulatory`, `br-fintech`,
`br-tech-startups`, `us-markets`, `us-economy-fed`, `us-politics`, `us-regulatory`,
`global-tech-ai`, `global-fintech-crypto`, `global-macro`.

Politics profiles draw from outlets across the spectrum. Each politics source carries an editorial
`spectrum` label, and every run reports the label mix of candidates and selected stories. Entries
report facts common to the coverage and attribute claims.

### Brazil and US specifics

- **Wire copies** (Agência Brasil, Estadão Conteúdo, Folhapress, Reuters, AP, Bloomberg, AFP, EFE)
  are detected from bylines and credit lines and collapsed into one story that credits the agency.
- **Upcoming section**: Copom (dates from config, since BCB has no public calendar API), Boletim
  Focus (Mondays, shifted on B3 holidays), IBGE releases (IPCA, PIB, PNAD...), FOMC, BLS/BEA
  releases (via FRED release dates, `FRED_API_KEY`), and manual events such as earnings:

  ```json
  "calendars": {
    "copom_dates": ["2027-01-27", "2027-03-17"],
    "manual": [{"date": "2027-02-05", "country": "BR", "kind": "earnings", "title": "Itaú (ITUB4): 4Q26 results"}]
  }
  ```

- **Watchlists** drive CVM material facts and SEC 8-K filings (`SEC_USER_AGENT` must contain
  your contact details, as SEC requires).
- **Time zone** America/Sao_Paulo; `schedule.skip_non_business_days` skips B3 holidays.

## Delivery

| Notifier | Config keys |
|---|---|
| `telegram` | `bot_token`, `chat_id`; HTML formatting, split at story boundaries |
| `email` | `smtp_host`, `smtp_port`, `starttls`/`ssl`, `username`, `password`, `from`, `unsubscribe_base_url`, `privacy_url` |
| `slack` | `webhook_url` (incoming webhook) |
| `discord` | `webhook_url`; link embeds suppressed |
| `webhook` | `url`, optional `secret` (HMAC-SHA256 in `X-Herald-Signature: t=<ts>,v1=<hex>` over `"<ts>.<body>"`) |

Email goes only to subscribers who confirmed their opt-in. See [`docs/privacy.md`](docs/privacy.md).

## MCP server

`herald-mcp` (stdio) exposes each pipeline stage and the history search, so an agent can run a
stage, inspect it, change a threshold and continue:

`herald_fetch`, `herald_prefilter`, `herald_cluster`, `herald_score`, `herald_select`,
`herald_enrich`, `herald_render`, `herald_run`, `herald_get_run`, `herald_list_runs`,
`herald_history_search`.

```json
{ "mcpServers": { "herald": { "command": "uv", "args": ["--directory", "/path/to/herald", "run", "herald-mcp"],
  "env": { "HERALD_CONFIG": "/path/to/herald/config.json" } } } }
```

## Docker and scheduling

```bash
docker compose build
docker compose run --rm herald            # one run; schedule with cron/systemd
docker compose run --rm herald run --dry-run --hours 12
```

`config.json` is mounted read-only; history, briefings and the embedding model live in the
`herald-data` volume.

GitHub Actions: `.github/workflows/daily.yml` runs at 06:00 BRT on weekdays once you set the
repository variable `HERALD_DAILY=true` and add `HERALD_CONFIG_JSON` plus API keys as secrets.
It can also be triggered by hand. `ci.yml` runs lint and tests (no network).

## Development

```bash
uv sync
uv run pytest -q           # recorded fixtures only; no live network
uv run ruff check src tests && uv run ruff format src tests
```

New source type: subclass `herald.sources.base.Source`, set `type`, implement
`async fetch(since) -> list[Item]`, decorate with `@register`, add a fixture-based test.
New notifier: subclass `herald.notify.Notifier`, implement `async send(briefing)`.

## License

MIT © Felipe Bossolani
