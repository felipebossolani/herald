<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/lockup-dark.svg">
    <img src="docs/brand/lockup.svg" alt="Herald" width="300">
  </picture>
</p>

<h3 align="center">Die Nachrichten, bevor der Kaffee kalt wird.</h3>

<p align="center">Herald liest Hunderte Quellen, damit Sie nur eine Seite lesen müssen.</p>

<p align="center">
  <a href="https://github.com/felipebossolani/herald/actions/workflows/ci.yml"><img src="https://github.com/felipebossolani/herald/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/felipebossolani/herald/releases"><img src="https://img.shields.io/github/v/tag/felipebossolani/herald?sort=semver&label=release&color=1a1a1a" alt="Release"></a>
  <a href="https://github.com/felipebossolani/herald/pkgs/container/herald"><img src="https://img.shields.io/badge/image-ghcr.io-1a1a1a?logo=docker&logoColor=white" alt="Docker-Image auf GHCR"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1a1a1a" alt="MIT-Lizenz"></a>
  <a href="https://herald.day/de/"><img src="https://img.shields.io/badge/site-herald.day-e2572b" alt="Website"></a>
  <a href="https://herald.day/docs/"><img src="https://img.shields.io/badge/docs-herald.day%2Fdocs-1a1a1a" alt="Dokumentation"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.pt-BR.md">Português</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <b>Deutsch</b></p>

Herald ist ein quelloffenes tägliches Briefing, das auf Ihrem eigenen Rechner läuft. Jeden Morgen
liest es Nachrichtenseiten, Newsletter und amtliche Daten, behält, was für Ihre Kategorien zählt,
und liefert eine kurze Seite mit allen Quellen, standardmäßig auf brasilianischem Portugiesisch
und auf Englisch, auf Wunsch auch in zehn weiteren Sprachen, von Spanisch und Deutsch
bis Japanisch und Koreanisch ([output languages](docs/configuration.md#output-languages)).

**[Lesen Sie ein echtes Briefing](https://herald.day/sample/)** (auf Englisch), bevor Sie etwas
installieren: ein fester Tag, so wie Herald ihn geschrieben hat.

## So sieht ein Morgen aus

> **Herald — Montag, 30. November 2026**<br>
> <sub>4 Meldungen, ausgewählt aus 4.112 Beiträgen von 262 Quellen.</sub>
>
> **WIRTSCHAFT BRASILIEN**
>
> **Arbeitslosigkeit sinkt im Quartal bis Oktober auf 5,1 %**<br>
> Laut der PNAD-Erhebung des IBGE lag die Arbeitslosenquote in den drei Monaten bis Oktober bei
> 5,1 %, 0,2 Punkte unter dem Quartal bis Juli und 0,4 Punkte unter dem Vorjahr. Die
> Unterbeschäftigung lag bei 12,7 %.<br>
> ***Warum es zählt:*** Ein enger Arbeitsmarkt ist einer der Faktoren, die der Copom abwägt, wenn
> er entscheidet, wie lange die Zinsen hoch bleiben.<br>
> <sub>Quellen: [IBGE](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/48778-pnad-continua-taxa-de-desocupacao-e-de-5-1-e-taxa-de-subutilizacao-e-de-12-7-no-trimestre-encerrado-em-outubro.html)</sub>
>
> **REGULIERUNG USA**
>
> **SEC hebt die Schwellenwerte für kleine Fonds und Vermögensverwalter an**<br>
> Eine endgültige Regel modernisiert die Definitionen der „kleinen Einheit“ nach dem Regulatory
> Flexibility Act: höhere Vermögensschwellen mit künftiger Inflationsanpassung und kein
> Gesamtvermögenstest mehr für Vermögensverwalter.<br>
> ***Warum es zählt:*** Diese Definitionen bestimmen, welche Firmen eine eigene
> Folgenabschätzung erhalten, wenn die SEC neue Regeln erlässt.<br>
> <sub>Quellen: [Federal Register](https://www.federalregister.gov/documents/2026/11/06/2026-22741/amendments-to-the-small-business-and-small-organization-definitions-for-investment-companies-and)</sub>
>
> **TERMINE**
>
> Mi 2.12. · IBGE: BIP, drittes Quartal<br>
> Mi 9.12. · FOMC-Sitzung beginnt (Entscheidung am 10.12.)<br>
> Fr 11.12. · IBGE: IPCA-Inflation, November

<sub>Ein Auszug aus der Beispielausgabe auf der [Website](https://herald.day/de/),
von Hand gesetzt aus den aufgezeichneten Daten der Herald-Testsuite. Es ist kein echter Lauf.</sub>

## Wo Herald Sie erreicht

Schalten Sie so viele der 12 Kanäle ein, wie Sie möchten; jeder wählt seine eigenen Sprachen.

- **Chat**: [Telegram](docs/channels.md#telegram-in-five-minutes) (dazu ein [Bot für Abonnenten](docs/channels.md#telegram-bot-for-subscribers)) · [WhatsApp](docs/channels.md#whatsapp-official-cloud-api) (offizielle Cloud API) · [Slack](docs/channels.md#slack-and-discord) · [Discord](docs/channels.md#slack-and-discord) · [Microsoft Teams](docs/channels.md#microsoft-teams-workflows-webhook) · [Google Chat](docs/channels.md#google-chat-space-webhook) · [Matrix](docs/channels.md#matrix)
- **Smartphone**: [ntfy](docs/channels.md#phone-push-ntfy-and-pushover) · [Pushover](docs/channels.md#phone-push-ntfy-and-pushover)
- **Postfach**: [E-Mail](docs/channels.md#email-subscribers) an bestätigte Abonnenten, über SMTP oder Resend
- **Web**: [Statische Website mit RSS, Atom und JSON Feed](docs/channels.md#static-site-and-feeds) · [signierter JSON-Webhook](docs/channels.md#webhook-for-agents)
- **Agenten**: Der Server [`herald-mcp`](docs/mcp.md) gibt Agenten und Chatbots das Briefing, die Archivsuche und jede Stufe der Pipeline, mit [Rezepten](docs/integrations/README.md) für Claude, OpenClaw, Hermes, OpenBot und n8n

## Warum Herald

- **Brasilien zuerst, die Welt auch.** 52 Kategorien zu Brasilien, Lateinamerika, den USA,
  Europa, dem asiatisch-pazifischen Raum, Ozeanien, dem Nahen Osten und Afrika, Kanada und der
  Welt, dazu Themen wie Wissenschaft, Gesundheit, Klima, Cybersicherheit, Verteidigung, Kultur,
  Videospiele und Reisen. Rund 2.900 Quellen sind katalogisiert,
  von Redaktionen bis zu BCB, IBGE, CVM, der SEC und der Fed; rund 1.580 davon werden standardmäßig
  abgerufen.
- **Jede Meldung einmal, mit ihren Quellen.** Dieselbe Geschichte aus zwanzig Medien wird zu
  einem Eintrag. Die Links setzt der Code, nie das Modell, deshalb kann es keine Quelle erfinden.
- **Ihr Rechner.** Ein Job, kein Server: Er läuft im Morgengrauen, liefert und beendet sich. Keine
  Telemetrie, keine Konten; Abonnentendaten bleiben in einer lokalen Datenbank unter Ihrer
  Kontrolle.
- **Ihr KI-Abo oder API-Schlüssel.** Nutzen Sie Ihr Claude- oder ChatGPT-Abo über die
  unveränderte CLI, bei der Sie bereits angemeldet sind, mit allen Tools abgeschaltet; einen
  API-Schlüssel (Anthropic, OpenAI, Gemini, OpenRouter, OpenCode); ein lokales Ollama-Modell;
  oder gar kein Modell. Ein vollständiger Lauf mit API-Schlüsseln kostet deutlich unter 1 US$.
- **Verlage zuerst.** Herald folgt robots.txt bei jeder Weiterleitung und hält Ratenlimits ein.
  Eine Paywall umgeht es nie: Eine Quelle hinter einer Paywall liefert Schlagzeile und Vorspann,
  mehr nicht.
- **Open Source.** MIT-lizenziert, © Felipe Bossolani.

## Schnellstart

**Mit einem KI-Agenten.** Fügen Sie diese Zeile in Claude Code, Codex, Gemini CLI oder einen
anderen Coding-Agenten ein, der Befehle ausführen kann. Er stellt ein paar Fragen, richtet
alles ein und überlässt Ihnen die Schlüssel ([so funktioniert es](docs/install-with-an-agent.md)):

```text
Install Herald on this machine: run curl -fsSL https://herald.day/install.md and follow it step by step.
```

**Von Hand.** Sie brauchen nur Docker. Richten Sie einmal einen Ordner für Ihre Konfiguration ein:

```bash
mkdir -p herald/data && cd herald
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/config.example.json > config.json
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/.env.example > .env
alias herald='docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta'
```

Dann drei Befehle:

```bash
herald init        # KI-Anbieter und Kategorien wählen; den Schlüssel des Anbieters in .env eintragen
herald --dry-run   # erstellt das heutige Briefing in data/briefings/ und versendet nichts
herald             # der echte Lauf: liefert an die Kanäle, die Sie eingeschaltet haben
```

Noch kein Schlüssel? Wählen Sie `none` in `herald init`: Sie erhalten ein Briefing aus dem Text
der Feeds, ganz ohne Modell. Die Meldungen bleiben in der Sprache ihrer Quelle, unübersetzt:
nur die Abschnittstitel folgen der Sprache des Briefings. Um ein Claude- oder ChatGPT-Abo zu nutzen, installieren Sie Herald
stattdessen aus dem Quellcode mit uv (siehe
[Getting started](docs/getting-started.md#install-from-source)).

## Nächste Schritte

Die Referenzdokumentation ist auf **[herald.day/docs](https://herald.day/docs/)** veröffentlicht und liegt in `docs/`, auf Englisch; die Übersetzung ins brasilianische Portugiesisch steht auf [herald.day/pt/docs](https://herald.day/pt/docs/) und in `docs/pt-BR/`.

| Anleitung | Inhalt |
|---|---|
| [Getting started](docs/getting-started.md) | Wie ein Lauf funktioniert, Installation mit Docker und aus dem Quellcode, alle Befehle |
| [Install with an agent](docs/install-with-an-agent.md) | Der einzeilige Prompt, was der Agent fragt und tut, was er nie tut |
| [Configuration](docs/configuration.md) | Kategorien, Umfang des Briefings, Watchlists, der Terminblock, die Referenz zu `config.json` |
| [AI providers](docs/providers.md) | API-Schlüssel, lokale Modelle, Claude- und ChatGPT-Abos, `claude setup-token` |
| [Channels](docs/channels.md) | Einrichtung jedes Kanals, Tests ohne Konto, Fehlerbenachrichtigungen |
| [Scheduling](docs/scheduling.md) | cron, Docker, GitHub Actions |
| [Sources](docs/sources.md) | Der Katalog, eine Quelle hinzufügen, Plugin-Typen, API-Zugangsdaten, Zustand der Quellen |
| [MCP server](docs/mcp.md) und [Integrationen](docs/integrations/README.md) | Herald in Agenten und Chatbots |
| [Development](docs/development.md) | Tests in Docker, die lokale End-to-End-Umgebung, Releases |

Außerdem: [Architektur](docs/architecture.md) · [Datenschutz und LGPD](docs/privacy.md) ·
[Quellenbericht](docs/sources-report.md) · [Marke](docs/brand/README.md) ·
[Changelog](CHANGELOG.md)

## Mitwirken

Issues und Pull Requests sind willkommen. Bei allem, was über eine kleine Korrektur hinausgeht,
eröffnen Sie bitte zuerst ein Issue, damit wir uns auf den Ansatz einigen können.
[`CONTRIBUTING.md`](CONTRIBUTING.md) erklärt, wie Sie die Tests in Docker ausführen und welche
Regeln für jede Änderung gelten.

## Lizenz

MIT © Felipe Bossolani
