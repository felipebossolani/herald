# Changelog

All notable changes to Herald. The format follows [Keep a Changelog](https://keepachangelog.com/)
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased] - planned as 0.1.0-beta

First public beta: a daily, AI-curated briefing in Brazilian Portuguese and English, run as a
job on your own machine.

### Pipeline
- Fetch → normalize → drop already published → pre-filter (keywords, multilingual embeddings,
  source tier) → cluster → score (cheap model) → merge same-story duplicates → select → write
  (strong model, both languages in one call) → render → deliver → record.
- Same-story merge across outlets and languages with one scoring-model call per run.
- Briefing size follows the categories you follow (`digest.max_items: "auto"`, 2 per category,
  20–50); every category with an eligible story gets at least one slot.
- Items with no concrete fact (question headlines, newsletter teasers) are capped at score 3.
- Paywalled sources contribute headline, lede and metadata only; robots.txt is checked on
  every redirect hop; descriptive User-Agent and per-host rate limits.

### Sources and categories
- About 1,090 catalogued sources (Brazil, Latin America, US, Europe, Asia-Pacific, Middle East and
  Africa, global, topics, sports), about 690 fetched with every category on. Plugins: RSS, Hacker News, Google News, Reddit, Lobsters, GitHub,
  GDELT, HTML lists, gov.br, official data and economic calendars.
- Brazilian regional coverage (`sources/br-regional.yaml`): 60 verified regional papers, portals,
  state government news agencies, state courts (TJs) and audit courts (TCEs) across all five
  macro-regions. Regional and state-level entries carry a `state` tag (UF), and
  `sources.states` follows only the states you choose.
- Latin America coverage (`sources/latam.yaml`, region `latam`): `latam-economy`,
  `latam-politics` and `latam-tech`, with 61 verified papers of record, economic press and
  regional outlets from Argentina, Mexico, Chile, Colombia, Peru and Uruguay, plus the BanRep and
  Andina feeds; central banks and statistics offices without a feed are catalogued with their
  status. Politics sources carry a `spectrum` label. Paywalled outlets (La Nación, Clarín, La
  Tercera, Diario Financiero, El Tiempo, El Comercio, Gestión, El Observador) give headline and
  lede only; scoring weighs the link to Brazil (trade, Mercosur, commodities, central banks,
  elections). Select them with `latam`.
- Asia-Pacific coverage (`sources/apac.yaml`, region `apac`): `apac-economy`, `apac-tech` and
  `apac-politics`, with 69 verified English-language editions from China, Hong Kong, Japan, India,
  Korea, Taiwan, Southeast Asia and Australia plus the RBA, RBI, BoJ and HKMA feeds. Paywalled
  outlets (Nikkei Asia, SCMP, AFR, DigiTimes) give headline and lede only; scoring weighs the
  link to Brazil (commodity demand, trade, BRICS). Select them with `apac`.
- Middle East and Africa coverage (`sources/mea.yaml`, region `mea`): `mea-geopolitics`,
  `mea-economy` (energy, sovereign funds, markets) and `mea-fintech` (Nigeria, Kenya, South
  Africa, Egypt, the Gulf), with 52 verified English-language outlets plus the Central Bank of
  Kenya feed. Paywalled outlets (Haaretz, Al-Monitor, News24, The Africa Report) give headline
  and lede only; scoring weighs the link to Brazil (oil, fertilisers, BRICS, Pix). Select them
  with `mea`.
- 34 categories (profiles) in seven regions plus topics and sports; chosen in `herald init` and
  changed with `herald categories`.
- Topic categories followed across regions, with Brazilian and global sources
  (`sources/topics.yaml`): `science`, `health`, `climate-energy`, `culture` and `startups-vc`.
  Each has its own scoring rubric (science and health discount press-release hype and flag
  single unreplicated studies) and sits in the `topics` digest group; select them all with
  `topics`.
- `herald sources add <url>`: finds the feed, checks robots.txt and duplicates, and lets the AI
  propose the catalog entry for you to confirm.
- `herald sources validate` / `report` / `health`: live status, a Markdown report, and flaky vs
  dead sources across runs (`--apply` marks dead ones).

### AI providers
- Anthropic, OpenAI, OpenRouter, OpenCode, Gemini, Ollama, or none.
- Subscription CLIs: `claude-code` and `codex` run the unmodified CLI as a subprocess with
  every tool disabled. Opt-in `use_oauth_token_env` for unattended runs with
  `claude setup-token`.

### Delivery and integrations
- Telegram, email (double opt-in, LGPD export and erasure), Slack, Discord, generic agent
  webhook, static site with RSS 2.0, Atom 1.0 and JSON Feed 1.1 per language.
- Email: branded, table-based HTML template (inline styles, dark mode, preheader, PNG or text
  logo, plain-text alternative), `transport: "resend"` next to SMTP with idempotent retries,
  one-click `List-Unsubscribe-Post` only over HTTPS, and bounce handling (permanent refusals
  mark the subscriber `bounced`). SPF/DKIM/DMARC and deliverability guide in `docs/email.md`.
- Generic agent webhook: versioned `herald.event/v1` envelope (JSON Schema in
  `docs/schemas/herald-event-v1.json`) with `briefing.published` and `run.failed` events and a
  stable `id` for dedupe; per-target `events`, HMAC / bearer / static-header auth, `format`
  (`full`, `markdown`, `text`) or a JSON `template`; timeout and up to 3 retries with backoff on
  5xx/429/network errors. `herald dev sink` is a local receiver for end-to-end tests.
- Webhook `auth.type: "standard-webhooks"`: `webhook-id` / `webhook-timestamp` /
  `webhook-signature` per the Standard Webhooks spec with a `whsec_` secret, so OpenBot webhook
  routines and Hermes routes accept Herald's events (push recipes in `docs/integrations/`).
  Optional `max_body_bytes` per target: an oversized body falls back to `markdown` cut at a
  section boundary with a link to the full briefing, or is not sent.
  `herald dev sink --standard-webhooks-secret` verifies it.
- Interactive Telegram bot (`herald bot telegram`, long polling): anyone can subscribe from the
  chat with double opt-in (`/start`), follow and unfollow categories, ask for `/today`, switch
  `/lang`, and see, export or erase their data (`/privacy`, `/export`, `/delete`). With
  `"subscribers": true` the telegram notifier sends each subscriber the briefing limited to the
  categories they follow; operator alerts still go to `chat_id` only.
- Matrix delivery on any homeserver (client-server API): `m.text` events with an HTML
  `formatted_body`, split under the event size limit, with a transaction id per day, language
  and part so retries never post twice; retries on 429 (`Retry-After` / `retry_after_ms`), 5xx
  and network errors. Gets run-failure alerts by default.
- Phone push through ntfy (ntfy.sh or self-hosted, optional access token) and Pushover: date,
  story count, top 3 headlines and a link to the day's page when `site.base_url` is set.
  Run-failure alerts by default, at a higher priority.
- Microsoft Teams (`teams`): Adaptive Cards (1.4) posted through a Workflows webhook, whole
  sections per card under the 28 KB limit, paced one second apart; only connect errors and 429
  are retried (Workflows calls are not idempotent). Retired Office 365 connector URLs are refused
  with a hint. Run-failure alerts on by default.
- Google Chat (`google_chat`): `cardsV2` posted to a space's incoming webhook, one card per
  section, split under the 32,000-byte message limit and paced for 1 message per second; a day's
  messages share one thread (`threadKey`). Only connect errors and 429 are retried, with a
  stable `requestId`. Run-failure alerts on by default.
- An alert goes to the chat channels when a run fails, including a run where the AI provider
  answers no calls.
- `herald notify preview` prints the exact requests (or emails) each channel would send for the
  latest briefing, a bundled sample (`--sample`) or the failure alert (`--alert`), with secrets
  redacted and phone numbers, chat ids and addresses masked. Nothing leaves the machine.
- `herald notify send` delivers the same selection for real (exit 1 on a failed delivery), and
  `scripts/e2e-local.sh` checks email, Matrix, ntfy and both signed webhooks end to end against
  local stand-ins (`docker-compose.e2e.yml`). The v1 checklist is `docs/release-checklist.md`.
- MCP server (`herald-mcp`) with tools for bots (briefing, history search, categories) and for
  agents (each pipeline stage); stdio, or streamable HTTP with a bearer token.

### Breaking changes
- The webhook body is now the `herald.event/v1` envelope. The old top-level fields moved under
  `data`, and stories are grouped in `data.sections[].stories` (the per-story `profile` is the
  section's `profile`). Set `"format": "markdown"` or a `template` if your receiver wants a
  simpler body.
- Webhooks now receive `run.failed` events by default (before, only with `"alerts": true`).
  Set `"events": ["briefing.published"]` to keep the old behavior.
- `url` + `secret` configs keep working: a top-level `secret` still means HMAC signing with the
  same `X-Herald-Signature` header.

### Operations
- Docker image (runtime and an isolated test stage), GitHub Actions CI, an opt-in daily
  workflow for API-key providers, cron recipe for subscription providers.
- READMEs in English and Brazilian Portuguese as a short front page (sample briefing, channels,
  why Herald, a Docker quick start); the reference moved to `docs/` (getting started,
  configuration, providers, channels, scheduling, sources, MCP, development). `CONTRIBUTING.md`,
  issue templates and a pull request template.
- Project site in English and Brazilian Portuguese (`site/`), deployed with the brand assets,
  briefings and feeds to GitHub Pages by `.github/workflows/pages.yml`.
