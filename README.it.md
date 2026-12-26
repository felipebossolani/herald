<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/lockup-dark.svg">
    <img src="docs/brand/lockup.svg" alt="Herald" width="300">
  </picture>
</p>

<h3 align="center">Le notizie, prima che il caffè si raffreddi.</h3>

<p align="center">Herald legge centinaia di fonti perché a te basti leggerne una pagina.</p>

<p align="center">
  <a href="https://github.com/felipebossolani/herald/actions/workflows/ci.yml"><img src="https://github.com/felipebossolani/herald/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/felipebossolani/herald/releases"><img src="https://img.shields.io/github/v/tag/felipebossolani/herald?sort=semver&label=release&color=1a1a1a" alt="Versione"></a>
  <a href="https://github.com/felipebossolani/herald/pkgs/container/herald"><img src="https://img.shields.io/badge/image-ghcr.io-1a1a1a?logo=docker&logoColor=white" alt="Immagine Docker su GHCR"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1a1a1a" alt="Licenza MIT"></a>
  <a href="https://herald.day/it/"><img src="https://img.shields.io/badge/site-herald.day-e2572b" alt="Sito"></a>
  <a href="https://herald.day/docs/"><img src="https://img.shields.io/badge/docs-herald.day%2Fdocs-1a1a1a" alt="Documentazione"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.pt-BR.md">Português</a> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <b>Italiano</b> · <a href="README.de.md">Deutsch</a></p>

Herald è un notiziario quotidiano open source che gira sulla tua macchina. Ogni mattina legge siti
di notizie, newsletter e dati ufficiali, tiene ciò che conta per le categorie che segui e ti
consegna una sola pagina, breve, con la fonte di ogni notizia, in portoghese brasiliano e in
inglese di default, oppure in altre dieci lingue, dallo spagnolo e dall'italiano al giapponese e al coreano
([output languages](docs/configuration.md#output-languages)).

**[Leggi un briefing reale](https://herald.day/sample/)** (in inglese) prima di installare
qualsiasi cosa: un giorno fisso, come lo ha scritto Herald.

## Com'è una mattina

> **Herald — lunedì 30 novembre 2026**<br>
> <sub>4 notizie selezionate tra 4.112 articoli da 262 fonti.</sub>
>
> **ECONOMIA BRASILE**
>
> **La disoccupazione scende al 5,1% nel trimestre fino a ottobre**<br>
> Secondo la PNAD dell'IBGE, il tasso di disoccupazione nel trimestre chiuso a ottobre è stato del
> 5,1%, 0,2 punti in meno rispetto al trimestre fino a luglio e 0,4 punti in meno rispetto a un
> anno prima. La sottoutilizzazione si è attestata al 12,7%.<br>
> ***Perché conta:*** Un mercato del lavoro teso è una delle pressioni che il Copom valuta quando
> decide per quanto tempo tenere alti i tassi.<br>
> <sub>Fonti: [IBGE](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/48778-pnad-continua-taxa-de-desocupacao-e-de-5-1-e-taxa-de-subutilizacao-e-de-12-7-no-trimestre-encerrado-em-outubro.html)</sub>
>
> **REGOLAMENTAZIONE USA**
>
> **La SEC alza le soglie che definiscono fondi e consulenti di piccole dimensioni**<br>
> Una norma definitiva aggiorna le definizioni di "piccola entità" usate ai sensi del Regulatory
> Flexibility Act: soglie patrimoniali più alte, con futuri adeguamenti all'inflazione, e niente
> più criterio dell'attivo totale per i consulenti.<br>
> ***Perché conta:*** Sono queste definizioni a stabilire quali società ricevono un'analisi
> d'impatto su misura quando la SEC scrive nuove regole.<br>
> <sub>Fonti: [Federal Register](https://www.federalregister.gov/documents/2026/11/06/2026-22741/amendments-to-the-small-business-and-small-organization-definitions-for-investment-companies-and)</sub>
>
> **IN AGENDA**
>
> mer 2/12 · IBGE: PIL del terzo trimestre<br>
> mer 9/12 · Inizia la riunione del FOMC (decisione il 10/12)<br>
> ven 11/12 · IBGE: inflazione IPCA di novembre

<sub>Un estratto dell'edizione di esempio pubblicata sul
[sito](https://herald.day/it/), composta a mano con i dati registrati nei
test di Herald. Non è un'esecuzione reale.</sub>

## Dove ti raggiunge

Attiva quanti vuoi dei 12 canali; ognuno sceglie le proprie lingue.

- **Chat**: [Telegram](docs/channels.md#telegram-in-five-minutes) (più un [bot per gli iscritti](docs/channels.md#telegram-bot-for-subscribers)) · [WhatsApp](docs/channels.md#whatsapp-official-cloud-api) (Cloud API ufficiale) · [Slack](docs/channels.md#slack-and-discord) · [Discord](docs/channels.md#slack-and-discord) · [Microsoft Teams](docs/channels.md#microsoft-teams-workflows-webhook) · [Google Chat](docs/channels.md#google-chat-space-webhook) · [Matrix](docs/channels.md#matrix)
- **Telefono**: [ntfy](docs/channels.md#phone-push-ntfy-and-pushover) · [Pushover](docs/channels.md#phone-push-ntfy-and-pushover)
- **Posta**: [Email](docs/channels.md#email-subscribers) agli iscritti confermati, via SMTP o Resend
- **Web**: [Sito statico con RSS, Atom e JSON Feed](docs/channels.md#static-site-and-feeds) · [webhook JSON firmato](docs/channels.md#webhook-for-agents)
- **Agenti**: Il server [`herald-mcp`](docs/mcp.md) offre ad agenti e chatbot il briefing, la ricerca nell'archivio e ogni fase della pipeline, con [ricette](docs/integrations/README.md) per Claude, OpenClaw, Hermes, OpenBot e n8n

## Perché Herald

- **Prima il Brasile, poi il mondo.** 52 categorie tra Brasile, America Latina, Stati Uniti,
  Europa, Asia-Pacifico, Oceania, Medio Oriente e Africa, Canada e il mondo, più temi come
  scienza, salute, clima, cybersicurezza, difesa, cultura, videogiochi e viaggi. Il catalogo conta circa 2.230 fonti, dalle redazioni a BCB, IBGE, CVM, SEC e Fed; circa
  1.220 vengono lette di default.
- **Ogni notizia una volta, con le sue fonti.** La stessa notizia raccontata da venti testate
  diventa una voce sola. I link li aggiunge il codice, mai il modello, quindi nessuna fonte può
  essere inventata.
- **La tua macchina.** Un job, non un server: parte all'alba, consegna e termina. Niente
  telemetria, niente account; i dati degli iscritti restano in un database locale che controlli
  tu.
- **Il tuo abbonamento AI o la tua chiave API.** Usa l'abbonamento a Claude o a ChatGPT tramite
  la CLI originale in cui hai già fatto l'accesso, con tutti gli strumenti disattivati; una chiave
  API (Anthropic, OpenAI, Gemini, OpenRouter, OpenCode); un modello locale con Ollama; oppure
  nessun modello. Un'esecuzione completa con chiavi API costa ben meno di 1 US$.
- **Prima gli editori.** Herald rispetta il robots.txt a ogni redirect e i limiti di frequenza.
  Non scavalca mai un paywall: da una fonte a pagamento prende titolo e attacco, nient'altro.
- **Open source.** Licenza MIT, © Felipe Bossolani.

## Per iniziare

**Con un agente IA.** Incolla questa riga in Claude Code, Codex, Gemini CLI o in qualsiasi
altro agente di programmazione che possa eseguire comandi. Ti fa qualche domanda, configura
tutto e lascia a te le chiavi ([come funziona](docs/install-with-an-agent.md)):

```text
Install Herald on this machine: run curl -fsSL https://herald.day/install.md and follow it step by step.
```

**A mano.** Ti serve solo Docker. Prepara una volta sola una cartella per la configurazione:

```bash
mkdir -p herald/data && cd herald
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/config.example.json > config.json
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/.env.example > .env
alias herald='docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta'
```

Poi bastano tre comandi:

```bash
herald init        # scegli il provider AI e le categorie; metti la chiave del provider in .env
herald --dry-run   # prepara il briefing di oggi in data/briefings/ senza inviare nulla
herald             # l'esecuzione vera: consegna sui canali che hai attivato
```

Non hai ancora una chiave? Scegli `none` in `herald init`: ricevi un briefing costruito dal testo
dei feed, senza alcun modello. Le notizie restano nella lingua della fonte, senza traduzione:
solo i titoli delle sezioni seguono la lingua del briefing. Per usare un abbonamento a Claude o a ChatGPT, installa invece dal
codice sorgente con uv (vedi [Getting started](docs/getting-started.md#install-from-source)).

## Prossimi passi

La documentazione di riferimento è pubblicata su **[herald.day/docs](https://herald.day/docs/)** e si trova in `docs/`, in inglese; la traduzione in portoghese brasiliano è su [herald.day/pt/docs](https://herald.day/pt/docs/) e in `docs/pt-BR/`.

| Guida | Cosa contiene |
|---|---|
| [Getting started](docs/getting-started.md) | Come funziona un'esecuzione, installazione con Docker e dal sorgente, tutti i comandi |
| [Install with an agent](docs/install-with-an-agent.md) | Il prompt di una riga, cosa chiede e fa l'agente, cosa non fa mai |
| [Configuration](docs/configuration.md) | Categorie, lunghezza del briefing, watchlist, la sezione degli appuntamenti, il riferimento di `config.json` |
| [AI providers](docs/providers.md) | Chiavi API, modelli locali, abbonamenti a Claude e ChatGPT, `claude setup-token` |
| [Channels](docs/channels.md) | Come configurare ogni canale, provarne uno senza account, avvisi di errore |
| [Scheduling](docs/scheduling.md) | cron, Docker, GitHub Actions |
| [Sources](docs/sources.md) | Il catalogo, come aggiungere una fonte, i tipi di plugin, le credenziali API, lo stato delle fonti |
| [MCP server](docs/mcp.md) e [integrazioni](docs/integrations/README.md) | Herald dentro agenti e chatbot |
| [Development](docs/development.md) | Test in Docker, il test end-to-end locale, le release |

Vedi anche: [architettura](docs/architecture.md) · [privacy e LGPD](docs/privacy.md) ·
[report delle fonti](docs/sources-report.md) · [marchio](docs/brand/README.md) ·
[changelog](CHANGELOG.md)

## Contribuire

Issue e pull request sono benvenute. Per tutto ciò che va oltre una piccola correzione, apri prima
una issue, così ci accordiamo sull'approccio. [`CONTRIBUTING.md`](CONTRIBUTING.md) spiega come
eseguire i test in Docker e le regole che ogni modifica segue.

## Licenza

MIT © Felipe Bossolani
