<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/lockup-dark.svg">
    <img src="docs/brand/lockup.svg" alt="Herald" width="300">
  </picture>
</p>

<h3 align="center">L'essentiel, avant que le café ne refroidisse.</h3>

<p align="center">Herald lit des centaines de sources pour que vous n'ayez qu'une page à lire.</p>

<p align="center">
  <a href="https://github.com/felipebossolani/herald/actions/workflows/ci.yml"><img src="https://github.com/felipebossolani/herald/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/felipebossolani/herald/releases"><img src="https://img.shields.io/github/v/tag/felipebossolani/herald?sort=semver&label=release&color=1a1a1a" alt="Version"></a>
  <a href="https://github.com/felipebossolani/herald/pkgs/container/herald"><img src="https://img.shields.io/badge/image-ghcr.io-1a1a1a?logo=docker&logoColor=white" alt="Image Docker sur GHCR"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1a1a1a" alt="Licence MIT"></a>
  <a href="https://herald.day/fr/"><img src="https://img.shields.io/badge/site-herald.day-e2572b" alt="Site web"></a>
  <a href="https://herald.day/docs/"><img src="https://img.shields.io/badge/docs-herald.day%2Fdocs-1a1a1a" alt="Documentation"></a>
</p>

<p align="center"><a href="README.md">English</a> · <a href="README.pt-BR.md">Português</a> · <a href="README.es.md">Español</a> · <b>Français</b> · <a href="README.it.md">Italiano</a> · <a href="README.de.md">Deutsch</a></p>

Herald est un briefing quotidien open source qui tourne sur votre propre machine. Chaque matin, il
lit les sites d'information, les newsletters et les données officielles, garde ce qui compte pour
les catégories que vous suivez et vous livre une seule page courte, chaque source à l'appui, en
portugais du Brésil et en anglais par défaut, ou dans dix autres langues, de
l'espagnol et du français au japonais et au coréen ([langues de sortie](docs/configuration.md#output-languages)).

**[Lisez un vrai briefing](https://herald.day/sample/)** (en anglais) avant d'installer quoi que ce
soit : un jour fixe, tel que Herald l'a écrit.

## À quoi ressemble un matin

> **Herald — lundi 30 novembre 2026**<br>
> <sub>4 informations retenues parmi 4 112 articles issus de 262 sources.</sub>
>
> **ÉCONOMIE BRÉSIL**
>
> **Le chômage recule à 5,1 % sur le trimestre clos en octobre**<br>
> L'enquête PNAD de l'IBGE situe le taux de chômage à 5,1 % sur les trois mois achevés en octobre,
> en baisse de 0,2 point par rapport au trimestre clos en juillet et de 0,4 point sur un an. Le
> taux de sous-utilisation s'établit à 12,7 %.<br>
> ***Pourquoi c'est important :*** Un marché du travail tendu est l'une des pressions que le Copom
> prend en compte pour décider combien de temps maintenir des taux élevés.<br>
> <sub>Sources : [IBGE](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/48778-pnad-continua-taxa-de-desocupacao-e-de-5-1-e-taxa-de-subutilizacao-e-de-12-7-no-trimestre-encerrado-em-outubro.html)</sub>
>
> **RÉGULATION ÉTATS-UNIS**
>
> **La SEC relève les seuils qui définissent les petits fonds et conseillers**<br>
> Une règle définitive modernise les définitions de « petite entité » utilisées au titre du
> Regulatory Flexibility Act : des seuils d'actifs plus élevés, indexés à l'avenir sur l'inflation,
> et plus de critère d'actif total pour les conseillers.<br>
> ***Pourquoi c'est important :*** Ces définitions déterminent quelles entreprises bénéficient
> d'une analyse d'impact dédiée quand la SEC élabore de nouvelles règles.<br>
> <sub>Sources : [Federal Register](https://www.federalregister.gov/documents/2026/11/06/2026-22741/amendments-to-the-small-business-and-small-organization-definitions-for-investment-companies-and)</sub>
>
> **À VENIR**
>
> mer. 2 déc. · IBGE : PIB du troisième trimestre<br>
> mer. 9 déc. · Début de la réunion du FOMC (décision le 10 déc.)<br>
> ven. 11 déc. · IBGE : inflation IPCA de novembre

<sub>Extrait de l'édition d'exemple du [site web](https://herald.day/fr/),
composé à la main à partir des données enregistrées dans la suite de tests de Herald. Il ne s'agit
pas d'une exécution réelle.</sub>

## Où il vous rejoint

Activez autant des 12 canaux que vous le souhaitez ; chacun choisit ses propres langues.

- **Messagerie** : [Telegram](docs/channels.md#telegram-in-five-minutes) (plus un [bot pour les abonnés](docs/channels.md#telegram-bot-for-subscribers)) · [WhatsApp](docs/channels.md#whatsapp-official-cloud-api) (Cloud API officielle) · [Slack](docs/channels.md#slack-and-discord) · [Discord](docs/channels.md#slack-and-discord) · [Microsoft Teams](docs/channels.md#microsoft-teams-workflows-webhook) · [Google Chat](docs/channels.md#google-chat-space-webhook) · [Matrix](docs/channels.md#matrix)
- **Téléphone** : [ntfy](docs/channels.md#phone-push-ntfy-and-pushover) · [Pushover](docs/channels.md#phone-push-ntfy-and-pushover)
- **Boîte mail** : [e-mail](docs/channels.md#email-subscribers) aux abonnés confirmés, via SMTP ou Resend
- **Web** : [site statique avec RSS, Atom et JSON Feed](docs/channels.md#static-site-and-feeds) · [webhook JSON signé](docs/channels.md#webhook-for-agents)
- **Agents** : le serveur [`herald-mcp`](docs/mcp.md) donne aux agents et aux chatbots le briefing, la recherche dans l'historique et chaque étape du pipeline, avec des [recettes](docs/integrations/README.md) pour Claude, OpenClaw, Hermes, OpenBot et n8n

## Pourquoi Herald

- **Le Brésil d'abord, le monde aussi.** 52 catégories couvrant le Brésil, l'Amérique latine, les
  États-Unis, l'Europe, l'Asie-Pacifique, l'Océanie, le Moyen-Orient et l'Afrique, le Canada et le
  monde, plus des thèmes comme les sciences, la santé, le climat, la cybersécurité, la défense, la
  culture, les jeux vidéo et les voyages. Environ 2 900 sources sont
  cataloguées, des rédactions à la BCB, l'IBGE, la CVM, la SEC et la Fed ; environ 1 580 d'entre
  elles sont lues par défaut.
- **Chaque sujet une seule fois, avec ses sources.** La même histoire racontée par vingt médias
  devient une seule entrée. Les liens sont ajoutés par le code, jamais rédigés par le modèle : il
  ne peut donc pas inventer de source.
- **Votre machine.** Une tâche, pas un serveur : il tourne à l'aube, livre et s'arrête. Aucune
  télémétrie, aucun compte ; les données des abonnés restent dans une base locale que vous
  contrôlez.
- **Votre abonnement IA ou votre clé d'API.** Utilisez votre abonnement Claude ou ChatGPT via la
  CLI non modifiée sur laquelle vous êtes déjà connecté, avec tous les outils désactivés ; une clé
  d'API (Anthropic, OpenAI, Gemini, OpenRouter, OpenCode) ; un modèle local Ollama ; ou aucun
  modèle. Une exécution complète avec des clés d'API coûte bien moins de 1 US$.
- **Les éditeurs d'abord.** Herald respecte robots.txt à chaque redirection ainsi que les limites
  de débit. Il ne contourne jamais un paywall : une source payante fournit un titre et un chapeau,
  rien de plus.
- **Open source.** Sous licence MIT, © Felipe Bossolani.

## Démarrage rapide

**Avec un agent IA.** Collez cette ligne dans Claude Code, Codex, Gemini CLI ou tout autre
agent de code capable d'exécuter des commandes. Il pose quelques questions, installe tout
et vous laisse saisir les clés ([comment ça marche](docs/install-with-an-agent.md)) :

```text
Install Herald on this machine: run curl -fsSL https://herald.day/install.md and follow it step by step.
```

**À la main.** Il ne vous faut que Docker. Préparez une fois un dossier pour votre configuration :

```bash
mkdir -p herald/data && cd herald
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/config.example.json > config.json
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/.env.example > .env
alias herald='docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta'
```

Puis trois commandes :

```bash
herald init        # choisissez le fournisseur d'IA et vos catégories ; mettez la clé du fournisseur dans .env
herald --dry-run   # génère le briefing du jour dans data/briefings/ sans rien envoyer
herald             # l'exécution réelle : livre sur les canaux que vous avez activés
```

Pas encore de clé ? Choisissez `none` dans `herald init` : vous obtenez un briefing construit à
partir du texte des flux, sans aucun modèle. Les articles restent dans la langue de leur source,
sans traduction : seuls les titres des sections suivent la langue du briefing. Pour utiliser un abonnement Claude ou ChatGPT,
installez plutôt depuis les sources avec uv (voir
[Getting started](docs/getting-started.md#install-from-source)).

## Pour aller plus loin

La documentation de référence est publiée sur **[herald.day/docs](https://herald.day/docs/)** et se trouve dans `docs/`, en anglais ; sa traduction en portugais du Brésil est sur [herald.day/pt/docs](https://herald.day/pt/docs/) et dans `docs/pt-BR/`.

| Guide | Contenu |
|---|---|
| [Getting started](docs/getting-started.md) | Le déroulement d'une exécution, les installations Docker et depuis les sources, toutes les commandes |
| [Install with an agent](docs/install-with-an-agent.md) | Le prompt d'une ligne, ce que l'agent demande et fait, ce qu'il ne fait jamais |
| [Configuration](docs/configuration.md) | Catégories, taille du briefing, listes de suivi, la section « à venir », la référence de `config.json` |
| [AI providers](docs/providers.md) | Clés d'API, modèles locaux, abonnements Claude et ChatGPT, `claude setup-token` |
| [Channels](docs/channels.md) | La configuration de chaque canal, en tester un sans compte, les alertes d'échec |
| [Scheduling](docs/scheduling.md) | cron, Docker, GitHub Actions |
| [Sources](docs/sources.md) | Le catalogue, ajouter une source, les types de plugins, les identifiants d'API, la santé des sources |
| [MCP server](docs/mcp.md) et [intégrations](docs/integrations/README.md) | Herald dans les agents et les chatbots |
| [Development](docs/development.md) | Tests dans Docker, le banc de test local de bout en bout, les versions |

Voir aussi : [architecture](docs/architecture.md) ·
[confidentialité et LGPD](docs/privacy.md) · [rapport des sources](docs/sources-report.md) ·
[identité visuelle](docs/brand/README.md) · [journal des modifications](CHANGELOG.md)

## Contribuer

Les issues et les pull requests sont les bienvenues. Ouvrez d'abord une issue pour tout ce qui
dépasse un petit correctif, afin que nous nous mettions d'accord sur l'approche.
[`CONTRIBUTING.md`](CONTRIBUTING.md) explique comment lancer les tests dans Docker et les règles
que suit chaque modification.

## Licence

MIT © Felipe Bossolani
