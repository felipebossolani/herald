# CLAUDE.md: Herald

Herald is an AI-curated daily briefing (Python 3.12, uv). Design: `docs/architecture.md`.

## READMEs and docs/ are part of every change

The READMEs are the front page; the reference lives in `docs/`. `README.md` is the canonical
English one; every other README is a full translation of it, and all of them must stay equivalent:

- `README.md`: English, canonical
- `README.pt-BR.md`: Brazilian Portuguese
- `README.es.md`: Spanish
- `README.fr.md`: French
- `README.it.md`: Italian
- `README.de.md`: German

The reference guides are in English in `docs/`: `docs/getting-started.md`,
`docs/configuration.md`, `docs/providers.md`, `docs/channels.md`, `docs/scheduling.md`,
`docs/sources.md`, `docs/mcp.md`, `docs/development.md`, plus `docs/architecture.md`,
`docs/privacy.md` and the rest of `docs/**/*.md`. `docs/pt-BR/` holds a full Brazilian Portuguese
translation, file for file (only the generated `docs/sources-report.md` stays English only). Keep
long reference material there, not in the READMEs. They are published at
https://herald.day/docs/ and https://herald.day/pt/docs/, rendered into the committed
`site/docs/` and `site/pt/docs/`.

Any change to a guide updates both languages in the same commit: the `docs/` original and its
`docs/pt-BR/` translation, which keeps the same headings (levels and order) and byte-identical
code blocks, with its links and `#anchors` pointing at the Portuguese guides (anchors follow the
translated headings) and links out of `docs/` one `../` deeper (`README.pt-BR.md` for the
README). `tests/test_docs_translation.py` enforces the parity. `README.pt-BR.md` links the
`docs/pt-BR/` guides; the other READMEs link `docs/`.

Whenever a change affects what a user sees or does, update the matching guide in `docs/` (and
`docs/pt-BR/`) and, if the front page mentions it (headline numbers, channels, providers, quick
start), every README, in the same commit:

- CLI commands or flags, including onboarding (`herald init`) and `herald categories`
- categories (profiles), regions or digest groups
- config keys or defaults, `config.example.json`, `.env.example`
- AI providers, notifiers, source plugin types, calendars
- setup, scheduling, Docker, the GitHub Actions workflows
- privacy behavior

The agent install runbook, `site/install.md`, is served raw at https://herald.day/install.md and
listed in `site/llms.txt`. It is hand-written in English for coding agents, not rendered from
`docs/`. Update it in the same commit whenever setup, CLI commands or flags, config keys,
providers, channels or scheduling change (with `docs/install-with-an-agent.md` and its pt-BR
translation if what the agent asks or does changes). `tests/test_install_runbook.py` parses every
`herald` command in it with the real CLI parser.

Before finishing any task, check whether the READMEs and `docs/` still describe reality. Never
let the READMEs drift apart: same sections, same order, same examples, and the same language
switcher line listing every README (`tests/test_readme_docs.py` checks the headings, the
switcher and every relative link). A new translation goes in `LANGUAGES` in that test. Keep
technical identifiers (commands, keys, file names) untranslated. If a change is internal only,
say so instead of editing them.

The site output is generated and committed; regenerate it in the same commit as its source:

- After editing anything in `docs/` (including regenerating `docs/sources-report.md`), run
  `uv run python scripts/build_docs.py` and commit the regenerated `site/docs/`,
  `site/pt/docs/` and `site/sitemap.xml`. `tests/test_docs_site.py` fails when they are stale.
- After changing a site page's headline (`h1` or kicker) or adding a page or a language, run
  `scripts/og-cards.sh` (Docker) and commit the regenerated `site/og/` cards and page tags. A new
  page needs its line in `LINES` in `scripts/og_cards.py`; a new language also `FOOTER` and `ALT`.

## Rules

- Code, identifiers, comments, commit messages and docs are in English. Only the translated
  READMEs and the Portuguese guides in `docs/pt-BR/` are in other languages, and the briefing
  output is in Portuguese.
- Keep the design small: no abstraction without a second user.
- Sources:
  - respect robots.txt (on every redirect hop) and rate limits, and send the descriptive
    User-Agent;
  - never bypass paywalls (paywalled sources get headline + lede + metadata only);
  - never fetch through subscription-gated or paid endpoints.
- Subscription AI providers (`claude-code`, `codex`) run the unmodified CLI as a subprocess with
  tools disabled. Never read, store or forward CLI/OAuth credentials, and never imitate an official
  client. The one exception is opt-in (`use_oauth_token_env`): the inherited
  `CLAUDE_CODE_OAUTH_TOKEN` from `claude setup-token` is left in the child environment, unread.
- Tests use recorded fixtures under `tests/fixtures/`. There is no live network in tests or CI.
  Every source plugin and provider gets a test.
- Secrets come from `.env` / environment through `${VAR}` interpolation. Redact them from errors,
  reports and stored stages.
- **Always test in an isolated Docker container**, never just on the host. Before every commit,
  run:
  ```bash
  docker build --target test -t herald:test .
  docker run --rm --network none herald:test   # ruff check, ruff format --check, pytest
  ```
  Live checks that need the network go in a throwaway container from the runtime image, with a
  temporary data volume. Examples are `herald sources validate` and dry runs. Never point them at
  the host's `data/`.
- New sources: prefer `herald sources add <url>` (it discovers the feed and checks robots.txt);
  otherwise verify the feed live, check robots.txt and the source's `route` profile ids, then
  run `herald sources validate --only <id>` in the container and regenerate
  `docs/sources-report.md`.
- Use conventional commits, one logical change each.
