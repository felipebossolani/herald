# Agendamento

O Herald é um job, não um servidor: rode-o uma vez por dia com cron, Docker ou GitHub Actions.
Para o bot do Telegram, que fica rodando o tempo todo, veja
[Canais](channels.md#bot-do-telegram-para-assinantes).

## cron

Na máquina onde ficam suas chaves ou o login do CLI:

```
0 6 * * 1-5  cd /path/to/herald && PATH=$HOME/.local/bin:/usr/bin:/bin uv run herald >> data/cron.log 2>&1
```

Isso roda às 06:00 no fuso horário do servidor, de segunda a sexta. O cron não carrega o perfil do
seu shell, então o `PATH` precisa incluir o `uv` (e o `claude`/`codex`, se você os usar). Defina
`schedule.skip_non_business_days` como `true` para pular os feriados da B3.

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
[Primeiros passos](getting-started.md#rodar-a-imagem-docker) e agende no cron a mesma linha
`docker run` (sem `-it`), por exemplo:

```
0 6 * * 1-5  cd /path/to/herald && docker run --rm --user "$(id -u):$(id -g)" -v "$PWD/config.json:/app/config.json" -v "$PWD/.env:/app/.env" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta >> data/cron.log 2>&1
```

## GitHub Actions

O `.github/workflows/daily.yml` roda às 06:00 BRT, de segunda a sexta. Para ligá-lo:
- defina a variável de repositório `HERALD_DAILY=true`;
- adicione `HERALD_CONFIG_JSON` e suas chaves de API como secrets.

Ele só funciona com provedores de chave de API e nunca guarda dados de assinantes em cache. Você
também pode iniciá-lo à mão.
