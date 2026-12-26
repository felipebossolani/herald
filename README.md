<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/lockup-dark.svg">
    <img src="docs/brand/lockup.svg" alt="Herald" width="300">
  </picture>
</p>

<h3 align="center">The news, before the coffee cools.</h3>

<p align="center">Herald reads hundreds of sources so you can read one page.</p>

<p align="center">
  <a href="https://github.com/felipebossolani/herald/actions/workflows/ci.yml"><img src="https://github.com/felipebossolani/herald/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/felipebossolani/herald/releases"><img src="https://img.shields.io/github/v/tag/felipebossolani/herald?sort=semver&label=release&color=1a1a1a" alt="Release"></a>
  <a href="https://github.com/felipebossolani/herald/pkgs/container/herald"><img src="https://img.shields.io/badge/image-ghcr.io-1a1a1a?logo=docker&logoColor=white" alt="Docker image on GHCR"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1a1a1a" alt="MIT license"></a>
  <a href="https://herald.day/"><img src="https://img.shields.io/badge/site-herald.day-e2572b" alt="Website"></a>
  <a href="https://herald.day/docs/"><img src="https://img.shields.io/badge/docs-herald.day%2Fdocs-1a1a1a" alt="Documentation"></a>
</p>

<p align="center"><b>English</b> · <a href="README.pt-BR.md">Português</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.de.md">Deutsch</a></p>

Herald is an open-source daily briefing that runs on your own machine. Every morning it reads
news sites, newsletters and official data, keeps what matters for the categories you follow, and
delivers one short page, with every source attached, in Brazilian Portuguese and English by
default, or in ten other languages, from Spanish and German to Japanese and Korean
([output languages](docs/configuration.md#output-languages)).

**[Read a real briefing](https://herald.day/sample/)** before you install anything: one fixed day,
as Herald wrote it.

## What a morning looks like

> **Herald — Monday, November 30, 2026**<br>
> <sub>4 stories selected from 4,112 items across 262 sources.</sub>
>
> **BRAZIL ECONOMY**
>
> **Unemployment falls to 5.1% in the quarter to October**<br>
> IBGE's PNAD survey put the jobless rate at 5.1% in the three months to October, down 0.2 point
> from the quarter to July and 0.4 point from a year earlier. Underutilization stood at 12.7%.<br>
> ***Why it matters:*** A tight labour market is one of the pressures the Copom weighs when it
> decides how long to keep rates high.<br>
> <sub>Sources: [IBGE](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/48778-pnad-continua-taxa-de-desocupacao-e-de-5-1-e-taxa-de-subutilizacao-e-de-12-7-no-trimestre-encerrado-em-outubro.html)</sub>
>
> **US REGULATORY**
>
> **SEC raises the thresholds that define small funds and advisers**<br>
> A final rule modernizes the "small entity" definitions used under the Regulatory Flexibility
> Act: higher asset thresholds with future inflation adjustments, and no total-assets test for
> advisers.<br>
> ***Why it matters:*** These definitions decide which firms get a tailored impact analysis when
> the SEC writes new rules.<br>
> <sub>Sources: [Federal Register](https://www.federalregister.gov/documents/2026/11/06/2026-22741/amendments-to-the-small-business-and-small-organization-definitions-for-investment-companies-and)</sub>
>
> **UPCOMING**
>
> Wed Dec 2 · IBGE: GDP, third quarter<br>
> Wed Dec 9 · FOMC meeting begins (decision Dec 10)<br>
> Fri Dec 11 · IBGE: IPCA inflation, November

<sub>An excerpt of the sample edition on the [website](https://herald.day/),
set by hand from the recorded data in Herald's test suite. It is not a real run.</sub>

## Where it reaches you

Turn on as many of the 12 channels as you like; each one picks its own languages.

- **Chat**: [Telegram](docs/channels.md#telegram-in-five-minutes) (plus a [bot for subscribers](docs/channels.md#telegram-bot-for-subscribers)) · [WhatsApp](docs/channels.md#whatsapp-official-cloud-api) (official Cloud API) · [Slack](docs/channels.md#slack-and-discord) · [Discord](docs/channels.md#slack-and-discord) · [Microsoft Teams](docs/channels.md#microsoft-teams-workflows-webhook) · [Google Chat](docs/channels.md#google-chat-space-webhook) · [Matrix](docs/channels.md#matrix)
- **Phone**: [ntfy](docs/channels.md#phone-push-ntfy-and-pushover) · [Pushover](docs/channels.md#phone-push-ntfy-and-pushover)
- **Inbox**: [Email](docs/channels.md#email-subscribers) to confirmed subscribers, over SMTP or Resend
- **Web**: [Static site with RSS, Atom and JSON Feed](docs/channels.md#static-site-and-feeds) · [signed JSON webhook](docs/channels.md#webhook-for-agents)
- **Agents**: The [`herald-mcp`](docs/mcp.md) server gives agents and chat bots the briefing, history search and every pipeline stage, with [recipes](docs/integrations/README.md) for Claude, OpenClaw, Hermes, OpenBot and n8n

## Why Herald

- **Brazil first, the world too.** 52 categories across Brazil, Latin America, the US, Europe,
  Asia-Pacific, Oceania, the Middle East and Africa, Canada and the world, plus topics such as
  science, health, climate, cybersecurity, defense, culture, games and travel. About 2,230 sources are catalogued, from newsrooms to BCB, IBGE,
  CVM, the SEC and the Fed; about 1,220 of them are fetched by default.
- **Each story once, with its sources.** The same story told by twenty outlets becomes one
  entry. Links are attached by code, never written by the model, so it cannot invent a source.
- **Your machine.** A job, not a server: it runs at dawn, delivers and exits. No telemetry, no
  accounts; subscriber data stays in a local database you control.
- **Your AI subscription or API key.** Use your Claude or ChatGPT subscription through the
  unmodified CLI you already signed in to, with every tool switched off; an API key (Anthropic, OpenAI, Gemini, OpenRouter,
  OpenCode); a local Ollama model; or no model at all. A full run with API keys costs well under
  US$ 1.
- **Publishers first.** Herald follows robots.txt on every redirect and respects rate limits. It
  never gets past a paywall: a paywalled source gives a headline and a lede, nothing more.
- **Open source.** MIT licensed, © Felipe Bossolani.

## Quick start

**With an AI agent.** Paste this line into Claude Code, Codex, Gemini CLI or any other
coding agent that can run commands. It asks a few questions, sets everything up and leaves
the keys to you ([how it works](docs/install-with-an-agent.md)):

```text
Install Herald on this machine: run curl -fsSL https://herald.day/install.md and follow it step by step.
```

**By hand.** All you need is Docker. Set up a folder for your config once:

```bash
mkdir -p herald/data && cd herald
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/config.example.json > config.json
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/.env.example > .env
alias herald='docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta'
```

Then three commands:

```bash
herald init        # choose the AI provider and your categories; put the provider's key in .env
herald --dry-run   # builds today's briefing in data/briefings/ and sends nothing
herald             # the real run: delivers to the channels you turned on
```

No key yet? Choose `none` in `herald init`: you get a briefing built from the feed text, with no
model at all. Its stories stay in their source's language, untranslated: only the headings
follow the briefing language. To use a Claude or ChatGPT subscription, install from source with uv instead (see
[Getting started](docs/getting-started.md#install-from-source)).

## Next steps

The full reference documentation is at **[herald.day/docs](https://herald.day/docs/)**, and in Brazilian Portuguese at [herald.day/pt/docs](https://herald.day/pt/docs/); the same guides live in `docs/` and `docs/pt-BR/`.

| Guide | What is in it |
|---|---|
| [Getting started](docs/getting-started.md) | How a run works, Docker and source installs, every command |
| [Install with an agent](docs/install-with-an-agent.md) | The one-line prompt, what the agent asks and does, what it never does |
| [Configuration](docs/configuration.md) | Categories, briefing size, watchlists, the upcoming section, the `config.json` reference |
| [AI providers](docs/providers.md) | API keys, local models, Claude and ChatGPT subscriptions, `claude setup-token` |
| [Channels](docs/channels.md) | Setting up each channel, testing one without an account, failure alerts |
| [Scheduling](docs/scheduling.md) | cron, Docker, GitHub Actions |
| [Sources](docs/sources.md) | The catalog, adding a source, plugin types, API credentials, source health |
| [MCP server](docs/mcp.md) and [integrations](docs/integrations/README.md) | Herald inside agents and chat bots |
| [Development](docs/development.md) | Tests in Docker, the local end-to-end harness, releases |

Also: [architecture](docs/architecture.md) · [privacy and LGPD](docs/privacy.md) ·
[sources report](docs/sources-report.md) · [brand](docs/brand/README.md) ·
[changelog](CHANGELOG.md)

## Contributing

Issues and pull requests are welcome. Open an issue first for anything bigger than a small fix,
so we can agree on the approach. [`CONTRIBUTING.md`](CONTRIBUTING.md) explains how to run the
tests in Docker and the rules every change follows.

## License

MIT © Felipe Bossolani
