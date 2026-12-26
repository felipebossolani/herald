# Agendamento

O Herald é um job, não um servidor: rode-o uma vez por dia com cron, Docker ou GitHub Actions.
Para o bot do Telegram, que fica rodando o tempo todo, veja
[Canais](channels.md#bot-do-telegram-para-assinantes).

## cron

Na máquina onde ficam suas chaves ou o login do CLI, salve o horário no `config.json` e deixe o
cron chamar o Herald a cada 15 minutos:

```bash
herald schedule set 06:15        # the start time, in config.json's timezone
herald schedule days 1-5         # optional: Monday to Friday; every day by default
```

```
*/15 * * * *  cd /path/to/herald && PATH=$HOME/.local/bin:/usr/bin:/bin uv run herald run --scheduled >> data/cron.log 2>&1
```

Isso precisa do `crontab` e do daemon do cron rodando, que faltam em alguns servidores Linux:
instale o `cron` (Debian, Ubuntu) ou o `cronie` (Fedora, RHEL, Arch) e ative o serviço dele. Até lá
nada roda, diga o que disser o `herald schedule`.

Cada chamada calcula o que está na hora no `timezone` do `config.json` e roda. Um horário fica
pendente desse momento até 3 horas depois, para as categorias dele que ainda não rodaram no dia
(o `data/herald.db` guarda o dia em que cada categoria rodou pela última vez), então uma chamada
perdida porque a máquina estava desligada ou uma execução ainda estava rodando é recuperada na
chamada seguinte, e um horário perto da meia-noite funciona na virada da data. Uma execução que
falha é tentada mais uma vez numa chamada seguinte dentro dessas 3 horas; se falhar de novo, as
categorias dela esperam o dia seguinte. `days` usa a sintaxe de dias da semana do cron (`1-5`,
`0,6`; `0` ou `7` é domingo); `herald schedule days all` volta para todo dia. Mudar o horário
depois é um comando `herald schedule`: a linha do cron não muda nunca, e nenhuma categoria roda
duas vezes no mesmo dia (uma que já rodou espera o dia seguinte). O `run --scheduled` sem horário
no `config.json` para com uma dica para rodar `herald schedule set HH:MM`. Ele não aceita
`--dry-run`: para ver o que uma edição enviaria, rode `herald run --dry-run --profile <category>`.

Uma chamada sem nada pendente sai na hora com código 0 e registra no máximo uma linha por hora,
`not due: next edition <dia> <hora> <fuso>; nothing to do`, então o `data/cron.log` mostra que o
cron está chamando. Uma execução agendada por vez: uma chamada que encontra outra ainda rodando
(ela segura o `data/schedule.lock`) registra `busy: ...`, sai com 0, e o que está pendente roda na
chamada seguinte. As linhas de log saem no fuso do briefing, com o deslocamento de UTC.

O cron lê o agendamento no fuso da máquina, quase sempre UTC num servidor, e a maioria das
versões do cron não aceita outro; assim nem esse fuso nem a mudança de horário de verão mexem no
briefing, e os dias da semana são os seus, não os do servidor. Com uma chamada a cada 15 minutos,
um horário num quarto de hora (06:00, 06:15, 06:30, 06:45) começa no minuto; qualquer outro
começa no quarto de hora seguinte.

O cron não carrega o perfil do seu shell, então o `PATH` precisa incluir o `uv` (e o
`claude`/`codex`, se você os usar). Defina `schedule.skip_non_business_days` como `true` para
pular os feriados da B3.

**Comece com folga.** Uma execução leva um tempo: busca todas as fontes, calcula os embeddings das
notícias e, com um provedor de IA, espera o modelo. Sem IA, algumas centenas de fontes levam de 4
a 7 minutos em 2 vCPUs, e a mesma configuração pode variar pela metade de uma execução para outra,
quase tudo na busca ([Primeiros passos](getting-started.md#como-funciona)). Meça em vez de chutar:
todo relatório de execução começa com `took 12m 05s`, e o `herald runs` lista a duração de cada
execução. Rode `HERALD_AI_PROVIDER=none herald --dry-run` (de graça) e depois uma execução de
verdade, que reaproveita os embeddings da primeira e por isso mostra menos do que uma execução
agendada leva. Pegue o tempo da primeira, some os tempos de `score` e `enrich` da de verdade, que
estão no log, some uma margem (um terço, no mínimo cinco minutos) e comece esse tanto antes
da hora em que você quer ler. Fique de olho no `took` do `data/cron.log` quando acrescentar categorias ou
idiomas.

### Horários por categoria

Uma categoria pode ter o seu próprio horário; as outras usam o padrão. Por exemplo esportes às
07:00, quando os resultados da noite já saíram, mercados Brasil às 20:00, depois do fechamento, e o
resto às 06:15:

```bash
herald schedule                          # every category: on/off, time (own or default), days
herald schedule set 06:15                # the default time
herald schedule set br-sports 07:00      # category ids, numbers or groups, as in `categories`
herald schedule set sports 07:00         # a group sets every category in it
herald schedule reset br-sports          # back to the default time
herald schedule days 1-5                 # or: herald schedule days all
```

O `herald schedule` mostra os dias só das categorias ligadas, e `not scheduled` em todas elas
enquanto não há horário padrão.

Os horários ficam salvos no `config.json`:

```json
"schedule": {"time": "06:15", "days": "1-5", "categories": {"br-sports": "07:00", "br-markets": "20:00"}}
```

Cada horário diferente é uma edição: uma execução das categorias ligadas que o usam, e só delas,
então ela busca só as fontes que as alimentam. Categorias com o mesmo horário saem juntas. A edição
padrão leva também os calendários (a seção Agenda); quando nenhuma categoria ligada usa o
horário padrão, quem leva é a edição mais cedo. `days` vale para todas as edições. Quando duas
edições estão pendentes na mesma chamada, elas rodam uma depois da outra.

- **Entrega.** Cada edição é uma mensagem própria. Uma que não seja a padrão diz qual é no título
  ou no assunto do email, como `Herald — quarta-feira, 2 de dezembro de 2026 · 20:00`. Os
  assinantes do bot do Telegram recebem só as edições com alguma categoria que eles seguem, mais
  a agenda da edição que a leva.
- **Sem repetição.** Uma notícia publicada numa edição não se repete numa edição seguinte, do
  mesmo jeito que as notícias não se repetem nos dias seguintes.
- **Arquivos.** A edição padrão grava `data/briefings/<date>.<lang>.md`, como antes; as outras,
  `<date>.<HHMM>.<lang>.md`, como `2026-12-02.2000.pt-BR.md`; uma categoria movida para um
  horário que já saiu naquele dia ganha o horário da chamada que a roda, para nenhuma edição
  sobrescrever outra (um dry run acrescenta `.dry-run`). O
  `/today` do bot e a ferramenta MCP `herald_briefing` devolvem todas as edições do dia mais
  recente, em ordem de horário; o `herald notify preview` mostra cada uma como uma mensagem própria;
  com o `site` ligado, cada edição ganha a sua página.
- O `herald runs` mostra as categorias que cada execução cobriu; `all enabled` é uma execução de
  todas as categorias ligadas naquele momento.
- Ligar e desligar categorias continua com o `herald categories`. Uma categoria desligada guarda o
  seu horário, que volta a valer quando ela é religada; `schedule set` numa categoria desligada
  salva o horário e avisa.

### Uma execução por dia num horário fixo

Crontabs escritos antes do `run --scheduled` continuam funcionando: uma execução de todas as
categorias ligadas, na hora que começa no `--at`, seja o que for que o `schedule` diga.

```
10 * * * *  cd /path/to/herald && PATH=$HOME/.local/bin:/usr/bin:/bin uv run herald run --at 06:10 --days 1-5 >> data/cron.log 2>&1
```

`--at 06:10` roda o briefing só na hora que começa às 06:10 no `timezone` do `config.json`, e
`--days 1-5` só de segunda a sexta nesse fuso. Para todo dia, deixe o `--days` de fora: todo dia é
o padrão. Não escreva `--days *` num crontab: o cron roda a linha com `sh` na sua pasta pessoal,
que troca um `*` solto pelos nomes dos arquivos dali, e toda chamada falha; ponha aspas
(`--days "*"`) se precisar escrevê-lo. Todas as outras chamadas saem na hora com código 0 e
registram uma linha, `not due: runs at 06:10 <fuso> ...`. Mantenha o minuto do cron igual ao
minuto do `--at` para a execução começar na hora. O minuto do cron só muda quando um dos dois fusos
tem meia hora de diferença (Índia, Irã, Terra Nova, centro da Austrália): converta-o, por exemplo
com `date -d 'TZ="Asia/Kolkata" 06:10' +%M` no Linux.

## Docker

A partir de um clone, com o `compose.yaml` (ele constrói a imagem localmente):

```bash
cp config.example.json config.json && cp .env.example .env   # the files must exist before mounting
docker compose build
docker compose run --rm herald init                 # onboarding inside the container
docker compose run --rm herald                      # one run; schedule with cron/systemd
docker compose run --rm herald run --dry-run --hours 12
```

`config.json` e `.env` são montados com leitura e escrita, para que `init` e `categories` possam
salvar suas escolhas. Histórico, briefings e o modelo de embeddings ficam no volume `herald-data`.
Cada versão com tag também publica uma imagem pronta, `ghcr.io/felipebossolani/herald:<version>`,
gerada pelo `.github/workflows/release.yml` depois que os testes isolados passam. A imagem Docker só
funciona com provedores de chave de API; `claude-code` e `codex` precisam do host, onde o CLI está
logado. As mudanças de cada versão estão no [`CHANGELOG.md`](../../CHANGELOG.md).

Com a imagem publicada em vez de um clone, prepare tudo como em
[Primeiros passos](getting-started.md#rodar-a-imagem-docker), salve o horário com a mesma linha
`docker run` terminando em `schedule set 06:15` e agende essa linha (sem `-it`) no cron a cada 15
minutos com `run --scheduled` como [acima](#cron), por exemplo:

```
*/15 * * * *  cd /path/to/herald && docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta run --scheduled >> data/cron.log 2>&1
```

## GitHub Actions

O `.github/workflows/daily.yml` roda às 06:00 BRT, de segunda a sexta (a linha `cron` está em
UTC): uma execução por dia com todas as categorias, seja o que for que o `schedule` diga. Horários
por categoria precisam de uma máquina com cron. Para ligá-lo no seu fork:
- defina a variável de repositório `HERALD_DAILY=true`;
- adicione o seu `config.json` como o secret `HERALD_CONFIG_JSON`;
- adicione cada variável que você preencheu no `.env` como um secret com o mesmo nome.

```bash
gh variable set HERALD_DAILY --body true
gh secret set HERALD_CONFIG_JSON < config.json
gh secret set ANTHROPIC_API_KEY    # prompts for the value
```

O workflow passa cada variável do `.env.example` a partir do secret com o mesmo nome; um secret
que você não definiu chega vazio, e o Herald o trata como não definido:

| Secrets | Para |
|---|---|
| `HERALD_AI_PROVIDER`, `HERALD_SCORING_MODEL`, `HERALD_ENRICH_MODEL` | O provedor de IA (`anthropic` quando não definido) e seus modelos |
| `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `OPENROUTER_API_KEY`, `OPENCODE_API_KEY`, `GEMINI_API_KEY` | A chave do provedor |
| `FRED_API_KEY`, `CONGRESS_API_KEY`, `SEC_USER_AGENT` | APIs de dados dos EUA e o contato que a SEC pede |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | As fontes do Reddit |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Telegram |
| `SMTP_FROM`, `HERALD_UNSUBSCRIBE_URL`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD`, `RESEND_API_KEY` | Email |
| `SLACK_WEBHOOK_URL`, `DISCORD_WEBHOOK_URL`, `TEAMS_WEBHOOK_URL`, `GOOGLE_CHAT_WEBHOOK_URL` | Slack, Discord, Teams, Google Chat |
| `HERALD_WEBHOOK_URL`, `HERALD_WEBHOOK_SECRET`, `HERALD_WEBHOOK_TOKEN` | O webhook |
| `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID` | WhatsApp |
| `MATRIX_TOKEN` | Matrix |
| `NTFY_TOPIC`, `NTFY_TOKEN`, `PUSHOVER_TOKEN`, `PUSHOVER_USER` | ntfy e Pushover |
| `GITHUB_TOKEN` | O limite de requisições da fonte do GitHub: é o token do próprio workflow, nada a adicionar |
| `HERALD_MCP_TOKEN` | Não é usado pela execução diária |

Ele funciona com os provedores de chave de API (`anthropic`, `openai`, `openrouter`, `opencode`,
`gemini`) e com `none`; `claude-code` e `codex` precisam do seu CLI logado, e `ollama` de um
servidor que o runner alcance. Todos os canais funcionam, menos o email: os dados de assinantes
(`data/subscribers.db`) nunca vão para o cache do Actions, então envie o email de um host seu.
Você também pode iniciá-lo à mão: `gh workflow run daily.yml`, com `-f dry_run=true` para não
enviar nada.
