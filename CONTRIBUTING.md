# Contributing to Herald

Thanks for helping. Herald is small on purpose, so a few rules keep it that way.

## Two easy ways to help

Neither needs an issue first. If you would rather report than fix, use the
[new source](.github/ISSUE_TEMPLATE/new_source.yml),
[broken source](.github/ISSUE_TEMPLATE/broken_source.yml) or
[translation fix](.github/ISSUE_TEMPLATE/translation_fix.yml) template.

### Add a source

1. In a checkout, build the image and make a shortcut that writes to your copy of the catalog:

   ```bash
   docker build -t herald:dev .
   alias herald-dev='docker run --rm -it --user "$(id -u):$(id -g)" -e HERALD_AI_PROVIDER=none -v "$PWD/sources:/app/sources" -v "$PWD/docs:/app/docs" herald:dev'
   ```

2. Give Herald the site or its feed. It finds the feed, checks robots.txt and shows the catalog
   entry before saving it:

   ```bash
   herald-dev sources add https://example.com
   ```

3. Edit the new entry, at the end of the `sources/*.yaml` file the command named. Without an AI
   provider it has only defaults: set `name`, `lang`, `country`, `paywall` and `route` (category
   ids are the file names in `profiles/`), and move it to the file that fits.
4. Check that the feed is alive, recent and has dates Herald can read. This also updates
   `docs/sources-report.md`:

   ```bash
   herald-dev sources validate --only <id>
   ```

5. Run `uv run python scripts/build_docs.py`, since the report is also a page of the site, then
   [the tests](#run-the-tests-in-docker), and open the pull request.

A site whose robots.txt refuses Herald, or that answers with a block, stays out. The fields and
the options for unusual feeds are in [`docs/sources.md`](docs/sources.md#adding-a-source).

### Fix a translation

Dutch, Polish, Turkish, Indonesian, Japanese and Korean (`nl`, `pl`, `tr`, `id`, `ja`, `ko`) most
need a native reader: none has reviewed them yet. Their text is in the first two rows of the table;
the website and the READMEs are not in those languages.

| What reads wrong | Where it lives |
|---|---|
| Briefing labels, dates, region names, feeds, notifications, emails, bot replies | `src/herald/i18n.py`, one table per part, one entry per language |
| Category names | `names` at the top of each `profiles/<id>.md` |
| The website | `site/<language>/**/index.html`; English is at the root of `site/` |
| A README | `README.<language>.md` |
| A guide in Portuguese | `docs/pt-BR/`, then `uv run python scripts/build_docs.py` |

Change the text and keep what is not text: placeholders such as `{date}`, commands, keys, file
names and links. If you change a website headline, run `scripts/og-cards.sh` too. Then run
[the tests](#run-the-tests-in-docker): they catch a lost placeholder or a page that no longer
matches the others.

## Start with an issue

Open an issue before you write code for anything bigger than the two above, a typo or a one-line
fix: a new channel, provider, source plugin, category, config key or a change in behavior.
Agreeing on the approach first saves both of us a rewrite. There are templates for
[bugs](.github/ISSUE_TEMPLATE/bug_report.yml),
[features](.github/ISSUE_TEMPLATE/feature_request.yml),
[new sources](.github/ISSUE_TEMPLATE/new_source.yml),
[broken sources](.github/ISSUE_TEMPLATE/broken_source.yml) and
[translation fixes](.github/ISSUE_TEMPLATE/translation_fix.yml).

## Run the tests in Docker

Every change is tested in an isolated container with no network, exactly as CI does it:

```bash
docker build --target test -t herald:test .
docker run --rm --network none herald:test   # ruff check, ruff format --check, pytest
```

Both must pass before you open a pull request. For a faster loop while you work, the same checks
run locally with `uv sync`, `uv run pytest -q` and `uv run ruff check src tests`; the container
is still the one that counts. Checks that need the network (`herald sources validate`, a dry run)
go in a throwaway container from the runtime image with a temporary data volume, never against
your real `data/`. More in [`docs/development.md`](docs/development.md).

## Rules every change follows

- **Publishers first.** Respect robots.txt (on every redirect hop) and rate limits, and send the
  descriptive User-Agent. Never bypass a paywall: a paywalled source gets headline, lede and
  metadata only. Never fetch through subscription-gated or paid endpoints, and never use an
  unofficial client for a service.
- **No network in tests.** Tests use recorded fixtures under `tests/fixtures/` and fakes (for
  HTTP, `httpx.MockTransport`). Every source plugin, provider and channel gets a test. Name tests
  as specifications: `test_Should_ReturnError_When_InvalidInput`.
- **Secrets stay out of the repository.** They come from `.env` or the environment through
  `${VAR}` interpolation and are redacted from errors, reports and stored stages. Never commit a
  real or real-looking token, even a sample from a vendor's docs; see
  [Secrets in tests](#secrets-in-tests).
- **AI subscriptions.** The `claude-code` and `codex` providers run the unmodified CLI as a
  subprocess with every tool disabled. Never read, store or forward CLI or OAuth credentials.
- **Keep the design small.** No abstraction without a second user; follow the existing patterns
  (for example, notifiers register with `@register` in `src/herald/notify/`).
- **Docs move with the code.** The READMEs are the front page and the reference lives in
  `docs/`. When a change affects what a user sees or does (commands, flags, categories, config
  keys, providers, channels, sources, setup, privacy), update the guide in `docs/`, its Brazilian
  Portuguese translation in `docs/pt-BR/` and, if the front page mentions it, `README.md` and
  every translated README (`README.*.md`), in the same commit. The READMEs stay equivalent: same
  sections, same order, same examples; a translated guide keeps the original's headings and code
  blocks (`tests/test_docs_translation.py`). The guides are also published at
  https://herald.day/docs/ and https://herald.day/pt/docs/: after editing `docs/`, run
  `uv run python scripts/build_docs.py` and commit the regenerated `site/docs/`, `site/pt/docs/`
  and `site/sitemap.xml` (a test fails when they are stale). The agent install runbook,
  `site/install.md` (https://herald.day/install.md), follows the same rule for setup, commands,
  config keys, providers, channels and scheduling; a test parses every `herald` command in it.
- **Language.** Code, comments, commit messages and docs are in English. Only the translated
  READMEs (`README.*.md`), the Portuguese guides (`docs/pt-BR/`) and the Portuguese briefing are
  in other languages.
- **New sources.** Prefer `herald sources add <url>` (it finds the feed and checks robots.txt),
  then `herald sources validate --only <id>` in a container, and regenerate
  `docs/sources-report.md`.

## Secrets in tests

GitHub secret scanning alerts on anything key-shaped, fake or not, so tests never hold one:

- **Generate secrets at runtime.** The `fake_secrets` fixture in `tests/conftest.py` (or
  `FAKE_SECRETS` at module level) returns a fresh value on every call: `hex()`, `whsec()`
  (`whsec_` + base64 of 24 random bytes), `bearer()`, `api_key("vendor")` and `alnum(n)` for
  vendor formats with a fixed alphabet. Test signatures with a sign → verify round trip, not a
  hardcoded expected value.
- **Placeholders are obviously fake.** Values that only need to be passed through (tokens in
  `tests/fakes/`, docs samples) read as `fake-<vendor>-token-for-tests` or
  `your-<vendor>-token`. `config.example.json` and `.env.example` only use `${VAR}`.
- **Known-answer vectors are the one exception.** Public spec test vectors live in
  `tests/fixtures/vectors/<spec>.json` with their source URL, and each key-shaped value is
  allowlisted in `.gitleaks.toml` by exact value and file (never a whole directory). Today that
  is only `standard-webhooks.json`.

Three checks enforce it: `tests/test_secret_scan.py` runs the `herald-*` rules of
`.gitleaks.toml` over `tests/`, `docs/`, `scripts/`, `site/`, the READMEs and
`config.example.json` inside the Docker gate; the `secrets` CI job runs gitleaks (default rules
plus ours) over the commits of each push and pull request and over the current tree; and the
pre-commit hooks run the same gitleaks before you commit and push. Set the hooks up once:

```bash
uv tool install pre-commit        # or: pipx install pre-commit
pre-commit install --hook-type pre-commit --hook-type pre-push
```

Without the hooks, scan the working tree in a container:

```bash
docker run --rm -v "$PWD:/repo" -w /repo zricethezav/gitleaks:v8.28.0 dir . --config .gitleaks.toml --redact -v
```

**When a finding is a false positive.** Replace the value with a runtime or `fake-…` one. Add an
allowlist entry only for a public spec vector, by exact value, scoped to its fixture file, with
the source URL next to it. If a GitHub secret-scanning alert fires on a pushed false positive,
close it as **Used in tests** with a comment saying what the value is and which commit removed
it. The CI job scans new commits only because the history still holds three such resolved
alerts (vendor sample tokens and a spec vector in tests, and a fixed default in the end-to-end
compose file); they are closed and the values are gone from the tree. If a finding is a **real**
secret, revoke it at the vendor first, then remove it.

## Commits and pull requests

- [Conventional commits](https://www.conventionalcommits.org/) (`feat(notify): ...`,
  `fix(sources): ...`, `docs: ...`), one logical change each.
- Rebase on `main` instead of merging it into your branch.
- In the pull request, link the issue (`Closes #123`) and say what changed, how you tested it and
  what you left out. The [template](.github/pull_request_template.md) has the checklist.

By contributing you agree that your work is released under the [MIT license](LICENSE).
