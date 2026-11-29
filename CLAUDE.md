# CLAUDE.md: Herald

Herald is an AI-curated daily briefing (Python 3.12, uv). Design: `docs/architecture.md`.

## READMEs are part of every change

There are two READMEs and they must stay equivalent:

- `README.md`: English, canonical
- `README.pt-BR.md`: Brazilian Portuguese, a full translation of `README.md`

Update **both, in the same commit**, whenever a change affects what a user sees or does:

- CLI commands or flags
- config keys or defaults, `config.example.json`, `.env.example`
- AI providers, notifiers, source plugin types, calendars
- setup, scheduling, Docker, the GitHub Actions workflows
- privacy behavior

Before finishing any task, check whether the READMEs still describe reality. Never let the two
drift apart: same sections, same order, same examples. Keep technical identifiers (commands,
keys, file names) untranslated. If a change is internal only, say so instead of editing them.

`docs/architecture.md` and `docs/privacy.md` stay in English and follow the same rule for their
own topics.

## Rules

- Code, identifiers, comments, commit messages and docs are in English. Only the Portuguese README
  and the briefing output are in Portuguese.
- Keep the design small: no abstraction without a second user.
- Sources:
  - respect robots.txt (on every redirect hop) and rate limits, and send the descriptive
    User-Agent;
  - never bypass paywalls (paywalled sources get headline + lede + metadata only);
  - never fetch through subscription-gated or paid endpoints.
- Subscription AI providers (`claude-code`, `codex`) run the unmodified CLI as a subprocess with
  tools disabled. Never read, store or forward CLI/OAuth credentials, and never imitate an official
  client.
- Tests use recorded fixtures under `tests/fixtures/`. There is no live network in tests or CI.
  Every source plugin and provider gets a test.
- Secrets come from `.env` / environment through `${VAR}` interpolation. Redact them from errors,
  reports and stored stages.
- Before committing, run:
  - `uv run pytest -q`
  - `uv run ruff check src tests`
  - `uv run ruff format --check src tests`
- Use conventional commits, one logical change each.
