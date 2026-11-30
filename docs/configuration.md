# Configuration

The categories you follow, how the briefing is sized and tuned, and every section of
`config.json`. Install and onboarding are in [Getting started](getting-started.md).

## Categories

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

## Tuning the content

**Profiles** live in `profiles/*.md`. Each one has:
- YAML front matter: pre-filter keywords, exclusions, a description used for embedding
  similarity, the score threshold and item caps. `keyword_languages` (default `[en, pt]`) lists
  the languages the keywords are written in; items in other languages are matched by meaning
  instead of being penalized for missing them;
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
[Categories](#categories). To add a category, add a profile file with a
`category:` region (`brazil`, `latam`, `us`, `europe`, `apac`, `mea`, `global`, `topics`). Then add it to `digest.section_order` and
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

## Output languages

Herald writes the briefing in every language listed in `output.languages`. The default is
Brazilian Portuguese and English; six languages are supported:

| Code | Language |
|---|---|
| `pt-BR` | Brazilian Portuguese |
| `en` | English |
| `es` | Spanish |
| `fr` | French |
| `it` | Italian |
| `de` | German |

```json
"output": { "languages": ["pt-BR", "en", "es"], "primary": "pt-BR" }
```

- Unknown codes are rejected when the config loads, in `output.languages` and in every
  notifier's `languages`.
- `primary` is the language of a notifier without `languages` and the bot's fallback. Left out,
  it is the first language in the list; set, it must be one of them.
- The enrichment model writes all languages of a story in one call. Only when they would not fit
  the output budget (`ai.enrichment.max_tokens`, about 1,200 tokens per language with room for
  reasoning) does Herald split them into several calls. The run report shows the languages and
  the enrichment calls per story (`output  pt-BR, en, es  (1 enrichment call per story)`); each
  extra language adds output tokens to the `enrichment` cost line.
- Each language gets its own file (`data/briefings/<date>.<lang>.md`), site page and feeds.
  Channels pick theirs with `languages`; email and bot subscribers pick their own.
- Section titles, dates, category and region names, the email footer, push notifications and
  bot replies are translated in `src/herald/i18n.py`; category names are in each profile's
  `names`.

## Configuration reference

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
| `digest` | Briefing size (`max_items`, `"auto"` by default), per-category floor (`min_per_category`), section order (`section_order`; the old `profile_order` key still works but logs a deprecation warning), Brazil/Latin America/US/Europe/Asia-Pacific/Middle East and Africa/global/topics/sports groups (optional caps), diversity |
| `output` | Briefing languages (`["pt-BR", "en"]` by default; also `es`, `fr`, `it`, `de`) and the primary language ([below](#output-languages)) |
| `history` | Repeat-suppression window and retention |
| `calendars` | Upcoming-section providers, Copom dates, manual events |
| `site` | Static HTML site and feeds; `base_url` (its public URL) turns on the feeds and links webhook events, the WhatsApp button and the push notifications to each page; `feed_days` |
| `notifiers` | Delivery channels |
