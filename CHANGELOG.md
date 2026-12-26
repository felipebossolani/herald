# Changelog

All notable changes to Herald. The format follows [Keep a Changelog](https://keepachangelog.com/)
and the project uses [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.5.0-beta] - 2026-12-26

More of the world and more readers: news in local languages from Asia, the Middle East and Africa,
twelve new categories, and briefings in twelve languages.

### Added
- About 490 working sources in local languages. Asia (#206): Japan, China, Taiwan, Hong Kong, South
  Korea, India, Indonesia, Vietnam, Thailand, the Philippines, Malaysia and Singapore. Middle East,
  Turkey and Africa (#207): 21 countries, in Arabic, Turkish, Hebrew, French, Portuguese, Swahili
  and Amharic. About 1,580 sources are fetched by default.
- Twelve categories, 52 in all (#208): cybersecurity, defense, space, commodities and agriculture,
  autos and mobility, games, film, TV and music, and travel; for Brazil, agribusiness, energy and
  infrastructure, justice and courts, and real estate. A config that lists its categories keeps
  them as they are: turn new ones on with `herald categories add`. An empty list means all, so it
  gets the twelve.
- Briefings in Dutch, Polish, Turkish, Indonesian, Japanese and Korean (#209), twelve languages in
  all. No native speaker has reviewed the six new ones yet: they are beta.
- History search finds Japanese and Korean words inside text without spaces (#209). An existing
  database is reindexed once, when it is first opened.
- A real briefing to read before installing (#210): https://herald.day/sample/
- Issue templates for a broken source and a translation fix, and short paths in `CONTRIBUTING.md`
  for adding a source and fixing a translation (#210).
- `goes_to` in a category profile says which stories belong to a neighboring category (#208).

### Changed
- One- and two-letter keywords in capitals, such as `AI` or `EU`, match only in capitals (#207):
  "eu" is also "I" in Portuguese.
- With more than 50 categories, the guaranteed story per category goes first to those with the best
  stories, instead of always leaving out the last ones listed (#208). A briefing still holds at
  most 50 stories.

### Fixed
- Watchlist tickers match only in capitals (#217). `NU`, in the example config, also matched "nu"
  ("now" in Dutch, Swedish, Danish and Romanian) and took up to 207 of the 400 candidate slots.
- Feeds in Shift_JIS, EUC-KR, GB2312, Big5 and the Windows code pages for Arabic, Hebrew and
  Turkish are read even when they declare the wrong charset or none (#206, #207).
- Dates without a UTC offset use the source's `timezone`; year-first dates, Arabic-Indic digits and
  French and Indonesian month names are read (#206, #207).
- Unrelated Korean headlines no longer join in one story because the local model scores them as
  alike (#206).
- The AI merge step no longer joins unrelated stories (#221). A mixed-up reply left a wrong "also
  covered by" link and dropped the second story from the briefing: up to 8 of 35 stories in one
  day. A story now joins another only when the local embeddings agree.

## [0.4.3-beta] - 2026-12-25

Patch beta: the install runbook finds a missing cron at the start, and hints name the command that
works in your install.

### Changed
- `herald schedule` no longer reads as scheduled when nothing is (#205): without a default time
  the enabled categories say `not scheduled`, and categories that are off show no days.
- `herald runs` says `all enabled` instead of `all` for a run without a category filter (#205),
  since it covers the categories that were on, not the whole catalog.
- The agent install runbook is shorter, under 30,000 bytes instead of 33,300, and says how to read
  it in parts when a terminal cuts it (#205). It also covers installing as root, and says that a
  briefing without AI has cut entries, some with no text.

### Fixed
- The runbook checks for cron in its first step (#205): on a machine without `crontab`, or without
  a running cron daemon, the user learns at once what to install or start, or can choose GitHub
  Actions, instead of finding out at the end.
- Every command a hint names follows `HERALD_COMMAND` (#205), so an install made by the runbook
  says `./herald schedule set HH:MM`, not `herald schedule set HH:MM`.
- On a shared machine the runbook halves the threads Herald would really use (#205): half the CPUs
  changed nothing with 8 or more, since the default stops at 4.

## [0.4.2-beta] - 2026-12-25

Patch beta: an event no longer appears twice under two headlines, sources that had gone
quiet bring stories again, and a run close to another one reuses its embeddings.

### Added
- RSS options `date_format`, for a feed whose dates follow no standard, and `url_date`, for a feed
  without dates whose links carry one (#199).
- Embeddings are cached in `herald.db` for the length of the window, so a run soon after another
  embeds only what is new (#186): the real run after a dry run, a retry, editions a few hours
  apart. With 23,500 texts on 2 CPUs and no AI, everything after the fetch takes 35 seconds
  instead of 8 to 9 minutes when all of them are cached, with identical results. A daily run with a
  24-hour window gains little, since its items are new (about 7% repeat from one day to the next).
  The cache adds up to 55 MB for 27,000 items a day. An existing database gets the new table when
  it is opened.

### Changed
- `gdelt-br` and `gdelt-us` are tier 3, off by default (#199): GDELT refused about three of every
  four requests (HTTP 429) below its published limit. Add them to `sources.enable` to try them on
  your address.
- `herald sources validate` marks a feed whose dates cannot be read as `no_feed` instead of `ok`,
  unless the source sets `allow_undated`: a run drops every item of such a feed (#199).
- About 1,220 sources are fetched by default, after a check of the ones that had stopped working
  (#199). Outlets that now refuse automated access or have no usable feed are marked, not deleted.
  Novasports replaces Gazzetta.gr for Greek sport, and Ekonomia Online (Kosovo) and Start-Up.ro
  (Romania) move up to tier 2.

### Fixed
- The same event no longer appears twice when only the written headlines show it (#198), such as a
  rate decision and an opinion column about it under a metaphor. The same-story merge now reads a
  short excerpt next to each headline, and a second check compares the written entries, once for
  all languages. The kept story lists every outlet, and the merged one does not return the next
  day. This adds one call to the scoring model per run; if it fails, the briefing goes out as
  before.
- A story dated only by day counts as published at the end of that day, or now if the day is not
  over (#199). Kept at midnight, one posted after the daily run was already out of the next run's
  window, so Anthropic, Stripe, Apollo and B3 circulars never brought a story.
- Portuguese month names in feed dates, and feeds that end an item with an empty second link
  (#199): UOL Economia, UOL Esporte and Sportsnet bring stories again, as do Le Parisien, the FCA,
  Interest.co.nz, RTCG and the CBBH with the new date options.
- Agência FAPESP and the FDIC are read from their news pages, and Corriere Economia and Toronto Sun
  Sports from their current feeds (#199).

### Removed
- The `czso` calendar (#199): every iCalendar address of the Czech Statistical Office answers 404,
  and no other official one was found. A config that still lists `czso` keeps working.

## [0.4.1-beta] - 2026-12-03

Patch beta from a full install on a shared production host: the webhook test works behind host
firewalls without exposing a port, auto-routed sources stay in their own region, and shared hosts
get a thread cap.

### Fixed
- `route: auto` sources stay in their own region (#194): their stories reach the cross-region
  categories (`global`, `topics`) and only the regional categories of the source's `country`, so
  a European outlet's story no longer lands under Mercados Brasil or Regulação Brasil, and a
  Brazil-only setup no longer fetches European and US `auto` sources (162 sources instead of
  243). Fixed routes are unchanged.
- Install runbook: the Docker webhook test works behind a host firewall and no longer exposes
  the receiver (#194). The test receiver and Herald share a private Docker network,
  `herald-test`, and Herald sends to `http://herald-sink:8787/`; the launcher joins that network
  when `HERALD_DOCKER_NETWORK` is set. Before, Herald sent to the bridge gateway, which ufw's
  inbound DROP blocked (`ConnectTimeout`), and the receiver was published with `-p 8787:8787`,
  open on every interface since Docker's published ports bypass ufw.
- Install runbook: a `C.UTF-8` locale, Ubuntu servers' default, counts as no language, like `C`
  and `POSIX`, so the agent writes in English and offers to switch (#194).
- Install runbook: uninstalling removes the crontab when Herald's line was the only one, instead
  of leaving an empty crontab (#194).
- Install runbook: the agent asks whether the machine runs other work and, on a shared machine,
  sets `embeddings.threads` to half the CPUs, so a run doesn't crowd out the other workloads
  (#194). The configuration guide says the same.

## [0.4.0-beta] - 2026-12-02

Minor beta: each category can have its own delivery time, with one default time for the rest,
set from the CLI (`herald schedule`) and run by one fixed cron line (`herald run --scheduled`).

### Added
- Per-category delivery times, set from the CLI (#190). `herald schedule set 06:15` saves the
  default time in `config.json` (`schedule.time`), `herald schedule set br-sports 07:00` a
  category's own (ids, numbers or groups, as in `categories`), `herald schedule reset` goes back
  to the default, `herald schedule days 1-5` (or `all`) sets the weekdays, and `herald schedule`
  lists every category with its time. One fixed cron line, `*/15 * * * * herald run --scheduled`,
  runs each distinct time as its own edition: only the enabled categories at that time, so only
  their sources are fetched, delivered as its own message titled `· 20:00` when it is not the
  default one. A time is due for 3 hours from its start for its categories that have not run that
  day (kept per category, so changing a time never runs a category twice in a day), so a missed
  call catches up and a time near midnight works across the date change. A failed run is retried
  once at a later call, then waits for the next day. A lock file keeps one scheduled run at a
  time, and a call with nothing due logs at most one `not due` line an hour; `--dry-run` is
  refused with `--scheduled` (`herald run --dry-run --profile <category>` tries one edition). The
  default edition carries the calendars (the earliest one when no category uses the default
  time). The published-URL and embedding history keeps a story of one edition out of the next.
- Other editions write `data/briefings/<date>.<HHMM>.<lang>.md` (and their own site page; the
  feeds cover the latest `site.feed_days` days, every edition of each); the bot's `/today` and
  the MCP `herald_briefing` return every edition of the latest day in time order, `notify
  preview` shows each as its own message, Telegram bot subscribers get only the editions with a
  category they follow plus the calendar, webhook events get one id per edition, and `herald
  runs` shows the categories each run covered (#190).

### Changed
- The agent runbook schedules with `herald schedule set` and the `*/15` `run --scheduled` cron
  line instead of an hourly `run --at` line. `herald run` and `herald run --at HH:MM` work as
  before, with one run of every enabled category; GitHub Actions keeps one daily run (#190).

## [0.3.10-beta] - 2026-12-02

Patch beta from the fourth blind install: every-day schedules run, email language changes are
explained and warned, dry runs keep their own file, and ONNX Runtime's telemetry is turned off.

### Security
- ONNX Runtime, under the local embedding model, ships Microsoft's telemetry and wrote a
  persistent device id to `~/.cache/Microsoft/DeveloperTools/.onnxruntime/` on every run. Herald
  now sets `ORT_DISABLE_TELEMETRY=1` before loading it (a value you set is kept), and nothing is
  written there; the privacy guide says so, and the agent runbook's uninstall removes that folder
  (#185).

### Changed
- Email reach: an address gets one language, so a language with no subscriber while another has
  some is now an info line, not a warning on every run, and `notify send` exits 0 for it. The
  warning (and exit 1) is for a channel that reaches nobody in any of its languages, printed once
  per channel; the run report lists it as `deliver email: reached nobody: ...`. The hint names the
  launcher from `HERALD_COMMAND` (`./herald subscribers add ...`) and says an address gets one
  language. `notify preview --sample` says its recipients are placeholders. The agent runbook
  explains the one-language-per-address rule when languages change with email on (#185).
- Run time: the agent runbook and the guides give a range (a no-AI run over 300 to 500 sources
  took 3m45s to 7m20s on 2 vCPUs, mostly from the fetch) instead of "about 4 minutes", and the
  cron head start is sized from the slowest measured run, not the last one (#185).
- The providers guide has a "Choosing model ids" section: `openai`, `openrouter`, `opencode`,
  `gemini` and `ollama` have no default model in Herald, so it says where each lists its ids,
  and the agent runbook points there instead of letting an agent guess. Wherever `none` is
  offered (READMEs, providers guide, runbook, `herald init`), it now says plainly that stories
  stay in their source's language: a Portuguese briefing has English stories, and an English
  one Portuguese text under English headings (#185).

### Fixed
- An every-day schedule ran nothing: the agent runbook said "every day is `*`", so the cron line
  got `--days *`, which cron's shell expands to the file names in the home folder, and every call
  failed. The runbook and the scheduling guide now leave `--days` out for every day (it is the
  default), and a `--days` value that looks like a file name says to quote the `*` (#185).
- A failed source's warning and its `source errors:` entry in the run report keep only the first
  line of the error: httpx's second line ("For more information check: ...") leaked unindented
  into both and broke the report's list (#185).
- The agent runbook's uninstall leaves the install folder first (`cd ~`), removes
  `~/.cache/huggingface`, removes the shell-profile line before the uv binary (the other order
  broke every login shell), and removes uv's receipt and fish snippet (#185).
- The agent runbook's update section uses `~/.local/bin/uv` when `uv` is not on the shell's
  `PATH`, as step 4b does: an agent's shell often misses the line uv's installer added (#185).
- A dry run writes its briefing to `data/briefings/<date>.<lang>.dry-run.md`: on the same day it
  overwrote the `<date>.<lang>.md` a real run had delivered. The bot's `/today`, the MCP server
  and `notify preview` read only real runs' briefings (#185).

## [0.3.9-beta] - 2026-12-02

Patch beta from the third blind install: agent runbook round 2, embedding threads capped when the
CPU limit is hidden, and quieter, cleaner sources on a fresh install.

### Added
- `embeddings.threads` sets the CPU threads of the local embedding model, and the
  `embeddings: loading` log line says how many it uses and why: the CPU quota, the CPU affinity,
  the cap below, or the setting (#179).

### Changed
- An off-hour `run --at` call logs one line (`not due: runs at 06:40 America/Sao_Paulo on Mon
  Tue Wed Thu Fri; nothing to do`), so `data/cron.log` shows that cron is calling before the
  first run. A run without `--at` is unchanged (#178).
- Log times carry their UTC offset and use the briefing's time zone once the config is read
  (`2026-12-02 01:40:01-03:00`), the clock of the run report, instead of the machine's, which is
  UTC on most servers (#178).
- `herald init`'s next-step hint names the command the launcher sets in `HERALD_COMMAND`, so the
  agent runbook's launchers get `./herald --dry-run` instead of a bare `herald` (#178).

### Fixed
- With no CPU limit in sight, embedding uses at most 4 threads instead of one per host core. A
  limit on a parent cgroup (Docker inside a 2-CPU container, many LXC/OpenVZ VPSes) is invisible
  to Herald, and a thread per host core made ranking about 4 times slower: a no-AI run took
  10 minutes instead of about 3. On a 12-core host, 1,000 texts take 12.9 s with 4 threads
  (10.4 s at best, 12.1 s with ONNX Runtime's default) and, under a hidden 2-CPU limit, 27 s
  (21 s at best, 89 s with the default). The agent runbook says how to read the log line and
  when to set `embeddings.threads` (#179).
- Agent runbook, round 2 from a third blind install (#178): after the webhook test it stops the
  test receiver and turns the `webhook` channel off unless the user has a real receiver (left on,
  every later run ended `partial`); `pkill -f '[h]erald dev sink'` can't match the agent's own
  shell and is skipped on the Docker path; one "no key yet" branch (the intended provider at
  init, `none` until the key exists, the command to switch back); the head start adds the AI
  margin when the measured run had none, with the command to check the first run with the key;
  the Docker bridge gateway is explained once for any local service (SMTP relay, ntfy, webhook);
  and `grep 'status=' data/cron.log` shows each run's status, `partial` included, which still
  exits 0.
- Without `REDDIT_CLIENT_ID`/`REDDIT_CLIENT_SECRET`, Reddit sources no longer log a "missing
  configuration" line each: a run logs one line per plugin and reason (`reddit: 6 sources
  skipped, ...`), and the run report lists skipped sources and why under `skipped sources (not
  errors)`. They still never count toward `herald sources health` (#180).
- GDELT: the robots.txt check of `api.gdeltproject.org` now takes its own turn in the shared GDELT
  request slot. It went out milliseconds before the first API call of a run, two requests inside
  GDELT's documented one-per-5-seconds limit, so the first call of every run broke the limit. GDELT
  can still answer 429 to busy or shared addresses that stay within it (#180).
- A page whose URL carries a date (`/2023/06/16/`) more than 2 days before its feed date now
  counts from the URL's date, so the window drops it. Valor's feed dates a 2023 live-blog
  permalink (`.../ao-vivo/2023/06/16/...`) to the current day, and it reached a briefing as
  today's news (#180).
- Reader polls and quizzes no longer reach the briefing: the pre-filter drops a title that asks
  the reader's opinion and ends in "?" (in the six README languages), a `Quiz:` title and a
  `/quiz/` path. A Folha reader poll ("Para você, quais medidas devem ser tomadas ...?") had made
  a top headline of a no-AI briefing (#180).

## [0.3.8-beta] - 2026-12-02

Patch beta: performance: a run without AI on a small VPS goes from about half an hour to about
four minutes, with progress logs per stage.

### Added
- The log shows progress: each stage logs its start and its end with counts and duration
  (`fetch: 316 sources` … `fetch: 6,943 items in 55.0s`), and fetch, embedding, scoring and
  enrichment log `done/total` at least every 30 seconds, so a long run no longer looks hung
  (#170).

### Fixed
- A no-AI run over a few hundred sources (316 sources, ~6,900 items) takes 4 minutes on 2 vCPUs
  instead of 31, uses 5 CPU-minutes instead of 58, and peaks at 0.8 GB of memory instead of
  1.2 GB. Embedding every item is almost all of that time: ONNX Runtime now gets only as many
  threads as the process may use (in a `docker --cpus 2` container it started one per host core,
  and they spent most of the run waiting on each other), texts go in batches of 8 of similar
  length instead of 64 mixed ones, and a text shared by syndicated copies is embedded once. A
  replayed fetch gives the same candidates, stories and selection. Getting started and
  Scheduling state the time and memory to expect (#170).
- The Hugging Face Hub's "set a HF_TOKEN" hint no longer appears when the embedding model
  downloads: the model is public and needs no token (#170).

## [0.3.7-beta] - 2026-12-02

Patch beta: fixes from two blind installs of the agent runbook: email setup, DST-safe scheduling
with `run --at`, runbook and output polish.

### Added
- `herald run --at HH:MM [--days 1-5]` for an hourly cron entry: it runs the briefing only in the
  hour that starts at `HH:MM` in `config.json`'s `timezone`, on those weekdays there (cron
  syntax), and otherwise exits 0 at once. Cron reads the machine's zone (UTC on most servers,
  and Debian/Ubuntu cron has no `CRON_TZ`), so a fixed line drifted by an hour across daylight
  saving and counted weekdays in the server's zone; `docs/scheduling.md` now schedules
  `10 * * * * ... herald run --at 06:10 --days 1-5` (#169).
- The run report's first line says how long the run took (`took 12m 05s`), to size the
  schedule's head start from a measured run (#169).
- The run report (and so the run's output and `data/cron.log`) has a delivery line per channel,
  `delivered email 1, webhook 2`, or `delivered nothing (dry run)` (#171).
- `herald config set provider NAME` sets `HERALD_AI_PROVIDER` in `.env` alone, like `init` does
  but without touching the categories: the runbook switches to `none` while the user's AI key is
  still to come, and back once it is set (#171).
- The reference guides in Brazilian Portuguese at https://herald.day/pt/docs/, translated file
  for file in `docs/pt-BR/` (the sources report stays English), with a language menu and
  hreflang alternates on every docs page; the Portuguese site pages and `README.pt-BR.md` link
  to them. A test keeps the translation in step with `docs/`: the same guides, headings and code
  blocks, and links that resolve. They shipped in 0.3.6 without an entry here (#155).
- Every docs guide is also served as Markdown next to its page, `/docs/<page>.md` (and
  `/pt/docs/<page>.md`), linked from the page as `rel="alternate" type="text/markdown"`, for
  agents and tools that read Markdown better than HTML (#171).

### Changed
- `herald runs` prints one readable line per run (local start time, duration, status, and `dry
  run` or `run`); `herald runs --json` keeps the JSON lines, now with `dry_run` (#171).
- `herald init` names `.env` as you see it (`.env` in your Herald folder, not the container's
  `/app/.env`), and its hint says that `herald --dry-run` calls the AI provider and spends tokens,
  with `HERALD_AI_PROVIDER=none herald --dry-run` as the free check (#171).
- With provider `none`, a story's summary is cut at a word with an ellipsis instead of mid-word
  (#171).
- The agent runbook, from the blind installs: an empty locale means English with an offer to
  switch; without Docker, uv is the first choice (installed for the user only, called as
  `~/.local/bin/uv` until a new shell), with the latest beta release checked out and
  `uv sync --no-dev --extra embed`, and the launcher runs `uv run --no-sync`; a webhook test
  recipe with `herald dev sink` that works on both paths without the agent reading `.env`; the
  uninstall removes running Herald containers before the image, cleans the uv cache, and removes
  uv if the agent installed it; it notes which checks exit 1 on an expected empty answer, that
  region groups include the region's sports category, and that `none` output is untranslated
  feed text. `herald dev sink` flushes each line, so its log shows events as they arrive (#171).
- Email works with an SMTP server without login: `config.example.json` reads
  `"username": "${SMTP_USER:-}"` and `"password": "${SMTP_PASSWORD:-}"`, and Herald logs in only
  when the user is set. To keep your login working, keep both variables set in `.env`; a
  `config.json` copied from an older example still requires them. `SMTP_FROM` ships empty in
  `.env.example`, so a check that it has a value means you set it (#168).
- `herald notify preview` checks the settings a send needs, resolved, before it builds anything:
  a missing email `from`, SMTP host or half-set login is `-> failed:` (exit code 1), like the
  send would be, instead of `ok`. A channel that worked ends with `-> ok: N requests built, not
  sent` instead of the made-up vendor answer, such as `delivered` (#168, #171).

### Fixed
- A delivery that reaches nobody is no longer a silent success: `herald notify send` prints
  `-> warning: no active <lang> subscribers (herald subscribers add <address> --lang <lang>
  --confirmed)` and exits with code 1, and the run report lists it under `warnings:`. The agent
  runbook adds the owner's address as a confirmed subscriber, lets the agent set the email
  block's `smtp_port`, `starttls` and `ssl`, and marks `SMTP_USER`, `SMTP_PASSWORD` and
  `HERALD_UNSUBSCRIBE_URL` as optional (without the endpoint the unsubscribe link is a `mailto:`)
  (#168).
- The agent runbook asks the briefing's time zone instead of copying the machine's (UTC on most
  servers, which dated briefings a day ahead), recommending the machine's only when it isn't
  UTC; schedules with the hourly `run --at` entry; and sets the head start from the measured
  `took` time of the dry run or first run plus a margin, instead of a fixed 15 minutes (#169).

## [0.3.6-beta] - 2026-12-01

Patch beta: install with an AI agent, plus the install friction fixes found while building it.

### Added
- Install with an AI agent: paste one line into Claude Code, Codex, Gemini CLI or any coding
  agent with shell access, and it follows the runbook at https://herald.day/install.md. It asks
  for the briefing language, AI provider, categories, channels and schedule one question at a
  time, sets up Docker or uv with a small `herald` launcher, has you type the keys into `.env`
  yourself (never in the chat), checks everything at no cost, and waits for your OK before the
  first real run or send. The guide is in `docs/install-with-an-agent.md`, the get-started page
  and the READMEs show the prompt, and `/llms.txt` points agents to the runbook and the docs. A
  test parses every `herald` command in the runbook with the real CLI (#160).
- `herald config set languages|channels|timezone VALUE...` sets the briefing languages
  (`output.languages`, the first one `output.primary`, and the same `languages` on every
  channel), the channels that are on (the listed `notifiers` types; the others go off, `none`
  turns all off) and the time zone (an IANA name). Values are checked before anything is saved,
  and the raw JSON is edited like `herald categories` does, so `${VAR}` references and key order
  survive. The agent runbook uses it instead of hand-editing `config.json` (#164).

### Fixed
- The Docker image runs as any uid, so `docker run --user "$(id -u):$(id -g)"` keeps a mounted
  `config.json`, `.env` and `data/` owned by you with no `HOME` override: the commands run
  straight from the image's virtualenv (no uv cache to create) and `HOME` is `/tmp`. The
  README and getting-started `docker run` lines pass `--user`, and the runbook's launcher drops
  `-e HOME=/tmp` (#162).
- When the container can't write a mounted file, `herald init` and `herald categories` print
  one line naming it and the `--user "$(id -u):$(id -g)"` fix instead of a `PermissionError`
  traceback (#162).
- The GitHub Actions daily run passes every variable of `.env.example` from the secret of the
  same name, so it works with every API-key provider (`HERALD_AI_PROVIDER` and the model
  variables included) and every channel but email, whose subscriber list Actions doesn't keep.
  Before, the OpenRouter and OpenCode keys and the Resend, Teams, Google Chat, WhatsApp, Matrix,
  ntfy and Pushover secrets never reached the run. `.env.example` gains `REDDIT_CLIENT_ID` and
  `REDDIT_CLIENT_SECRET`, which the workflow already passed; a test keeps the two in sync, and
  `docs/scheduling.md` lists the secrets. The agent runbook offers Actions for those providers
  and channels (#163).

## [0.3.5-beta] - 2026-12-01

Patch beta: CLI fixes found while checking the published image, plus the Reddit token fix.

### Added
- `herald --version` prints the installed version from the package metadata. The release
  checklist's image check starts with it (#154).

### Fixed
- The Reddit source requests its OAuth token inside the fetch concurrency limit, like every
  other source request, so under full load it waits for a slot instead of timing out (#133).
- `herald sources validate` no longer crashes when a catalog file or the report is read-only,
  as in the published Docker image: it checks and logs every source, prints
  `results not saved to <file>` and exits 0 (#151).
- `herald sources validate --only` accepts a comma-separated list as well as a repeated flag,
  and stops with an error naming any id that is not in the catalog (exit 2) before fetching
  anything, instead of silently validating nothing (#152).
- `herald init` and `herald categories` say when the profiles folder is missing or has no
  categories, with the resolved path and the `profiles.dir` key, instead of asking you to
  choose at least one category (#153).

## [0.3.4-beta] - 2026-12-01

Patch beta: connector fixes found while proving each channel end to end before launch, and the
reference docs on herald.day.

### Added
- The project site tells the IndexNow search engines (Bing, Yandex, Seznam, Naver...) which
  pages changed on every deploy, so they pick up updates without waiting for a recrawl. The key
  lives in the `INDEXNOW_KEY` repository variable; forks without it skip the ping (#134).
- The reference documentation is published at https://herald.day/docs/: every guide in `docs/`
  rendered to a page with the site's look, a sidebar of all guides, a table of contents, heading
  anchors that match GitHub's, previous/next links and an "Edit on GitHub" link. No JavaScript
  besides the copy button. The site's section menu links it in every language (#137).
- Every vendor channel's requests are checked against its contract on a long 60-story,
  six-language briefing (`tests/test_connector_contracts.py`), and `scripts/e2e-local.sh` now
  checks email parts and headers per language, the Matrix HTML body, the ntfy click link, the
  failed-run alert and the refusal of a wrong webhook credential (#146).

### Fixed
- Email over SMTP sends `List-Unsubscribe` as literal URIs. Long headers were folded into
  RFC 2047 encoded-words, which RFC 2369 parsers do not decode, so mail clients could hide the
  one-click unsubscribe button (#139).
- Long briefings no longer get clipped by Gmail. Over a 100,000-byte budget the email HTML
  shows as many whole sections as fit, a localized truncation note and, with the static site
  on, a link to the full page; the plain-text part keeps everything (#140).
- Slack and Discord wait out a 429 (`Retry-After`, capped at 60 s) and resend the same message,
  up to three tries, instead of cutting a long briefing short. Discord never parses mentions,
  so third-party text cannot ping anyone (#141).
- Each page of herald.day, in each language, now shares its own 1200 × 630 Open Graph card,
  with its headline in its language and a localized alt text that describes it, instead of one
  English 1280 × 640 card for all. `scripts/og-cards.sh` regenerates them (#135).

## [0.3.3-beta] - 2026-12-01

Patch beta: large runs no longer run out of HTTP connections, and calendars and delivery no
longer depend on the source fetch.

### Added
- The project site is ready for search and sharing: a title and description per page and
  language, Twitter card tags, JSON-LD structured data, `robots.txt`, a `sitemap.xml` with
  hreflang alternates, a favicon set with `site.webmanifest`, and a `404.html` in all six
  languages (#127).

### Changed
- The project site moved to its own domain, https://herald.day. The old
  `felipebossolani.github.io/herald` address redirects there (#125).

### Fixed
- Large runs (~1300 sources) no longer use up the HTTP connection pool. Fetching is bounded by
  the new `sources.rate_limit.max_concurrency` (default 64), which also sizes the pool, so
  requests no longer fail with `PoolTimeout`. A source's timeout starts only once it is
  fetching (#123).
- Calendars and notifiers use their own HTTP client, so a heavy fetch can no longer make the
  Upcoming section or delivery fail (#123).
- Calendar, enrichment and source failures log the exception type (for example
  `PoolTimeout:`), not an empty message (#123).

## [0.3.2-beta] - 2026-12-01

Patch beta: validating sources no longer rewrites the catalog files.

### Fixed
- `herald sources validate` (and `sources health --apply`) save results in place: comments, key
  order and quoting in `sources/*.yaml` are kept and only the changed validator fields are
  rewritten. A note is replaced only when the status changes or the entry has none, pinned
  entries keep their status, note and `pinned` flag, and pinned sources that validate `ok` again
  are listed for review instead of being unpinned (#117).

## [0.3.1-beta] - 2026-12-01

Patch beta: the site language switcher becomes a menu, more official feeds and calendar
coverage for central banks and statistics offices.

### Added
- `ine_pt` calendar provider: Portuguese CPI, GDP, employment and trade-turnover release dates
  from INE Portugal's official iCalendar (#109).
- `central_banks` calendar ids `ecb` (covers the euro-area national central banks), `cbi`
  (Iceland), `nbu` (Ukraine) and `bccr` (Costa Rica) (#114).
- Official feeds found on re-probe for Norges Bank, the Czech National Bank, Statistics Poland,
  the Hungarian statistics office (KSH), INE Portugal and Statistics Iceland (#109, #114).

### Changed
- Remaining statistics offices checked for a machine-readable release calendar (INE Chile, DANE,
  INEI, GUS, KSH, INS; Destatis and Istat rechecked); results documented in
  `docs/configuration.md` (#109).
- Site: the language switcher is a native disclosure menu at every width: a globe, the current
  language (code on narrow screens, full name on wide ones) and a menu listing every language by
  name and code, with no script (#113).

## [0.3.0-beta] - 2026-11-30

Third beta (epic #70): briefings in six languages, sources read in any language, and coverage of
every country in Latin America and Europe plus Canada and Oceania. The catalog grows to about
2,230 sources (about 1,240 fetched with every category on) and 40 categories in nine regions plus
topics.

### Breaking changes
- `herald history` and the MCP tool `herald_history_search` return `texts`
  (`{language: {headline, summary}}`) instead of `headline_pt`/`headline_en`/`summary_pt`/
  `summary_en`. The history database is migrated in place on first open; back up `data/` before
  upgrading (#99).
- The failed-run alert (and the webhook `run.failed` title) is written in each channel's first
  language instead of English (#99).
- `digest.profile_order` is now `digest.section_order`. The old key is still read as a deprecated
  alias and logs a one-time warning; rename it in `config.json` (#79).

### Added
- Briefings in Spanish, French, Italian and German (`output.languages`: `es`, `fr`, `it`,
  `de`), alongside pt-BR and English, which stay the default. Labels, dates, categories,
  regions, the site, email, push and bot replies are translated; unknown language codes are
  rejected; the run report shows the enrichment calls per story (#58).
- Canada region (`canada`, shortcut `ca`): `ca-politics` and `ca-economy`, with English and
  French sources in `sources/canada.yaml`, including the Bank of Canada, Statistics Canada and
  government releases (#62).
- Oceania region (`oceania`): `oceania-politics`, `oceania-economy`, with Australian national and
  state press, RBA, ASX news, New Zealand press and government releases, and Pacific outlets from
  Fiji, Samoa, Tonga and Solomon Islands (`sources/oceania.yaml`); Australian and New Zealand
  entries of `sources/apac.yaml` also feed it (#63).
- Sources: every South American country, in `sources/latam-south.yaml` routed to the `latam-*`
  categories (Venezuela, Ecuador, Bolivia, Paraguay, Guyana, Suriname, plus more outlets from
  Argentina, Chile, Colombia, Peru and Uruguay) (#60).
- Mexico, Central America and the Caribbean sources in `sources/latam-central.yaml`,
  routed to the `latam-*` profiles: more Mexican outlets, plus Guatemala, Belize, Honduras,
  El Salvador, Nicaragua, Costa Rica, Panama, Cuba, the Dominican Republic, Puerto Rico,
  Jamaica, Haiti and Trinidad and Tobago (#61).
- Sources: `sources/europe-fr-it.yaml` covers France, Belgium, Luxembourg, Switzerland, Monaco,
  Italy, Malta, San Marino and the Vatican in the local languages, with central banks, statistics
  offices and government releases, routed to the `eu-*` profiles (#64).
- Germany, Austria, Liechtenstein and Netherlands coverage in `sources/europe-de-nl.yaml`:
  national and regional press in German and Dutch, tech press, the Bundesbank, DNB, CBS, FMA
  Austria, WIFO and government releases, routed to the `eu-*` profiles (#65).
- Source coverage for Spain, Portugal, Andorra, Ireland and the United Kingdom in
  `sources/europe-iberia-uk.yaml`: regional and national press, Catalan-language outlets,
  ONS, the FCA, HM Treasury, GOV.UK and the Portuguese government, routed to the
  `eu-*` profiles (#66).
- Nordic and Baltic coverage: `sources/europe-nordic-baltic.yaml` with national press in the
  local languages, English editions, central banks and statistics offices of Denmark, Sweden,
  Norway, Finland, Iceland, Estonia, Latvia and Lithuania, routed to the `eu-*` profiles (#67).
- Central and Eastern Europe coverage: `sources/europe-central-east.yaml` with national press,
  business outlets, central banks and statistics offices of Poland, Czechia, Slovakia, Hungary,
  Romania, Bulgaria, Slovenia, Croatia, Ukraine and Moldova, plus independent Belarusian outlets
  in exile, routed to the `eu-*` profiles (#68).
- Western Balkans, Greece and Cyprus sources in `sources/europe-southeast.yaml`, routed to the
  `eu-*` profiles (#69).
- Sports coverage for Latin America, Canada, Australia and New Zealand and every European
  country, plus tennis, cycling and motorsport, in `sources/sports-world.yaml`, with the new
  `latam-sports` and `oceania-sports` categories; Canadian outlets go to `us-sports` (#87).
- Regional tech and startup press in `sources/tech-regional.yaml`: European national tech
  press in local languages, Latin American, Canadian, Australian and New Zealand tech and startup
  outlets, routed to `global-tech-ai`, `startups-vc`, `latam-tech` and `apac-tech`, with
  Australian and New Zealand startup press also in `oceania-economy` (#89).
- Calendars: `central_banks` (rate decisions of Banxico, BCCh, BanRep, BCRP, Bank of Canada,
  RBA, RBNZ, Bank of England, Riksbank, Norges Bank, SNB, NBP, CNB, MNB and BNR from
  `calendars.central_bank_dates`, linked to each bank's official calendar) and `ons` (UK CPI,
  GDP, labour market and retail sales release dates from the official ONS API) (#88).
- Calendars: `statcan`, `ine_es` and `czso` (CPI, GDP, labour market and retail release dates
  from the official Statistics Canada JSON schedule and the INE Spain and CZSO iCalendar feeds),
  off by default; offices with no machine-readable calendar are listed in
  `docs/configuration.md` (#101).
- READMEs in Spanish (`README.es.md`), French (`README.fr.md`), Italian (`README.it.md`) and
  German (`README.de.md`), linked from the language switcher of every README (#80, #81, #82,
  #83).
- Project site in Spanish, French, Italian and German (`site/es/`, `site/fr/`, `site/it/`,
  `site/de/`), a six-language switcher and hreflang alternates on every page, localized copy
  buttons, and the 0.3 features (six briefing languages, sources in any language, Canada and
  Oceania) on the home and how-it-works pages (#84).
- Site: a copy button on every code block.

### Changed
- Sources in any language: profile `keyword_languages` keeps English/Portuguese keywords from
  down-ranking items in other languages, translated headlines that share names or numbers
  cluster across languages, and the scoring prompt judges content, not language (#59).
- The `latam-*` and `eu-*` profile rubrics name every covered country (all of Latin America and
  the Caribbean, all of Europe) and judge a story from a small country by its reach, so it scores
  on regional impact, markets, elections or central-bank moves without lowering the bar (#94).
- The history store keeps the headline and summary of every output language (`texts_json`) and
  searches across all of them; old stories stay searchable after the migration (#99).
- The `herald notify preview --sample` briefing is written in all six output languages (#99).
- Site: the language switcher shows short codes (EN PT ES FR IT DE) on one line below 60rem and
  full names on wider screens; screen readers always hear the full name (#103).
- GitHub Actions moved off the deprecated Node.js 20 runtime: `checkout` v7, `cache` v6,
  `upload-artifact` v7, `configure-pages` v6, `upload-pages-artifact` v5, `deploy-pages` v5,
  `setup-uv` v10.4.0 and the Docker actions (`setup-buildx` v4, `login` v4, `metadata` v6,
  `build-push` v7) (#56).
- `docs/sources-report.md` regenerated for the new catalog; headline figures updated in the
  READMEs, docs and site (#85).

### Fixed
- The history store opens cleanly when another process migrated it first (#99).
- Catalog hygiene in the new source files: YAML aliases expanded, duplicate entries and
  unverified 403 feed URLs dropped, a clashing source id renamed, and `oceania-sports` placed in
  the Oceania region.
- Site: code blocks use the standard copy icon instead of a text button.

## [0.2.0-beta] - 2026-11-30

Second beta (epic #22): agent integrations, eight new delivery channels, three new regions and
the topic categories, a project site and a hardened release process.

### Agents and webhooks
- Generic agent webhook with the versioned `herald.event/v1` envelope (JSON Schema in
  `docs/schemas/herald-event-v1.json`), `briefing.published` and `run.failed` events, stable
  `id` for dedupe, per-target `events`, HMAC / bearer / static-header auth, `format` or a JSON
  `template`, and retries with backoff. `herald dev sink` is a local receiver (#25, closes #1).
- Webhook `auth.type: "standard-webhooks"` (`whsec_` secret) so OpenBot routines and Hermes
  routes accept Herald's events, and per-target `max_body_bytes` with a section-boundary
  `markdown` fallback (#33, closes #30).
- Agent platform recipes for MCP pull and webhook push in `docs/integrations/`, with tests that
  parse every snippet (#29, closes #2).

### Channels
- WhatsApp through the official Cloud API (#26, closes #4).
- Matrix on any homeserver: HTML `formatted_body`, split under the event limit, idempotent
  transaction ids, run-failure alerts (#37, closes #9).
- Phone push through ntfy (ntfy.sh or self-hosted) and Pushover: top headlines and a link to the
  day's page (#39, closes #10).
- Microsoft Teams (`teams`) through a Workflows webhook with Adaptive Cards; retired Office 365
  connector URLs are refused with a hint (#42, closes #6).
- Google Chat (`google_chat`) through a space webhook with `cardsV2`, one thread per day
  (#43, closes #7).
- Email: branded HTML template with plain-text alternative, `transport: "resend"` next to SMTP,
  one-click unsubscribe over HTTPS, bounce handling, and a deliverability guide in
  `docs/email.md` (#38, closes #5).
- Interactive Telegram bot (`herald bot telegram`): subscribe with double opt-in, follow
  categories, `/today`, `/lang`, `/privacy`, `/export`, `/delete`; with `"subscribers": true`
  each subscriber gets only the categories they follow (#35, closes #3).
- `herald notify preview` prints what each channel would send (latest briefing, `--sample` or
  `--alert`), redacted and offline (#40, closes #28).
- `herald notify send` delivers the same selection for real, and `scripts/e2e-local.sh` with
  `docker-compose.e2e.yml` checks email, Matrix, ntfy and both signed webhooks end to end
  against local stand-ins; release checklist in `docs/release-checklist.md` (#46).

### Coverage and categories
- Brazilian regional outlets and state-level official sources (`sources/br-regional.yaml`), a
  `state` tag per entry and `sources.states` to follow only chosen states (#36, closes #15).
- Topic categories across regions (`sources/topics.yaml`, group `topics`): `science`, `health`,
  `climate-energy`, `culture` and `startups-vc`, each with its own scoring rubric
  (#41, closes #16).
- Asia-Pacific region (`apac`): `apac-economy`, `apac-tech`, `apac-politics` (#44, closes #13).
- Middle East and Africa region (`mea`): `mea-geopolitics`, `mea-economy`, `mea-fintech`
  (#47, closes #14).
- Latin America region (`latam`): `latam-economy`, `latam-politics`, `latam-tech`, with a
  `spectrum` label on politics sources (#48, closes #12).
- The catalog grows to about 1,090 sources (about 690 fetched with every category on) and 34
  categories in seven regions plus topics and sports.
- GDELT is serialized with `Retry-After`, a bounded queue wait and retries that fit the budget;
  Cloudflare-challenged and 403 feeds are marked `blocked` or `dead` (#23, closes #17).
- Brotli responses are decoded (`httpx[brotli]`).

### Site, brand and docs
- Brand identity v1: logo, lockup with light/dark variants in both READMEs, and a test that
  keeps the SVGs valid and on-palette (#24, closes #18).
- Static site with HTML pages and RSS 2.0, Atom 1.0 and JSON Feed 1.1 per language
  (#27, closes #11).
- Project site in English and Brazilian Portuguese (`site/`), deployed with the briefings and
  feeds to GitHub Pages by `.github/workflows/pages.yml` (#34, closes #20).
- READMEs become a short front page (sample briefing, channels, Docker quick start); the
  reference moves to `docs/`. `CONTRIBUTING.md`, issue templates and a pull request template; a
  test checks that both READMEs have matching headings and working relative links
  (#50, closes #19).

### Operations and security
- A moving `:beta` image tag is published, and the quick start uses it (#51).
- Secret scanning: gitleaks in CI (pinned, checksum-verified), pre-commit and pre-push hooks,
  and a test-gate check with Herald-specific rules; test secrets are generated at runtime
  (#52, closes #49; also #45).
- Test fixes: the GDELT parse test is pinned to the fixture's recorded time (#32).

### Breaking changes
- The webhook body is now the `herald.event/v1` envelope. The old top-level fields moved under
  `data`, and stories are grouped in `data.sections[].stories` (the per-story `profile` is the
  section's `profile`). Set `"format": "markdown"` or a `template` if your receiver wants a
  simpler body (#25).
- Webhooks now receive `run.failed` events by default (before, only with `"alerts": true`).
  Set `"events": ["briefing.published"]` to keep the old behavior (#25).
- `url` + `secret` configs keep working: a top-level `secret` still means HMAC signing with the
  same `X-Herald-Signature` header.

## [0.1.0-beta] - 2026-11-30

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
- About 670 catalogued sources (Brazil, US, Europe, global, sports), about 470 fetched with every
  category on. Plugins: RSS, Hacker News, Google News, Reddit, Lobsters, GitHub, GDELT, HTML
  lists, gov.br, official data and economic calendars.
- 20 categories (profiles) in four regions plus sports; chosen in `herald init` and changed
  with `herald categories`.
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
- Telegram, email (double opt-in, LGPD export and erasure), Slack, Discord, signed webhook,
  static site.
- An alert goes to the chat channels when a run fails, including a run where the AI provider
  answers no calls.
- MCP server (`herald-mcp`) with tools for bots (briefing, history search, categories) and for
  agents (each pipeline stage); stdio, or streamable HTTP with a bearer token.

### Operations
- Docker image (runtime and an isolated test stage), GitHub Actions CI, an opt-in daily
  workflow for API-key providers, cron recipe for subscription providers.
- READMEs in English and Brazilian Portuguese.

[Unreleased]: https://github.com/felipebossolani/herald/compare/v0.5.0-beta...HEAD
[0.5.0-beta]: https://github.com/felipebossolani/herald/compare/v0.4.3-beta...v0.5.0-beta
[0.4.3-beta]: https://github.com/felipebossolani/herald/compare/v0.4.2-beta...v0.4.3-beta
[0.4.2-beta]: https://github.com/felipebossolani/herald/compare/v0.4.1-beta...v0.4.2-beta
[0.4.1-beta]: https://github.com/felipebossolani/herald/compare/v0.4.0-beta...v0.4.1-beta
[0.4.0-beta]: https://github.com/felipebossolani/herald/compare/v0.3.10-beta...v0.4.0-beta
[0.3.10-beta]: https://github.com/felipebossolani/herald/compare/v0.3.9-beta...v0.3.10-beta
[0.3.9-beta]: https://github.com/felipebossolani/herald/compare/v0.3.8-beta...v0.3.9-beta
[0.3.8-beta]: https://github.com/felipebossolani/herald/compare/v0.3.7-beta...v0.3.8-beta
[0.3.7-beta]: https://github.com/felipebossolani/herald/compare/v0.3.6-beta...v0.3.7-beta
[0.3.6-beta]: https://github.com/felipebossolani/herald/compare/v0.3.5-beta...v0.3.6-beta
[0.3.5-beta]: https://github.com/felipebossolani/herald/compare/v0.3.4-beta...v0.3.5-beta
[0.3.4-beta]: https://github.com/felipebossolani/herald/compare/v0.3.3-beta...v0.3.4-beta
[0.3.3-beta]: https://github.com/felipebossolani/herald/compare/v0.3.2-beta...v0.3.3-beta
[0.3.2-beta]: https://github.com/felipebossolani/herald/compare/v0.3.1-beta...v0.3.2-beta
[0.3.1-beta]: https://github.com/felipebossolani/herald/compare/v0.3.0-beta...v0.3.1-beta
[0.3.0-beta]: https://github.com/felipebossolani/herald/compare/v0.2.0-beta...v0.3.0-beta
[0.2.0-beta]: https://github.com/felipebossolani/herald/compare/v0.1.0-beta...v0.2.0-beta
[0.1.0-beta]: https://github.com/felipebossolani/herald/releases/tag/v0.1.0-beta
