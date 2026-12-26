<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/lockup-dark.svg">
    <img src="docs/brand/lockup.svg" alt="Herald" width="300">
  </picture>
</p>

<h3 align="center">O que importa, antes do primeiro café.</h3>

<p align="center">O Herald lê centenas de fontes para você ler uma página só.</p>

<p align="center">
  <a href="https://github.com/felipebossolani/herald/actions/workflows/ci.yml"><img src="https://github.com/felipebossolani/herald/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/felipebossolani/herald/releases"><img src="https://img.shields.io/github/v/tag/felipebossolani/herald?sort=semver&label=release&color=1a1a1a" alt="Versão"></a>
  <a href="https://github.com/felipebossolani/herald/pkgs/container/herald"><img src="https://img.shields.io/badge/image-ghcr.io-1a1a1a?logo=docker&logoColor=white" alt="Imagem Docker no GHCR"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-1a1a1a" alt="Licença MIT"></a>
  <a href="https://herald.day/pt/"><img src="https://img.shields.io/badge/site-herald.day-e2572b" alt="Site"></a>
  <a href="https://herald.day/pt/docs/"><img src="https://img.shields.io/badge/docs-herald.day%2Fpt%2Fdocs-1a1a1a" alt="Documentação"></a>
</p>

<p align="center"><a href="README.md">English</a> · <b>Português</b> · <a href="README.es.md">Español</a> · <a href="README.fr.md">Français</a> · <a href="README.it.md">Italiano</a> · <a href="README.de.md">Deutsch</a></p>

O Herald é um briefing diário de código aberto que roda na sua própria máquina. Toda manhã ele lê
sites de notícias, newsletters e dados oficiais, guarda o que importa nas categorias que você
segue e entrega uma página curta, com a fonte de cada notícia, em português e em inglês por
padrão, ou em outros dez idiomas, do espanhol e do alemão ao japonês e ao coreano
([idiomas de saída](docs/pt-BR/configuration.md#idiomas-de-saída)).

**[Leia um briefing real](https://herald.day/pt/sample/)** antes de instalar qualquer coisa: um dia
fixo, como o Herald escreveu.

## Como é uma manhã

> **Herald — segunda-feira, 30 de novembro de 2026**<br>
> <sub>4 destaques selecionados de 4.112 notícias em 262 fontes.</sub>
>
> **ECONOMIA BRASIL**
>
> **Desemprego cai para 5,1% no trimestre até outubro**<br>
> A PNAD Contínua do IBGE registrou desocupação de 5,1% no trimestre encerrado em outubro, 0,2
> ponto abaixo do trimestre até julho e 0,4 ponto abaixo de um ano antes. A subutilização ficou
> em 12,7%.<br>
> ***Por que importa:*** Mercado de trabalho apertado é uma das pressões que o Copom pesa ao
> decidir por quanto tempo manter os juros altos.<br>
> <sub>Fontes: [IBGE](https://agenciadenoticias.ibge.gov.br/agencia-sala-de-imprensa/2013-agencia-de-noticias/releases/48778-pnad-continua-taxa-de-desocupacao-e-de-5-1-e-taxa-de-subutilizacao-e-de-12-7-no-trimestre-encerrado-em-outubro.html)</sub>
>
> **REGULAÇÃO EUA**
>
> **SEC eleva os limites que definem fundos e gestoras pequenos**<br>
> Regra final atualiza as definições de "pequena entidade" usadas na Regulatory Flexibility Act:
> limites de patrimônio maiores, com correção futura pela inflação, e fim do critério de ativos
> totais para gestoras.<br>
> ***Por que importa:*** São essas definições que dizem quais empresas recebem análise de impacto
> própria quando a SEC cria regras.<br>
> <sub>Fontes: [Federal Register](https://www.federalregister.gov/documents/2026/11/06/2026-22741/amendments-to-the-small-business-and-small-organization-definitions-for-investment-companies-and)</sub>
>
> **AGENDA**
>
> qua 02/12 · IBGE: PIB do terceiro trimestre<br>
> qua 09/12 · Começa a reunião do FOMC (decisão em 10/12)<br>
> sex 11/12 · IBGE: IPCA de novembro

<sub>Um trecho da edição de exemplo do [site](https://herald.day/pt/),
montada à mão com os dados gravados nos testes do Herald. Não é uma execução real.</sub>

## Onde ele chega

Ligue quantos dos 12 canais quiser; cada um escolhe os próprios idiomas.

- **Chat**: [Telegram](docs/pt-BR/channels.md#telegram-em-cinco-minutos) (e um [bot para assinantes](docs/pt-BR/channels.md#bot-do-telegram-para-assinantes)) · [WhatsApp](docs/pt-BR/channels.md#whatsapp-cloud-api-oficial) (Cloud API oficial) · [Slack](docs/pt-BR/channels.md#slack-e-discord) · [Discord](docs/pt-BR/channels.md#slack-e-discord) · [Microsoft Teams](docs/pt-BR/channels.md#microsoft-teams-webhook-do-workflows) · [Google Chat](docs/pt-BR/channels.md#google-chat-webhook-do-espaço) · [Matrix](docs/pt-BR/channels.md#matrix)
- **Celular**: [ntfy](docs/pt-BR/channels.md#push-no-celular-ntfy-e-pushover) · [Pushover](docs/pt-BR/channels.md#push-no-celular-ntfy-e-pushover)
- **Email**: [Email](docs/pt-BR/channels.md#email-para-assinantes) para assinantes confirmados, por SMTP ou Resend
- **Web**: [Site estático com RSS, Atom e JSON Feed](docs/pt-BR/channels.md#site-estático-e-feeds) · [webhook JSON assinado](docs/pt-BR/channels.md#webhook-para-agentes)
- **Agentes**: O servidor [`herald-mcp`](docs/pt-BR/mcp.md) entrega a agentes e bots o briefing, a busca no histórico e cada etapa do pipeline, com [receitas](docs/pt-BR/integrations/README.md) para Claude, OpenClaw, Hermes, OpenBot e n8n

## Por que o Herald

- **Brasil primeiro, o mundo também.** 52 categorias entre Brasil, América Latina, EUA, Europa,
  Ásia-Pacífico, Oceania, Oriente Médio e África, Canadá e o mundo, além de temas como
  ciência, saúde, clima, cibersegurança, defesa, cultura, games e viagens. São cerca de 2.230 fontes catalogadas, de redações a BCB, IBGE, CVM, SEC e
  Fed; cerca de 1.220 delas são buscadas por padrão.
- **Cada notícia uma vez, com as fontes.** A mesma notícia dada por vinte veículos vira uma
  entrada só. Quem põe os links é o código, nunca o modelo, então não tem como inventar fonte.
- **Sua máquina.** Um job, não um servidor: roda de madrugada, entrega e termina. Sem telemetria
  e sem contas; os dados dos assinantes ficam num banco local que você controla.
- **Sua assinatura de IA ou chave de API.** Use sua assinatura do Claude ou do ChatGPT pelo CLI
  original em que você já fez login, com todas as ferramentas desligadas; uma chave de API
  (Anthropic, OpenAI, Gemini, OpenRouter, OpenCode); um modelo local do Ollama; ou modelo nenhum.
  Uma execução completa com chaves de API custa bem menos de US$ 1.
- **Os veículos primeiro.** O Herald segue o robots.txt em cada redirecionamento e respeita os
  limites de acesso. Nunca passa de um paywall: fonte com paywall entrega manchete e lide, nada
  mais.
- **Código aberto.** Licença MIT, © Felipe Bossolani.

## Começo rápido

**Com um agente de IA.** Cole esta linha no Claude Code, no Codex, no Gemini CLI ou em
qualquer outro agente de código que rode comandos. Ele faz algumas perguntas, monta tudo e
deixa as chaves com você ([como funciona](docs/pt-BR/install-with-an-agent.md)):

```text
Install Herald on this machine: run curl -fsSL https://herald.day/install.md and follow it step by step.
```

**À mão.** Você só precisa do Docker. Prepare uma pasta para a configuração, uma vez só:

```bash
mkdir -p herald/data && cd herald
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/config.example.json > config.json
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/.env.example > .env
alias herald='docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta'
```

Depois, três comandos:

```bash
herald init        # escolha o provedor de IA e as categorias; ponha a chave do provedor no .env
herald --dry-run   # monta o briefing de hoje em data/briefings/ e não envia nada
herald             # a execução de verdade: entrega nos canais que você ligou
```

Ainda sem chave? Escolha `none` no `herald init`: você recebe um briefing montado com o texto dos
feeds, sem modelo nenhum. As notícias ficam no idioma da fonte, sem tradução: só os títulos das
seções seguem o idioma do briefing. Para usar a assinatura do Claude ou do ChatGPT, instale pelo código-fonte
com uv (veja [Primeiros passos](docs/pt-BR/getting-started.md#instalar-pelo-código-fonte)).

## Próximos passos

A documentação de referência está publicada em português em **[herald.day/pt/docs](https://herald.day/pt/docs/)** e fica em `docs/pt-BR/`; o original em inglês está em [herald.day/docs](https://herald.day/docs/) e em `docs/`.

| Guia | O que tem nele |
|---|---|
| [Primeiros passos](docs/pt-BR/getting-started.md) | Como uma execução funciona, instalação por Docker e pelo código-fonte, todos os comandos |
| [Instalar com um agente](docs/pt-BR/install-with-an-agent.md) | O prompt de uma linha, o que o agente pergunta e faz, o que ele nunca faz |
| [Configuração](docs/pt-BR/configuration.md) | Categorias, tamanho do briefing, watchlists, a agenda, a referência do `config.json` |
| [Provedores de IA](docs/pt-BR/providers.md) | Chaves de API, modelos locais, assinaturas do Claude e do ChatGPT, `claude setup-token` |
| [Canais](docs/pt-BR/channels.md) | Como configurar cada canal, testar um sem ter conta, alertas de falha |
| [Agendamento](docs/pt-BR/scheduling.md) | cron, Docker, GitHub Actions |
| [Fontes](docs/pt-BR/sources.md) | O catálogo, como adicionar uma fonte, tipos de plugin, credenciais de API, saúde das fontes |
| [Servidor MCP](docs/pt-BR/mcp.md) e [integrações](docs/pt-BR/integrations/README.md) | O Herald dentro de agentes e bots |
| [Desenvolvimento](docs/pt-BR/development.md) | Testes no Docker, o teste ponta a ponta local, versões |

Veja também: [arquitetura](docs/pt-BR/architecture.md) · [privacidade e LGPD](docs/pt-BR/privacy.md) ·
[relatório de fontes](docs/sources-report.md) (em inglês) · [marca](docs/pt-BR/brand/README.md) ·
[changelog](CHANGELOG.md)

## Como contribuir

Issues e pull requests são bem-vindos. Abra uma issue antes de qualquer coisa maior que uma
correção pequena, para combinarmos o caminho. O [`CONTRIBUTING.md`](CONTRIBUTING.md) explica como
rodar os testes no Docker e as regras que toda mudança segue.

## Licença

MIT © Felipe Bossolani
