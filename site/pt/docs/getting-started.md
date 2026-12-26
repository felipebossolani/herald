# Primeiros passos

Como uma execução funciona, as duas formas de instalar o Herald (a imagem Docker ou pelo
código-fonte) e os comandos do dia a dia. Quando ele estiver rodando, escolha suas
[categorias](configuration.md#categorias), um [provedor de IA](providers.md), os
[canais](channels.md) que recebem o briefing e um [agendamento](scheduling.md). Para que um
agente de código faça tudo isso por você, veja [Instalar com um agente](install-with-an-agent.md).

## Como funciona

O Herald lê algumas centenas de fontes: sites de notícias, newsletters e dados oficiais do BCB,
IBGE, CVM, SEC, Fed e outros. Descarta a maior parte sem gastar um token, junta a mesma notícia
contada por muitos veículos, pede a um modelo barato que dê nota ao que sobrou e deixa um modelo
forte escrever entradas curtas e factuais nos dois idiomas. As fontes são postas pelo código,
nunca inventadas pelo modelo. Uma execução completa típica com chaves de API custa bem menos de
US$ 1. Os temas vão de tecnologia, IA, fintech, pagamentos, cripto, mercados, economia,
política, regulação e esportes a ciência, saúde, clima e energia, cibersegurança, defesa,
commodities, cultura, games, viagens e startups.

O Herald é **um job, não um servidor**. Cada execução coleta as notícias das últimas N horas,
monta o briefing, entrega nos canais que você ligou, registra o que foi publicado e termina. Você
o roda uma vez por dia com um agendador (cron, systemd, Docker, GitHub Actions).

Uma execução sem IA com algumas centenas de fontes (uma região e alguns temas, cerca de 7.000
itens) leva de 4 a 7 minutos em 2 vCPUs (a busca varia com as respostas das fontes e as novas
tentativas) e usa cerca de 0,8 GB de memória no pico; um provedor de IA
soma o tempo das chamadas dele. Quase todo o tempo vai para calcular uma vez o embedding de cada
item com o modelo local (cerca de 40 itens por segundo em 2 vCPUs), então a execução cresce com
os itens que suas categorias trazem. Os embeddings ficam guardados pela duração da janela (24
horas por padrão), então uma execução logo depois de outra, como a de verdade após um dry run,
pula quase todo esse trabalho; a do dia seguinte tem itens novos e leva o tempo inteiro. O log mostra cada etapa com contagens e duração, e uma etapa
longa mostra o progresso pelo menos a cada 30 segundos. Se a execução demorar várias vezes mais e
a linha `embeddings: loading` mostrar mais threads do que a máquina tem de CPUs (um limite que o
Herald não enxerga, como em algumas VPS LXC ou no Docker dentro de um contêiner), defina
`embeddings.threads` com o número de CPUs ([Configuração](configuration.md#referência-da-configuração)).
Numa máquina de 1 GB, adicione swap ou
defina `embeddings.provider` como `none`: o ranking só por palavras-chave leva menos de um minuto
e uns 200 MB, mas é menos preciso.

```
06:00  scheduler starts `herald`
       fetch ~1,220 sources → normalize → drop already published → pre-filter (no LLM)
       → cluster → score (cheap model) → select (thresholds, caps, diversity)
       → write (strong model, pt-BR + en in one call) → render Markdown
       → deliver (every enabled channel: Telegram, WhatsApp, email, Slack, ...)
       → record history → exit
```

Cada briefing também é salvo em `data/briefings/<date>.pt-BR.md` e `.en.md`, e cada execução grava
um relatório em `data/reports/`:

```
Herald run 20261130T090002-1a2b3c  window=24h  status=ok  (America/Sao_Paulo)
funnel  fetched 4,112 → normalized 4,020 → unseen 3,870 → prefiltered 392 → clusters 268 → scored 268 → selected 30 → enriched 30
sources 3 skipped · 21 empty · 4 error · 262 ok
ai      scoring    claude-haiku-5-5        12 calls    71,204 in (48,000 cached) / 11,890 out  $0.0127
ai      enrichment claude-opus-5-5         30 calls   118,330 in (0 cached) / 24,770 out  $0.9687
total   $0.9814
```

(Números ilustrativos. Os custos vêm da tabela `ai.pricing` da sua configuração.)

Detalhes do design: [`docs/architecture.md`](architecture.md) · Situação das fontes:
[`docs/sources-report.md`](../sources-report.md) · Privacidade/LGPD:
[`docs/privacy.md`](privacy.md) · Marca: [`docs/brand`](brand/README.md)

## Rodar a imagem Docker

Cada versão com tag publica uma imagem pronta, `ghcr.io/felipebossolani/herald`. O Herald está em
beta: `:beta` é a versão beta mais recente, e cada versão também tem a própria tag, como
`:0.4.3-beta` (`:latest` chega com a primeira versão estável). Você não instala nada além do
Docker:

```bash
mkdir -p herald/data && cd herald
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/config.example.json > config.json
docker run --rm --entrypoint cat ghcr.io/felipebossolani/herald:beta /app/.env.example > .env
alias herald='docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta'

herald init        # pick the AI provider and categories; then put the provider's key in .env
herald --dry-run   # builds today's briefing in data/briefings/, sends nothing
herald             # real run: delivers to the enabled channels and records history
```

- `config.json` e `.env` precisam existir antes de o Docker montá-los (senão o Docker cria
  diretórios no lugar deles); é para isso que servem as duas linhas com `cat`. Eles são montados
  com leitura e escrita, para que `herald init`, `herald categories` e `herald config` possam
  salvar suas escolhas.
- Monte a configuração em `/app/config.json`. Caminhos relativos nela, como `profiles.dir` e
  `sources.catalog`, partem da pasta do arquivo de configuração, então uma configuração montada em
  outro lugar não encontra as categorias que vêm com a imagem (o `herald init` mostra a pasta em
  que procurou).
- `--user "$(id -u):$(id -g)"` roda o contêiner como você, então ele consegue salvar o
  `config.json` e `data/` continua sendo seu. A imagem roda com qualquer uid; sem `--user`, roda
  com o uid 1000, e quando esse usuário não pode gravar um arquivo montado, `herald init`,
  `herald categories` e `herald config` param com um erro que mostra o arquivo.
- Histórico, briefings, relatórios de execução e o modelo de embeddings ficam em `data/`.
- A imagem só funciona com provedores de chave de API; `claude-code` e `codex` precisam do host,
  onde o CLI está logado (veja [provedores](providers.md#usando-uma-assinatura-do-claude-ou-do-chatgpt-claude-code-codex)).

Para construir a imagem você mesmo, use `docker compose` a partir de um clone (veja
[Agendamento](scheduling.md)).

## Instalar pelo código-fonte

Requer Python 3.12+ e [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/felipebossolani/herald && cd herald
uv sync --extra embed            # 'embed' adds local multilingual embeddings (fastembed)

uv run herald init               # onboarding: creates config.json and .env, asks provider + categories
# fill in the provider's key in .env, if it needs one (see docs/providers.md)

uv run herald --dry-run          # writes data/briefings/<date>.<lang>.dry-run.md, sends nothing, records no history
uv run herald                    # real run: delivers to enabled channels and records history
```

O `herald init` faz duas perguntas:
- qual provedor de IA usar, salvo como `HERALD_AI_PROVIDER` no `.env`;
- quais categorias seguir, salvas como `profiles.enabled` no `config.json`.

Em scripts, passe as duas respostas como flags: `herald init --provider anthropic --categories br eu-politics sports`.
Os provedores e suas chaves estão em [Provedores de IA](providers.md).

Os idiomas do briefing, os canais e o fuso horário são um comando cada:

```bash
herald config set languages en pt-BR         # written in both; the first is the primary
herald config set channels telegram slack    # these channels on, every other one off
herald config set timezone Europe/Lisbon     # an IANA name; it sets the briefing's date
```

Todo canal recebe todos os idiomas ([Idiomas de saída](configuration.md#idiomas-de-saída)), e as
chaves de um canal vão no `.env` ([Canais](channels.md)).

**Teste rápido de custo zero**, sem chave nenhuma: `HERALD_AI_PROVIDER=none uv run herald --dry-run`.
A relevância do pré-filtro vira a nota, e as entradas usam o texto do feed.

## No dia a dia

```
herald [--config config.json] [--data-dir DIR] [--log-level INFO] run [--hours 24] [--profile ID ...] [--dry-run]
herald run --scheduled                                       # from cron every 15 min: runs the times that are due
herald run --at 06:10 [--days 1-5]                           # from an hourly cron: runs only at that local time
herald init [--provider NAME] [--categories ID ...]          # onboarding
herald categories list|set|add|remove [ID ...]               # the categories you follow
herald schedule [set [ID ...] HH:MM | reset ID ... | days DAYS|all]  # delivery times, default and per category
herald config set languages|channels|timezone VALUE ...      # briefing languages, channels on, time zone
herald config set provider none                              # the AI provider (HERALD_AI_PROVIDER in .env)
herald --hours 6                                             # catch up on the last 6 hours
herald --version                                             # the installed version
herald history "Copom" [--days 30] [--profile br-economy]   # search past briefings, any language
herald runs [--json]                                         # recent runs: start, duration, status, dry runs marked, categories
herald sources add URL [URL...] [--yes] [--file F]           # find the feed, AI fills the entry, confirm
herald sources validate [--only ID,ID] [--status unchecked]  # re-check feeds, update status + report
herald sources report                                        # regenerate docs/sources-report.md
herald sources health [--runs 14] [--apply]                  # flaky vs dead sources; --apply marks dead
herald subscribers add|confirm|unsubscribe|list|export|delete|prune [EMAIL|TOKEN|telegram:CHAT_ID]
herald bot telegram                                          # Telegram bot for subscribers (long polling)
herald notify preview [--channel TYPE] [--date YYYY-MM-DD] [--lang L] [--sample] [--alert]  # what each channel would send, offline
herald notify send [--channel TYPE] [--date YYYY-MM-DD] [--lang L] [--sample] [--alert]     # send it for real (release checks)
herald dev sink [--port 8787] [--secret S | --standard-webhooks-secret S | --token T] [--out DIR]  # local webhook receiver
```

Notícias já publicadas não se repetem nos dias seguintes. `herald --hours 12` é um atalho para
`herald run --hours 12`.
