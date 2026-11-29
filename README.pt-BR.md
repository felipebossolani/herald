# Herald

**Seu arauto matinal.** Um briefing diário open source, com curadoria feita por IA. O foco é o
Brasil, com cobertura completa de EUA e mundo: tecnologia, IA, fintech, meios de pagamento,
cripto, mercados, economia, política e regulação. Cada edição sai em português e em inglês.

🇺🇸 [Read in English](README.md)

O Herald lê algumas centenas de fontes: sites de notícia, newsletters e dados oficiais de BCB,
IBGE, CVM, SEC, Fed e outros. Ele descarta a maior parte sem gastar um token, junta a mesma
notícia contada por vários veículos, pede a um modelo barato que dê nota ao que sobrou e usa um
modelo forte para escrever entradas curtas e factuais nos dois idiomas. As fontes são anexadas
pelo código, nunca inventadas pelo modelo. Uma execução completa com chave de API custa bem
menos de US$ 1.

## Como funciona

O Herald é um **job, não um servidor**. Cada execução coleta as notícias das últimas N horas,
monta o briefing, entrega nos canais que você ligou, registra o que foi publicado e termina.
Você roda uma vez por dia com um agendador (cron, systemd, Docker, GitHub Actions).

```
06:00  o agendador dispara `herald`
       busca ~280 fontes → normaliza → descarta o já publicado → pré-filtro (sem LLM)
       → agrupa → pontua (modelo barato) → seleciona (notas mínimas, limites, diversidade)
       → escreve (modelo forte, pt-BR + en numa chamada) → gera Markdown
       → entrega (Telegram, email, Slack, Discord, webhook, site estático) → grava histórico → sai
```

Todo briefing também fica salvo em `data/briefings/<data>.pt-BR.md` e `.en.md`, e toda execução
grava um relatório em `data/reports/`:

```
Herald run 20261130T090002-1a2b3c  window=24h  status=ok  (America/Sao_Paulo)
funnel  fetched 4,112 → normalized 4,020 → unseen 3,870 → prefiltered 392 → clusters 268 → scored 268 → selected 30 → enriched 30
sources 3 skipped · 21 empty · 4 error · 262 ok
ai      scoring    claude-haiku-5-5        12 calls    71,204 in (48,000 cached) / 11,890 out  $0.0127
ai      enrichment claude-opus-5-5         30 calls   118,330 in (0 cached) / 24,770 out  $0.9687
total   $0.9814
```

(Números ilustrativos. Os custos vêm da tabela `ai.pricing` da sua config.)

Detalhes de arquitetura: [`docs/architecture.md`](docs/architecture.md) · Status das fontes:
[`docs/sources-report.md`](docs/sources-report.md) · Privacidade/LGPD:
[`docs/privacy.md`](docs/privacy.md)

## Começo rápido

Requer Python 3.12+ e [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/felipebossolani/herald && cd herald
uv sync --extra embed            # 'embed' instala embeddings multilíngues locais (fastembed)
cp config.example.json config.json
cp .env.example .env             # escolha um provedor de IA e preencha a chave (veja abaixo)

uv run herald --dry-run          # gera data/briefings/<data>.*.md, não envia nem grava nada
uv run herald                    # execução real: entrega nos canais ligados e grava histórico
```

**Teste sem custo**, sem nenhuma chave: `HERALD_AI_PROVIDER=none uv run herald --dry-run`. A
relevância do pré-filtro vira a nota e as entradas usam o texto do próprio feed.

## 1. Escolha o provedor de IA

Defina `HERALD_AI_PROVIDER` no `.env`. Ele vale para as duas etapas no `config.example.json`. Os
modelos vêm de `HERALD_SCORING_MODEL` e `HERALD_ENRICH_MODEL`; deixe vazio para usar o padrão do
provedor. Se o bloco do provedor não tiver `api_key`, o Herald lê a variável de ambiente dele.

| `HERALD_AI_PROVIDER` | Autenticação | Modelos padrão (nota / redação) | Observações |
|---|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY` | `claude-haiku-5-5` / `claude-opus-5-5` | Prompt de sistema em cache entre lotes; `effort` controla o raciocínio |
| `openai` | `OPENAI_API_KEY` | defina explicitamente | Chat Completions; `base_url` para qualquer servidor compatível |
| `openrouter` | `OPENROUTER_API_KEY` | defina explicitamente (do catálogo do OpenRouter) | Uma chave, vários fornecedores |
| `opencode` | `OPENCODE_API_KEY` | defina explicitamente (da lista do plano Go) | Assinatura OpenCode Go; use `base_url` `https://opencode.ai/zen/v1` para o Zen |
| `gemini` | `GEMINI_API_KEY` | defina explicitamente | `google-genai` |
| `ollama` | nenhuma | defina explicitamente | Modelos locais (`http://localhost:11434/v1`) |
| `claude-code` | seu login no `claude` | `haiku` / `opus` | Usa sua assinatura do Claude pelo CLI instalado |
| `codex` | seu login no `codex` | padrão da conta | Usa sua assinatura do ChatGPT pelo CLI instalado |
| `none` | | | Sem LLM |

Nota e redação podem usar provedores diferentes: edite `ai.scoring` e `ai.enrichment` no
`config.json`.

### Usando assinatura do Claude ou do ChatGPT (`claude-code`, `codex`)

O Herald roda o CLI original que você instalou e em que fez login, como um subprocesso, e lê a
saída em JSON. Ele nunca lê nem guarda as credenciais do CLI.

- Cada chamada começa numa pasta temporária vazia, com todas as ferramentas desligadas: sem
  shell, arquivos, web, servidores MCP, plugins ou hooks. O texto de um feed não consegue fazer o
  agente executar nada.
- O consumo sai dos limites do seu plano. O relatório de custo mostra `$0.0000`.
- O `claude-code` remove as variáveis `ANTHROPIC_*` do processo filho, então a assinatura é usada
  mesmo que o `.env` também tenha uma chave de API.
- O Herald precisa rodar **na máquina onde o CLI está logado**, então o GitHub Actions não serve
  com esses provedores.
- É para uso pessoal. Os termos da Anthropic reservam o login da assinatura para uso individual;
  um briefing enviado para outras pessoas deve usar chave de API.

## 2. Receba o briefing

Ligue um ou mais canais na lista `notifiers` do `config.json` (`"enabled": true`). Cada canal
escolhe seus próprios `languages`.

| Canal | O que você recebe | Chaves de config |
|---|---|---|
| `telegram` | Mensagem de um bot seu, dividida entre notícias | `bot_token`, `chat_id` |
| `email` | Email diário para assinantes confirmados (double opt-in, LGPD) | `smtp_host`, `smtp_port`, `starttls`/`ssl`, `username`, `password`, `from`, `unsubscribe_base_url`, `privacy_url` |
| `slack` | Post num canal | `webhook_url` (incoming webhook) |
| `discord` | Post num canal, sem prévia de links | `webhook_url` |
| `webhook` | POST JSON assinado para a sua URL | `url`, `secret` opcional (HMAC-SHA256 em `X-Herald-Signature: t=<ts>,v1=<hex>` sobre `"<ts>.<body>"`) |
| site estático | Páginas Markdown em `docs/briefings` para o GitHub Pages | `site.enabled` |

### Telegram em cinco minutos

1. No Telegram, fale com o **@BotFather**, mande `/newbot` e escolha um nome. Ele responde com
   um token como `123456:ABC...`.
2. Abra o seu bot novo e mande qualquer mensagem, para ele poder te escrever.
3. Abra `https://api.telegram.org/bot<TOKEN>/getUpdates` no navegador e copie o número em
   `"chat":{"id": ...}`.
4. Coloque os dois valores no `.env`:
   ```
   TELEGRAM_BOT_TOKEN=123456:ABC...
   TELEGRAM_CHAT_ID=12345678
   ```
5. Mude o bloco `telegram` do `config.json` para `"enabled": true` e rode `uv run herald` sem
   `--dry-run`, que não envia nada.

### Assinantes por email

O email só vai para quem confirmou a inscrição:

```bash
uv run herald subscribers add alguem@exemplo.com --lang pt-BR --source "formulário do site"
uv run herald subscribers confirm <token>       # normalmente acionado pelo link de confirmação
uv run herald subscribers list|export|unsubscribe|delete|prune
```

Regras de consentimento, descadastro e retenção em [`docs/privacy.md`](docs/privacy.md).

## 3. Agende

**cron** (na máquina onde estão suas chaves ou o login do CLI):

```
0 6 * * 1-5  cd /caminho/para/herald && PATH=$HOME/.local/bin:/usr/bin:/bin uv run herald >> data/cron.log 2>&1
```

Isso roda às 06:00 no fuso do servidor, de segunda a sexta. O cron não carrega o seu perfil de
shell, então o `PATH` precisa incluir o `uv` (e o `claude`/`codex`, se você usa). Ligue
`schedule.skip_non_business_days` para pular feriados da B3.

**Docker**:

```bash
docker compose build
docker compose run --rm herald                      # uma execução; agende com cron/systemd
docker compose run --rm herald run --dry-run --hours 12
```

O `config.json` é montado como somente leitura. Histórico, briefings e o modelo de embeddings
ficam no volume `herald-data`.

**GitHub Actions**: o `.github/workflows/daily.yml` roda às 06:00 BRT em dias úteis. Para ligar:
- crie a variável de repositório `HERALD_DAILY=true`;
- adicione `HERALD_CONFIG_JSON` e suas chaves de API como secrets.

Só funciona com provedores de chave de API e nunca guarda dados de assinantes em cache. Também
dá para disparar manualmente.

## No dia a dia

```
herald [--config config.json] [--data-dir DIR] [--log-level INFO] run [--hours 24] [--profile ID ...] [--dry-run]
herald --hours 6                                             # o que saiu nas últimas 6 horas
herald history "Copom" [--days 30] [--profile br-economy]   # busca nos briefings anteriores
herald runs                                                  # execuções recentes
herald sources validate [--only ID] [--status unchecked]     # rechecar feeds, atualizar status + relatório
herald sources report                                        # regerar docs/sources-report.md
herald subscribers add|confirm|unsubscribe|list|export|delete|prune [EMAIL|TOKEN]
```

Notícias já publicadas não se repetem nos dias seguintes. `herald --hours 12` é atalho para
`herald run --hours 12`.

## Adicionando uma fonte

As fontes ficam em `sources/*.yaml`, agrupadas por tema. Acrescente uma entrada no arquivo que
fizer sentido:

```yaml
- id: meu-portal
  name: Meu Portal
  site: https://meuportal.com.br
  type: rss
  feed_url: https://meuportal.com.br/feed/   # opcional: o validador descobre a partir do `site`
  status: unchecked
  tier: 2                       # 1 sempre entra, 2 com limite mais apertado, 3 desligado por padrão
  paywall: false                # true: só título + lede + metadados, nunca abre o artigo
  lang: pt-BR
  route: [br-markets, br-economy]   # perfil fixo, lista de candidatos ou "auto"
```

Depois valide:

```bash
uv run herald sources validate --only meu-portal
```

O validador faz três coisas:
- encontra o feed quando só o `site` foi informado;
- confere se o feed está vivo e recente;
- grava o `status` (`ok`, `no_feed`, `dead`, `scrape_needed`, `blocked`, `unchecked`) e atualiza
  o `docs/sources-report.md`.

Só entram na execução as fontes `ok` e `unchecked` dentro de `sources.max_tier`. Entradas com
`pinned: true` mantêm o status e a nota de pesquisa manual, a menos que a fonte volte a
funcionar.

**Opções úteis de RSS** (em `options:`):
- `feeds`: feeds extras da mesma fonte;
- `timezone`: para datas sem fuso;
- `allow_undated`: para feeds sem data nos itens.

**Sites sem feed** usam `html_list` com seletores CSS:

```yaml
  type: html_list
  options:
    list_url: https://portal.febraban.org.br/
    item: article.fbr-card
    title: .fbr-card__title
    date: time.fbr-card__date
    date_format: '%d/%m/%Y'
```

**Tipos de plugin:**
- Feeds e páginas: `rss` (com extração do texto completo em fontes sem paywall), `html_list`.
- Comunidades: `hackernews`, `lobsters`, `reddit` (API OAuth oficial), `github_trending`,
  `github_releases`, `google_news`, `gdelt`.
- Dados oficiais: `bcb_focus`, `bcb_sgs`, `bcb_copom`, `bcb_normativos`, `ibge_releases`,
  `camara`, `senado`, `cvm_filings`, `sec_edgar`, `fred`, `federal_register`, `congress`.

O Herald respeita robots.txt e limites de taxa em cada redirecionamento, e se identifica com um
User-Agent descritivo. Nunca contorna paywall. Fontes que recusam acesso automatizado ficam
marcadas como `blocked` e são deixadas de lado.

### Credenciais de API opcionais

| Variável | Libera |
|---|---|
| `FRED_API_KEY` | Séries do FRED e datas de divulgação de BLS/BEA na agenda |
| `CONGRESS_API_KEY` | Projetos de lei do Congresso dos EUA |
| `SEC_USER_AGENT` | Formulários 8-K da SEC (precisa conter seu contato, exigência da SEC) |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | Reddit pela API oficial |
| `GITHUB_TOKEN` | Limites maiores na API do GitHub |

Sem elas, as fontes afetadas são puladas e aparecem como `skipped` no relatório.

## Ajustando o conteúdo

**Perfis** ficam em `profiles/*.md`. Cada um tem:
- front matter YAML: palavras-chave do pré-filtro, exclusões, uma descrição usada na
  similaridade por embeddings, a nota mínima e os limites de itens;
- um corpo com as seções `# Relevant`, `# Ignore`, `# Scoring rubric (0–10)` e `# Output`. A
  rubrica decide o que o modelo considera importante.

Para mudar `threshold` e `max_items` de um perfil, use o `config.json`.

Perfis incluídos:
- Brasil: `br-markets`, `br-economy`, `br-politics`, `br-regulatory`, `br-fintech`,
  `br-tech-startups`;
- EUA: `us-markets`, `us-economy-fed`, `us-politics`, `us-regulatory`;
- mundo: `global-tech-ai`, `global-fintech-crypto`, `global-macro`.

**Watchlists** no `config.json` cobrem tickers da B3 e dos EUA, empresas, pessoas e
palavras-chave. Tudo que bate nelas sempre chega ao modelo. Elas também definem de quais empresas
o Herald busca fatos relevantes na CVM e 8-Ks na SEC.

**Agenda.** Ela cobre:
- Copom (datas na config, porque o BCB não tem API pública de calendário);
- Boletim Focus (segundas, deslocado em feriados da B3);
- divulgações do IBGE;
- FOMC;
- divulgações de BLS/BEA;
- eventos manuais, como balanços.

```json
"calendars": {
  "copom_dates": ["2027-01-27", "2027-03-17"],
  "manual": [{"date": "2027-02-05", "country": "BR", "kind": "earnings", "title": "Itaú (ITUB4): resultado do 4T26"}]
}
```

**Política** usa veículos de todo o espectro. Cada fonte de política tem um rótulo `spectrum`, e
toda execução mostra a mistura de rótulos entre candidatas e selecionadas. As entradas relatam os
fatos comuns à cobertura e atribuem as afirmações.

**Cópias de agência** são detectadas pelos créditos e viram uma única notícia que cita a agência
(Agência Brasil, Estadão Conteúdo, Folhapress, Reuters, AP, Bloomberg, AFP, EFE).

### Referência de configuração

`config.json` mais `.env`. Qualquer texto pode referenciar variáveis de ambiente como `${VAR}` ou
`${VAR:-padrão}`, para que segredos fiquem fora do `config.json`. O esquema completo, com os
padrões, está em `src/herald/config.py`.

| Seção | Controla |
|---|---|
| `window_hours`, `timezone`, `schedule` | Janela de tempo, fuso, pular feriados da B3/NYSE |
| `sources` | Arquivos do catálogo, `max_tier`, listas de liga/desliga, limites por tier, rate limits |
| `profiles` | Quais perfis rodam; ajustes de `threshold`/`max_items` por perfil |
| `watchlists` | Tickers, empresas, pessoas, palavras-chave; documentos de CVM/SEC |
| `prefilter`, `embeddings`, `cluster`, `routing` | A etapa barata de relevância e o agrupamento |
| `ai.scoring`, `ai.enrichment`, `ai.pricing` | Provedores, modelos, tabela de preços do relatório |
| `digest` | Limite global, ordem dos perfis, grupos Brasil/EUA/mundo com limites, diversidade |
| `output` | Idiomas (`["pt-BR", "en"]`) e o idioma principal |
| `history` | Janela para não repetir notícias e retenção |
| `calendars` | Provedores da agenda, datas do Copom, eventos manuais |
| `site` | Site estático em Markdown para o GitHub Pages |
| `notifiers` | Canais de entrega |

## Servidor MCP

O `herald-mcp` (stdio) expõe cada etapa do pipeline e a busca no histórico. Um agente pode rodar
uma etapa, inspecionar, mudar uma nota mínima e continuar:

- etapas: `herald_fetch`, `herald_prefilter`, `herald_cluster`, `herald_score`, `herald_select`,
  `herald_enrich`, `herald_render`;
- execuções: `herald_run`, `herald_get_run`, `herald_list_runs`;
- histórico: `herald_history_search`.

```json
{ "mcpServers": { "herald": { "command": "uv", "args": ["--directory", "/caminho/para/herald", "run", "herald-mcp"],
  "env": { "HERALD_CONFIG": "/caminho/para/herald/config.json" } } } }
```

## Desenvolvimento

```bash
uv sync
uv run pytest -q                                      # só fixtures gravadas, sem rede
uv run ruff check src tests && uv run ruff format src tests
```

**Novo tipo de fonte:** crie uma subclasse de `herald.sources.base.Source`, defina `type`,
implemente `async fetch(since) -> list[Item]`, decore com `@register` e adicione um teste com
fixture.

**Novo canal de entrega:** crie uma subclasse de `herald.notify.Notifier` e implemente
`async send(briefing)`.

**Novo provedor de IA:** implemente `complete()` (veja `herald.ai.base.LLM`) e registre em
`make_llm`.

## Licença

MIT © Felipe Bossolani
