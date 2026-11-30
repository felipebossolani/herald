<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/brand/lockup-dark.svg">
    <img src="docs/brand/lockup.svg" alt="Herald" width="300">
  </picture>
</p>

**Seu arauto matinal.** Um briefing diário open source, com curadoria feita por IA. O foco é o
Brasil, com cobertura da América Latina e cobertura completa de EUA, Europa, Ásia-Pacífico, Oriente Médio, África e mundo: tecnologia, IA, fintech, meios de
pagamento, cripto, mercados, economia, política, regulação e esportes, além de ciência, saúde,
clima e energia, cultura e startups. Você escolhe as categorias que quer acompanhar. Cada edição sai em português e em inglês.

🇺🇸 [Read in English](README.md) · Site: [felipebossolani.github.io/herald/pt](https://felipebossolani.github.io/herald/pt/)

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
       busca ~690 fontes → normaliza → descarta o já publicado → pré-filtro (sem LLM)
       → agrupa → pontua (modelo barato) → seleciona (notas mínimas, limites, diversidade)
       → escreve (modelo forte, pt-BR + en numa chamada) → gera Markdown
       → entrega (Telegram, email, Slack, Discord, Teams, Google Chat, webhook, site estático)
       → grava histórico → sai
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
[`docs/privacy.md`](docs/privacy.md) · Marca: [`docs/brand`](docs/brand/README.md)

## Começo rápido

Requer Python 3.12+ e [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/felipebossolani/herald && cd herald
uv sync --extra embed            # 'embed' instala embeddings multilíngues locais (fastembed)

uv run herald init               # onboarding: cria config.json e .env, pergunta provedor e categorias
# preencha a chave do provedor no .env, se ele precisar (veja abaixo)

uv run herald --dry-run          # gera data/briefings/<data>.*.md, não envia nem grava nada
uv run herald                    # execução real: entrega nos canais ligados e grava histórico
```

O `herald init` faz duas perguntas:
- qual provedor de IA usar, gravado como `HERALD_AI_PROVIDER` no `.env`;
- quais categorias acompanhar, gravadas em `profiles.enabled` no `config.json`.

Em scripts, passe as duas respostas como flags:
`herald init --provider anthropic --categories br eu-politics sports`.

**Teste sem custo**, sem nenhuma chave: `HERALD_AI_PROVIDER=none uv run herald --dry-run`. A
relevância do pré-filtro vira a nota e as entradas usam o texto do próprio feed.

## 1. Escolha suas categorias

Uma categoria é um tema numa região, como "Mercados Brasil" ou "Política Europa", ou um tema
acompanhado em todas as regiões, como "Ciência", com fontes brasileiras e globais. Cada uma é um
perfil em `profiles/`, com regras de relevância e rubrica de nota próprias. São 34:

| Região | Categorias |
|---|---|
| Brasil | `br-markets`, `br-economy`, `br-politics`, `br-regulatory`, `br-fintech`, `br-tech-startups`, `br-sports` |
| América Latina | `latam-economy`, `latam-politics`, `latam-tech` |
| Estados Unidos | `us-markets`, `us-economy-fed`, `us-politics`, `us-regulatory`, `us-sports` |
| Europa | `eu-markets`, `eu-economy`, `eu-politics`, `eu-regulatory`, `eu-sports` |
| Ásia-Pacífico | `apac-economy`, `apac-tech`, `apac-politics` |
| Oriente Médio e África | `mea-geopolitics`, `mea-economy`, `mea-fintech` |
| Global | `global-tech-ai`, `global-fintech-crypto`, `global-macro` |
| Temas | `science`, `health`, `climate-energy`, `culture`, `startups-vc` |

Mude quando quiser:

```bash
herald categories list                  # todas as categorias, [x] = acompanhada (--lang en para nomes em inglês)
herald categories add sports            # adiciona as três categorias de esporte
herald categories remove us-sports
herald categories set br eu-politics    # substitui a seleção inteira
```

Onde um id de categoria é aceito, também valem:
- o número mostrado pelo `list`;
- uma região: `br`, `latam`, `us`, `eu`, `apac`, `mea`, `global`;
- `topics` (as cinco categorias de temas);
- `sports` (as três categorias de esporte);
- `all`.

Fontes de categorias que você não acompanha nem são buscadas, então uma seleção menor também deixa
a execução mais rápida. A config de exemplo acompanha as 13 categorias de negócios e política, sem
América Latina, Europa, Ásia-Pacífico, Oriente Médio e África, temas ou esportes.

## 2. Escolha o provedor de IA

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
  com esses provedores. Eles também não funcionam dentro da imagem Docker, que não tem um CLI
  logado: com esses provedores, rode o Herald no host (cron).
- **Execuções sem supervisão:** o login pelo navegador expira depois de um tempo. Para uma tarefa
  diária, rode `claude setup-token` uma vez num terminal, guarde o token num arquivo que só você
  lê, exporte como `CLAUDE_CODE_OAUTH_TOKEN` no script do cron e ligue
  `"use_oauth_token_env": true` em `ai.scoring` e `ai.enrichment`. Assim o Herald deixa o CLI ler
  essa variável; ele mesmo nunca lê nem guarda o valor. Sem a opção, a variável é removida como
  as outras.
- É para uso pessoal. Os termos da Anthropic reservam o login da assinatura para uso individual;
  um briefing enviado para outras pessoas deve usar chave de API.

## 3. Receba o briefing

Ligue um ou mais canais na lista `notifiers` do `config.json` (`"enabled": true`). Cada canal
escolhe seus próprios `languages`.

| Canal | O que você recebe | Chaves de config |
|---|---|---|
| `telegram` | Mensagem de um bot seu, dividida entre notícias; com `subscribers`, um briefing pessoal para cada pessoa inscrita no bot ([abaixo](#bot-do-telegram-para-assinantes)) | `bot_token`, `chat_id`, `subscribers`, `privacy_url` |
| `email` | Email diário para assinantes confirmados (double opt-in, LGPD), por SMTP ou pela API do Resend ([abaixo](#assinantes-por-email)) | `transport`, `from`, `unsubscribe_base_url`, `privacy_url`, `logo_url`; SMTP: `smtp_host`, `smtp_port`, `starttls`/`ssl`, `username`, `password`; Resend: `api_key` |
| `slack` | Post num canal | `webhook_url` (incoming webhook) |
| `discord` | Post num canal, sem prévia de links | `webhook_url` |
| `teams` | Adaptive Cards num canal do Microsoft Teams por um webhook do Workflows ([abaixo](#microsoft-teams-webhook-do-workflows)) | `webhook_url`, `interval_s` |
| `google_chat` | Cards num espaço do Google Chat, uma conversa por dia ([abaixo](#google-chat-webhook-do-espaço)) | `webhook_url`, `interval_s` |
| `webhook` | Eventos JSON versionados para qualquer plataforma de agentes ou serviço seu ([abaixo](#webhook-para-agentes)) | `url`, `auth`, `headers`, `events`, `format`/`template` |
| `whatsapp` | Um template aprovado (data, número de notícias, 3 principais manchetes, link opcional) ou o texto completo, pela Cloud API oficial da Meta ([abaixo](#whatsapp-cloud-api-oficial)) | `phone_number_id`, `access_token`, `recipients`, `template`, `mode` |
| `matrix` | Uma mensagem numa sala de qualquer homeserver, formatada em HTML, dividida abaixo do limite de tamanho de evento ([abaixo](#matrix)) | `homeserver`, `access_token`, `room_id` |
| `ntfy` | Um push no celular: data, número de notícias, 3 principais manchetes, link para a página ([abaixo](#push-no-celular-ntfy-e-pushover)) | `server`, `topic`, `token`, `priority` |
| `pushover` | O mesmo push pelo Pushover ([abaixo](#push-no-celular-ntfy-e-pushover)) | `token`, `user`, `device`, `priority` |
| site estático | Páginas HTML mais RSS, Atom e JSON Feed por idioma ([abaixo](#site-estático-e-feeds)) | `site.enabled`, `base_url`, `feed_days` |

**Quando uma execução falha**, você recebe um aviso curto em vez de silêncio: os canais Telegram,
Slack, Discord, Teams, Google Chat, Matrix, ntfy e Pushover ligados recebem o erro (os canais de
push com prioridade mais alta) e o caminho do relatório da execução (no Telegram, só o `chat_id`,
nunca os assinantes do bot), e cada webhook
recebe um evento `run.failed` (tire-o dos `events` dele para não receber). O email (seus
assinantes) e o WhatsApp nunca recebem avisos, a menos que você coloque `"alerts": true` neles
(no WhatsApp, veja a ressalva das 24 horas [abaixo](#whatsapp-cloud-api-oficial)); use
`"alerts": false` para silenciar um canal. Uma execução também conta como falha
quando o provedor de IA não responde nenhuma chamada de pontuação ou de redação (login expirado,
sem crédito), então você nunca recebe um briefing vazio.

### Teste um canal sem ter conta

`herald notify preview` mostra as requisições exatas que cada canal habilitado enviaria (método,
URL, cabeçalhos e corpo, ou o e-mail no caso do SMTP) sem acessar a rede. Cada canal roda o seu
código normal contra um fake que grava tudo e responde como o fornecedor; qualquer outra tentativa
de conexão é recusada. Tokens, assinaturas e URLs de webhook são ocultados, e telefones, ids de
chat e e-mails são mascarados, então dá para colar a saída numa issue.

```bash
# o último briefing guardado, todos os canais habilitados
uv run herald notify preview
# um briefing de exemplo embutido (e assinantes de exemplo), um canal mesmo desabilitado
WHATSAPP_TOKEN=dummy WHATSAPP_PHONE_NUMBER_ID=123 \
  uv run herald --config config.example.json notify preview --sample --channel whatsapp
# o alerta de execução com falha em vez do briefing
uv run herald notify preview --sample --alert
```

As credenciais só precisam estar preenchidas, não válidas, então você confere o que o WhatsApp ou
qualquer outro canal enviaria antes de abrir conta no fornecedor. Sem `--sample` ele lê
`data/briefings/<date>.<lang>.md` (`--date`, por padrão o mais recente), as notícias da execução
daquele dia e uma cópia somente leitura dos seus assinantes; nada é gravado. `--sample` ignora
`--date`.

`herald notify send` aceita as mesmas opções e entrega de verdade, mostrando só o resultado de
cada entrega (código de saída 1 quando alguma falha). Com `--sample` ele envia o briefing de
exemplo, mas nunca assinantes de exemplo: os destinatários vêm do seu banco, então use um
`--data-dir` descartável para testar. Os passos por canal para um lançamento estão em
[`docs/release-checklist.md`](docs/release-checklist.md).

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

### Bot do Telegram para assinantes

O mesmo bot pode ter assinantes: qualquer pessoa que abrir o bot pode se inscrever, escolher
categorias e pedir o briefing mais recente, e cada assinante recebe o briefing diário no seu
idioma, só com as categorias que segue.

1. Coloque `"subscribers": true` (e `"enabled": true`) no bloco `telegram`. O `chat_id` passa a
   ser opcional: se estiver preenchido, continua recebendo o briefing completo nos seus
   `languages` e os avisos de falha. Os assinantes recebem qualquer idioma de
   `output.languages`, o que tiverem escolhido.
2. Suba o bot, que responde aos comandos por long polling (não precisa de URL pública):
   ```bash
   uv run herald bot telegram
   ```
3. Rode o briefing diário na mesma máquina (ou no mesmo volume Docker), porque os assinantes
   ficam em `data/subscribers.db`. O workflow do GitHub Actions não guarda esse arquivo.

| Comando | O que faz |
|---|---|
| `/start` | Explica o que o bot envia e guarda, com um botão de confirmação (double opt-in). Só um `/start confirm` do mesmo chat em até 24 horas inscreve, então um link não pula a explicação |
| `/stop` | Cancela a inscrição |
| `/today` | O briefing mais recente, só com as suas categorias |
| `/categories` | As categorias que este Herald publica, marcando as que você segue |
| `/follow <id>`, `/unfollow <id>` | Muda suas categorias; ids ou grupos (`br`, `us`, `eu`, `global`, `sports`, `all`). Enquanto você segue tudo, o primeiro `/follow` restringe ao que você escolher |
| `/lang pt` ou `/lang en` | Idioma do briefing e das respostas |
| `/privacy`, `/export`, `/delete` | O que está guardado, uma cópia disso e o apagamento |
| `/help` | A lista de comandos |

O bot lê só comandos enviados a ele em conversas privadas e responde no idioma do assinante. Se
alguém bloquear o bot, a próxima entrega marca aquele chat como desinscrito. Como operador, você
atende pedidos sobre dados com `herald subscribers export|unsubscribe|delete
telegram:<chat_id>`. As regras de consentimento e retenção estão em
[`docs/privacy.md`](docs/privacy.md).

Para manter o bot rodando, use uma unit de usuário do systemd,
`~/.config/systemd/user/herald-bot.service`:

```ini
[Unit]
Description=Herald Telegram bot
After=network-online.target

[Service]
WorkingDirectory=%h/herald
ExecStart=%h/.local/bin/uv run herald bot telegram
Restart=on-failure
RestartSec=10

[Install]
WantedBy=default.target
```

```bash
systemctl --user daemon-reload
systemctl --user enable --now herald-bot
loginctl enable-linger "$USER"      # continua rodando depois que você sai da sessão
journalctl --user -u herald-bot -f  # logs
```

Ou com Docker (ele divide o volume `herald-data` com a execução diária):

```bash
docker compose --profile bot up -d bot
docker compose logs -f bot
```

### WhatsApp (Cloud API oficial)

O Herald fala só com a WhatsApp Business Cloud API oficial da Meta
(`POST https://graph.facebook.com/<version>/<phone_number_id>/messages`). Não há automação do
WhatsApp Web nem biblioteca não oficial: elas violam os termos de uso e fazem números serem
banidos.

**A regra das 24 horas.** Uma empresa só pode mandar mensagens livres até 24 horas depois da
última mensagem que o destinatário mandou para ela (a janela de atendimento). Fora dessa janela,
que é o caso normal de um briefing matinal, só passa um **template aprovado**. Por isso há dois
modos:

- `"mode": "template"` (padrão): um template curto com a data, o número de notícias, as 3
  principais manchetes e, opcionalmente, um botão que abre a página do briefing.
- `"mode": "text"`: o briefing completo em texto, dividido abaixo do limite de 4096 caracteres. A
  Meta só entrega para quem escreveu para o seu número nas últimas 24 horas; os demais recebem o
  erro 131047 (re-engagement required).

**Configure a Meta (uma vez):**

1. Crie uma conta Meta Business e um app do tipo *Business* em
   [developers.facebook.com](https://developers.facebook.com/) e adicione o produto
   **WhatsApp**. A Meta dá um **número de teste** gratuito para desenvolvimento. Ele só envia para
   os números que você adiciona e verifica em *WhatsApp > API Setup*; qualquer outro recebe o erro 131030.
2. Copie o **Phone number ID** em *API Setup*. O token de acesso temporário dessa página expira
   em cerca de um dia. Para execuções diárias, crie um **System User** nas Configurações do
   Negócio, dê a ele o app e a conta do WhatsApp e gere um token com
   `whatsapp_business_messaging` e `whatsapp_business_management`.
3. No WhatsApp Manager, crie um template chamado `herald_daily` na categoria *Utility* (a Meta
   pode reclassificá-lo como *Marketing*, que custa mais) com uma tradução por idioma do
   briefing: *English (US)* (`en_US`) e/ou *Portuguese (BR)* (`pt_BR`). O corpo precisa ter
   exatamente cinco variáveis, nesta ordem: data, número de notícias, manchetes 1 a 3. Texto
   sugerido:

   ```
   Your Herald briefing for {{1}} is ready: {{2}} stories.

   1. {{3}}
   2. {{4}}
   3. {{5}}

   Reply STOP to stop receiving it.
   ```

   ```
   Seu Herald de {{1}} está pronto: {{2}} notícias.

   1. {{3}}
   2. {{4}}
   3. {{5}}

   Responda PARAR para não receber mais.
   ```

   Botão de link opcional: se você publica o site estático com `site.base_url`, adicione um botão
   *Visit website* com URL dinâmica `<site.base_url>/{{1}}` (valor de exemplo
   `2026-11-30.pt-BR.html`) e use `"url_button": true`. O prefixo da URL no template precisa ser
   exatamente o `site.base_url` sem a barra final, seguido de `/`. O Herald envia só o nome da
   página (`<data>.<idioma>.html`) e a Meta completa a URL. O `url_button` exige `site.base_url`,
   e um template sem esse botão recusa o parâmetro extra (erro 132000). A revisão pode levar até
   24 horas.
4. Coloque os valores no `.env` e ligue o bloco `whatsapp` no `config.json`:
   ```
   WHATSAPP_TOKEN=EAAG...
   WHATSAPP_PHONE_NUMBER_ID=106540352242922
   ```
   ```json
   {
     "type": "whatsapp", "enabled": true, "languages": ["pt-BR"],
     "phone_number_id": "${WHATSAPP_PHONE_NUMBER_ID}", "access_token": "${WHATSAPP_TOKEN}",
     "recipients": ["+5511999990000"], "mode": "template", "template": "herald_daily"
   }
   ```

Outras chaves: `api_version` (versão da Graph API, padrão `v27.0`), `template_languages` (idioma
do Herald para o código da Meta, padrão `{"pt-BR": "pt_BR", "en": "en_US"}`), `url_button`
(padrão `false`) e `alert_template` (abaixo). Cada destinatário recebe todos os idiomas de
`languages`, então use um idioma por bloco.

**Avisos.** O WhatsApp só recebe avisos de falha com `"alerts": true`. Sem mais configuração o
aviso é um texto livre, e a Meta o recusa (erro 131047) a menos que o destinatário tenha escrito
para o seu número nas últimas 24 horas, o que em geral não acontece. Para avisos que sempre
chegam, crie um segundo template *Utility*, por exemplo `herald_alert` com o texto
`O Herald falhou em {{1}}: {{2}}. Veja o relatório da execução.`, e use
`"alert_template": "herald_alert"`. As duas variáveis são a data e o texto do aviso (numa linha
só, com até 500 caracteres).

**Destinatários e consentimento.** Escreva os números em E.164 (`+`, código do país, DDD e número,
como em `+5511999990000`). Só adicione um número depois que a pessoa concordou explicitamente em
receber o briefing no WhatsApp. Guarde quando e como ela concordou. O Herald ainda não trata
respostas `STOP` / `PARAR` automaticamente (isso vem com o bot interativo). Até lá, quando alguém
pedir para sair, tire o número de `recipients` no mesmo dia.

**Erros.** Os códigos de erro da Meta viram uma linha legível no relatório da execução: 131047
(janela de 24 horas fechada), 131026 (não entregável), 131030 (fora da lista do número de teste),
132001 (template inexistente ou não aprovado nesse idioma), 132000/132018 (variáveis não batem
com o template), 190 (token expirado) e 130429 (limite de taxa). Respostas 429 e 5xx, falhas de
conexão e os códigos transitórios da Meta (2, 4, 80007, 130429, 131000, 131016, 131056, 133004)
são tentados de novo no máximo duas vezes com espera crescente, respeitando `Retry-After`. Um
timeout depois que o pedido saiu não é repetido, para ninguém receber a mensagem duas vezes, e
redirecionamentos nunca são seguidos. Os números de telefone aparecem mascarados nos logs e
relatórios, e o token nunca é registrado.

**Custo.** A Meta cobra por mensagem de template entregue, com preço que depende do país do
destinatário e da categoria do template (utility é mais barato que marketing). Respostas livres
dentro da janela de 24 horas contam como mensagens de serviço, e cada número tem 1.000 mensagens
de serviço grátis por mês. O número de teste é gratuito. Veja os preços atuais em
[WhatsApp pricing](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing).

### Matrix

O Herald publica numa sala Matrix de qualquer homeserver pela API cliente-servidor
(`PUT /_matrix/client/v3/rooms/{roomId}/send/m.room.message/{txnId}`). Cada mensagem é um evento
`m.text` com `formatted_body` em HTML e `body` em texto puro. Um briefing longo é dividido entre
notícias, para cada evento ficar bem abaixo do limite de 64 KiB por evento do Matrix.

1. Crie um usuário para o bot no seu homeserver, entre uma vez com ele e copie o access token
   (no Element: *Settings > Help & About > Access Token*). Uma conta só para o bot é melhor que a
   sua, porque o token pode fazer tudo o que essa conta faz.
2. Convide o bot para a sala e entre nela com ele. Copie o **room ID**, que começa com `!`
   (no Element: *Room settings > Advanced*). Um alias como `#news:example.org` não é aceito.
3. Coloque o token no `.env` e ligue o bloco `matrix` no `config.json`:
   ```
   MATRIX_TOKEN=syt_...
   ```
   ```json
   {
     "type": "matrix", "enabled": true, "languages": ["pt-BR"],
     "homeserver": "https://matrix.org", "access_token": "${MATRIX_TOKEN}",
     "room_id": "!abcdefghijklmnop:matrix.org"
   }
   ```

O transaction id de cada evento vem do dia, do idioma, da parte e do texto. Um pedido repetido,
ou uma nova execução do mesmo briefing, é descartado pelo homeserver em vez de publicado duas
vezes. Respostas 429 (respeitando `Retry-After` ou `retry_after_ms`), respostas 5xx, timeouts e
falhas de conexão são tentados de novo no máximo duas vezes. Redirecionamentos nunca são
seguidos, e o token nunca é registrado. O homeserver precisa usar `https://`; `http://` simples
só é aceito para localhost e hosts de rede privada, para o token nunca atravessar a internet sem
criptografia. O Matrix recebe avisos de falha por padrão
(`"alerts": false` desliga). Salas criptografadas não são suportadas: use uma sala sem
criptografia de ponta a ponta. Para testar com um homeserver local, veja
[`docs/matrix.md`](docs/matrix.md).

### Push no celular (ntfy e Pushover)

A opção mais leve: um push curto por idioma quando o briefing fica pronto, como
"Seu Herald de segunda-feira, 30 de novembro de 2026 está pronto" com o número de notícias e as 3
principais manchetes. Com `site.base_url` definido, tocar nele abre a página do dia.

**ntfy.** Instale o app do ntfy, assine um tópico e coloque o mesmo tópico no bloco `ntfy`. No
servidor público (`https://ntfy.sh`, o padrão) qualquer pessoa que saiba o nome do tópico pode
lê-lo, então escolha um nome longo e aleatório e guarde-o no `.env`. Para o seu próprio
servidor, defina `server` e, se ele exigir login, um access token (`tk_...`) em `NTFY_TOKEN`. O
Herald envia JSON para a raiz do servidor (`topic`, `title`, `message`, `click`, `tags`,
`priority`).

```
NTFY_TOPIC=herald-7f3a9c2e1b
NTFY_TOKEN=
```
```json
{
  "type": "ntfy", "enabled": true, "languages": ["pt-BR"],
  "server": "https://ntfy.sh", "topic": "${NTFY_TOPIC}", "token": "${NTFY_TOKEN:-}",
  "priority": 3, "alert_priority": 4
}
```

**Pushover.** Crie uma aplicação em [pushover.net](https://pushover.net/apps/build) para obter
um API token e copie a sua user key no painel (os dois têm 30 letras e dígitos). O Herald envia
para `https://api.pushover.net/1/messages.json` o título, a mensagem (cortada em 1024
caracteres) e, com `site.base_url`, o link da página. `device` limita o push a um dos seus
aparelhos, e `sound` escolhe o som.

```
PUSHOVER_TOKEN=azGDORePK8gMaC0QOYAMyEEuzJnyUi
PUSHOVER_USER=uQiRzpo4DXghDmr9QzzfQu27cmVRsG
```
```json
{
  "type": "pushover", "enabled": true, "languages": ["pt-BR"],
  "token": "${PUSHOVER_TOKEN}", "user": "${PUSHOVER_USER}", "priority": 0, "alert_priority": 1
}
```

Os dois recebem avisos de falha por padrão, com `alert_priority` (ntfy `4`, alta; Pushover `1`,
alta); `"alerts": false` desliga. A prioridade de emergência do Pushover (`2`) não é usada,
porque exige confirmação de recebimento. Falhas de conexão são tentadas de novo no máximo duas
vezes. No ntfy, as respostas 429 e 503 também, respeitando `Retry-After`; outras respostas 5xx
não são repetidas, porque o push pode já ter saído. O Pushover repete respostas 5xx com pelo
menos 5 segundos de intervalo, como a API dele pede; o 429 dele significa que a cota mensal
acabou, então não é repetido. Um timeout depois que o pedido saiu não é repetido, para ninguém
receber o push duas vezes, e redirecionamentos nunca são seguidos. O servidor do ntfy precisa
usar `https://`; `http://` simples só é aceito para localhost e hosts de rede privada. Tokens,
chaves e o tópico do ntfy ficam fora dos logs e relatórios.

### Microsoft Teams (webhook do Workflows)

O Herald posta Adaptive Cards num canal do Teams por um webhook do Workflows (Power Automate). Os
antigos webhooks de conector do Office 365 (`*.webhook.office.com`, MessageCard) foram
desativados pela Microsoft em maio de 2026; o Herald recusa essas URLs e indica criar um webhook
do Workflows.

1. No Teams, abra o canal, escolha **⋯ > Workflows** e pegue o template
   **Post to a channel when a webhook request is received**. Escolha a equipe e o canal e
   conclua. O Teams mostra a URL do webhook: copie. Qualquer pessoa com a URL pode postar no
   canal, então trate-a como segredo.
2. Coloque a URL no `.env` e ligue o bloco `teams` no `config.json`:
   ```
   TEAMS_WEBHOOK_URL=https://...powerplatform.com/.../triggers/manual/paths/invoke?...&sig=...
   ```
   ```json
   { "type": "teams", "enabled": true, "languages": ["pt-BR"], "webhook_url": "${TEAMS_WEBHOOK_URL}" }
   ```

O Teams recusa mensagens acima de 28 KB, então o briefing costuma chegar em alguns cards, cada um
com seções inteiras. Os cards saem com um segundo de intervalo (`interval_s`), porque cada
chamada do webhook inicia uma execução separada do fluxo e chamadas enviadas juntas podem chegar
fora de ordem. Os posts aparecem com a identidade do Workflows; o Teams não deixa um webhook
escolher nome ou ícone próprios.

Os avisos de falha vêm ligados por padrão (`"alerts": false` para desligar). Uma chamada do
Workflows não é idempotente: o Herald repete só falhas de conexão e 429 (respeitando o
`Retry-After`), nunca 5xx nem timeouts, então nenhum card é postado duas vezes. Os erros mostram o
código de erro do fluxo (por exemplo `WorkflowNotFound` depois que o fluxo foi apagado), o `sig`
da URL é ocultado e redirecionamentos nunca são seguidos.

### Google Chat (webhook do espaço)

O Herald posta o briefing num espaço do Google Chat pelo webhook de entrada do espaço, um card por
seção. Webhooks exigem uma conta Google Workspace cujo administrador permita o recurso.

1. No Google Chat, abra o espaço, clique no nome dele e escolha **Apps e integrações > Webhooks >
   Adicionar webhook**. Dê um nome (por exemplo Herald) e salve. Copie a URL: ela carrega uma
   `key` e um `token`, e qualquer pessoa com ela pode postar no espaço, então trate-a como segredo.
2. Coloque a URL no `.env` e ligue o bloco `google_chat` no `config.json`:
   ```
   GOOGLE_CHAT_WEBHOOK_URL=https://chat.googleapis.com/v1/spaces/AAAA.../messages?key=...&token=...
   ```
   ```json
   { "type": "google_chat", "enabled": true, "languages": ["pt-BR"], "webhook_url": "${GOOGLE_CHAT_WEBHOOK_URL}" }
   ```

Todas as mensagens de um dia (cada idioma e um aviso de falha) vão para uma única conversa
(thread), com a chave `herald-<data>`. Num espaço sem conversas, elas só aparecem em sequência. O
Chat limita uma mensagem a 32.000 bytes, então um briefing longo é dividido em várias mensagens
entre seções, enviadas com 1,1 segundo de intervalo (`interval_s`), porque o Chat aceita uma
mensagem por segundo por espaço.

Os avisos de falha vêm ligados por padrão (`"alerts": false` para desligar). O Herald repete só
falhas de conexão e 429 (até 3 tentativas, respeitando o `Retry-After`), nunca 5xx nem timeouts,
porque a mensagem pode já estar no espaço. Cada mensagem também leva um `requestId` que não muda
entre essas tentativas, então o Chat pode devolver a mensagem que já criou em vez de postá-la
duas vezes. Os erros mostram o status do Google (por exemplo
`UNAUTHENTICATED` para `key` ou `token` errados), a `key` e o `token` são ocultados e
redirecionamentos nunca são seguidos.

### Assinantes por email

O email só vai para quem confirmou a inscrição:

```bash
uv run herald subscribers add alguem@exemplo.com --lang pt-BR --source "formulário do site"
uv run herald subscribers confirm <token>       # normalmente acionado pelo link de confirmação
uv run herald subscribers list|export|unsubscribe|delete|prune
```

Regras de consentimento, descadastro e retenção em [`docs/privacy.md`](docs/privacy.md).

O email é uma página HTML responsiva com a cara do Herald (tipo serifado sobre papel, um único
destaque quente), que fica bem no Gmail, no Outlook e no Apple Mail, no modo claro ou escuro, com
alternativa em texto puro e uma linha de prévia feita das primeiras manchetes. O logo é um PNG:
defina `logo_url`, ou publique o [site estático](#site-estático-e-feeds) com `site.base_url` e o
Herald usa a cópia que ele põe junto dos briefings. Sem nenhum dos dois, o email mostra o nome em
texto. Todo email traz um link de descadastro e os cabeçalhos `List-Unsubscribe`; com um
`unsubscribe_base_url` em `https://`, Gmail e Yahoo mostram o botão de descadastro em um clique
(RFC 8058).

Dois transportes enviam a mesma mensagem:

| `transport` | Chaves | Observações |
|---|---|---|
| `smtp` (padrão) | `smtp_host`, `smtp_port`, `starttls` ou `ssl`, `username`, `password` | Qualquer provedor ou seu próprio servidor |
| `resend` | `api_key: "${RESEND_API_KEY}"` | API do [Resend](https://resend.com); repete 429, 5xx e erros de rede com chave de idempotência, então uma nova tentativa dentro da janela de idempotência de 24 horas do Resend nunca envia o email duas vezes |

```json
{ "type": "email", "enabled": true, "transport": "resend", "api_key": "${RESEND_API_KEY}",
  "from": "Herald <briefing@news.example.com>",
  "unsubscribe_base_url": "${HERALD_UNSUBSCRIBE_URL}", "privacy_url": "https://example.com/privacy" }
```

**Bounces.** Quando o servidor recusa um endereço de vez (um `5xx` do SMTP como "user unknown",
ou o Resend rejeitando o endereço em `to`), o Herald marca o assinante como `bounced` e para de
enviar para ele; a execução continua verde e informa quantos voltaram. Uma recusa temporária
(`4xx`) não é repetida: esse endereço fica sem o email do dia, a entrega aparece como falha e o
assinante continua ativo para a próxima execução. Recusas de política e de autenticação
(`5.7.x`, `530`, `535`) culpam o remetente, não o endereço, então fazem a entrega falhar sem
marcar ninguém; o mesmo vale para uma execução em que nada foi entregue. Os relatórios mostram
só os códigos de status (como `SMTP 550 5.1.1`), nunca o texto de resposta do servidor nem
endereços. Para reativar um endereço, adicione-o de novo com `--confirmed`.

Antes do primeiro envio, configure SPF, DKIM e DMARC no domínio do `from` e teste localmente com
o Mailpit: [`docs/email.md`](docs/email.md) tem os registros DNS e um checklist de entregabilidade.

### Webhook para agentes

O canal `webhook` faz POST de eventos JSON versionados que qualquer plataforma de agentes (ou um
serviço seu) consegue consumir. Crie uma entrada por destino; cada uma tem seus próprios
`languages`, `events`, autenticação e formato.

```json
{
  "type": "webhook",
  "enabled": true,
  "name": "agent",
  "languages": ["en"],
  "url": "${HERALD_WEBHOOK_URL}",
  "auth": { "type": "hmac", "secret": "${HERALD_WEBHOOK_SECRET}" },
  "events": ["briefing.published", "run.failed"],
  "format": "full"
}
```

Cada entrega (`"format": "full"`, o padrão) é um envelope:

```json
{
  "spec": "herald.event/v1",
  "id": "evt_3f1c...",
  "type": "briefing.published",
  "created_at": "2026-11-30T09:00:12Z",
  "data": {
    "date": "2026-11-30", "language": "en", "title": "Herald — Monday, November 30, 2026",
    "url": null, "markdown": "# Herald — ...", "story_count": 12,
    "sections": [{ "profile": "markets-br", "name": "Brazil markets", "stories": [
      { "score": 8.5, "headline": "...", "summary": "...", "why_it_matters": "...",
        "sources": [{ "name": "Valor", "url": "https://...", "paywall": true }] }
    ] }]
  }
}
```

- **Eventos:** `briefing.published` (um por idioma) e `run.failed` (`date`, `language`, `run_id`
  e o erro com os segredos removidos). `events` tem os dois por padrão.
- **`id`** é o mesmo para o mesmo dia, tipo e idioma (no `run.failed`: a mesma execução), então
  descarte eventos cujo `id` você já viu. Os cabeçalhos `X-Herald-Event` e `X-Herald-Event-Id`
  levam o tipo e o id em qualquer formato.
- **Autenticação:** `{"type": "hmac", "secret": ...}` adiciona
  `X-Herald-Signature: t=<ts>,v1=<hex>`, um HMAC-SHA256 de `"<ts>." + body`;
  `{"type": "standard-webhooks", "secret": "whsec_..."}` assina conforme o
  [Standard Webhooks](https://www.standardwebhooks.com/) (`webhook-id` = o `id` do evento,
  `webhook-timestamp`, `webhook-signature: v1,<base64>`), aceito pelo OpenBot e pelo Hermes;
  `{"type": "bearer", "token": ...}` envia `Authorization: Bearer <token>`; `headers` adiciona
  cabeçalhos fixos. Os valores vêm do `.env` como `${VAR}`. Se algum ainda for um `${VAR}` não
  resolvido, nada é enviado e o relatório da execução diz qual variável falta. Um `secret` no
  nível de cima (configs antigas) continua significando HMAC.
- **Formato:** `"full"` (o envelope), `"markdown"` ou `"text"` (`{id, type, title, markdown}`
  ou `{..., text}`), ou um `template` para plataformas que querem um formato próprio, como
  `"template": "{\"message\": \"$text\"}"`. Variáveis: `$date`, `$language`, `$title`,
  `$markdown`, `$text`, `$url`, `$count`, inseridas já escapadas para JSON; qualquer outro `$`
  fica como está (escreva `$date`, não `${date}`, que é lido como variável de ambiente). O
  resultado precisa ser JSON válido, senão a entrega falha. `$url` e `data.url` apontam para a página do briefing
  quando `site.base_url` está definido.
- **Limite de tamanho:** `max_body_bytes` (opcional, por destino; o OpenBot aceita 65536). Um
  corpo maior vai no formato `markdown`, cortado no limite de uma seção e terminando com um link
  para o briefing completo quando `site.base_url` está definido; se nem assim couber, nada é
  enviado e o relatório da execução diz por quê.
- **Entrega:** `timeout_s` (padrão 10). Até 3 novas tentativas com espera exponencial (2, 4,
  8 s, ou o `Retry-After` do receptor) em 5xx, 429 e erros de rede; nunca em outros 4xx.
  Redirecionamentos não são seguidos: um 3xx conta como falha. Falhas
  vão para o relatório da execução.

O JSON Schema está em [`docs/schemas/herald-event-v1.json`](docs/schemas/herald-event-v1.json);
a verificação da assinatura em Python e Node está em [`docs/webhooks.md`](docs/webhooks.md). Para
testar sem nenhuma plataforma de agentes, rode o receptor local e aponte a `url` para ele:

```bash
uv run herald dev sink --port 8787 --secret "$HERALD_WEBHOOK_SECRET" --out herald-sink
# HERALD_WEBHOOK_URL=http://127.0.0.1:8787/ no .env, depois: uv run herald
```

Ele confere a assinatura (`--standard-webhooks-secret` para Standard Webhooks, `--token` para
bearer), valida o envelope, imprime uma linha por
evento e salva cada um como JSON em `--out`.

Receitas passo a passo para plataformas de agentes (OpenBot, Hermes, OpenClaw, Claude Desktop /
Claude Code, n8n) estão em [`docs/integrations/README.md`](docs/integrations/README.md).

### Site estático e feeds

Com `site.enabled`, cada briefing também é publicado em `site.dir` (padrão `docs/briefings`)
como HTML simples, que qualquer hospedagem estática serve: uma página por dia e idioma
(`2026-11-30.pt-BR.html`), o Markdown de origem (`2026-11-30.pt-BR.md`) e um arquivo
`index.html` com o histórico, além dos logos em PNG que o email usa (`email-logo.png`,
`email-logo-dark.png`).

Defina `site.base_url` com a URL pública dessa pasta e cada idioma ganha também três feeds, com
uma entrada por dia e os últimos `site.feed_days` briefings (padrão 30):

| Arquivo | Formato |
|---|---|
| `<lang>/feed.xml` | RSS 2.0 |
| `<lang>/atom.xml` | Atom 1.0 |
| `<lang>/feed.json` | JSON Feed 1.1 |

```json
"site": {
  "enabled": true,
  "dir": "docs/briefings",
  "base_url": "https://voce.github.io/herald/briefings",
  "feed_days": 30
}
```

Por exemplo, `https://voce.github.io/herald/briefings/pt-BR/feed.xml`. Cada página aponta para
os seus feeds no `<head>`, então leitores de feed os encontram pelo endereço da página. Sem
`base_url` não há feeds, porque feed precisa de links absolutos. Páginas e feeds são refeitos a
partir do Markdown a cada execução; apague um `.md` e a página dele some junto. A data de
atualização de uma entrada só muda quando o texto muda (controlado em `.feed-state.json`), então
o leitor não vê dias antigos como novos. A pasta também ganha um `.nojekyll`: quando ela é a raiz
de um deploy por branch do GitHub Pages, o Pages serve os arquivos como estão, em vez de
renderizar os `.md` por cima das páginas `.html` (se a origem for uma pasta acima, como `/docs`,
coloque um `.nojekyll` lá). O workflow diário do GitHub Actions faz o commit da pasta.

**GitHub Pages.** O `.github/workflows/pages.yml` publica o site do projeto (`site/`), os
arquivos da marca e o `docs/briefings` (como `briefings/`) a cada push na `main` que mexa neles
e depois de cada execução diária. Ative uma vez em Settings → Pages → Source: "GitHub
Actions" e defina `base_url` como `https://<usuario>.github.io/<repo>/briefings`.

## 4. Agende

**cron** (na máquina onde estão suas chaves ou o login do CLI):

```
0 6 * * 1-5  cd /caminho/para/herald && PATH=$HOME/.local/bin:/usr/bin:/bin uv run herald >> data/cron.log 2>&1
```

Isso roda às 06:00 no fuso do servidor, de segunda a sexta. O cron não carrega o seu perfil de
shell, então o `PATH` precisa incluir o `uv` (e o `claude`/`codex`, se você usa). Ligue
`schedule.skip_non_business_days` para pular feriados da B3.

**Docker**:

```bash
cp config.example.json config.json && cp .env.example .env   # os arquivos precisam existir antes de montar
docker compose build
docker compose run --rm herald init                 # onboarding dentro do container
docker compose run --rm herald                      # uma execução; agende com cron/systemd
docker compose run --rm herald run --dry-run --hours 12
```

O `config.json` e o `.env` são montados com escrita, para o `init` e o `categories` salvarem suas
escolhas. Histórico, briefings e o modelo de embeddings ficam no volume `herald-data`. Cada
versão com tag também publica uma imagem pronta, `ghcr.io/felipebossolani/herald:<versão>`,
gerada pelo `.github/workflows/release.yml` depois que os testes isolados passam. A imagem Docker
funciona só com provedores de chave de API; `claude-code` e `codex` precisam do host, onde o CLI
está logado. As mudanças de cada versão estão no [`CHANGELOG.md`](CHANGELOG.md).

**GitHub Actions**: o `.github/workflows/daily.yml` roda às 06:00 BRT em dias úteis. Para ligar:
- crie a variável de repositório `HERALD_DAILY=true`;
- adicione `HERALD_CONFIG_JSON` e suas chaves de API como secrets.

Só funciona com provedores de chave de API e nunca guarda dados de assinantes em cache. Também
dá para disparar manualmente.

## No dia a dia

```
herald [--config config.json] [--data-dir DIR] [--log-level INFO] run [--hours 24] [--profile ID ...] [--dry-run]
herald init [--provider NOME] [--categories ID ...]          # onboarding
herald categories list|set|add|remove [ID ...]               # as categorias que você acompanha
herald --hours 6                                             # o que saiu nas últimas 6 horas
herald history "Copom" [--days 30] [--profile br-economy]   # busca nos briefings anteriores
herald runs                                                  # execuções recentes
herald sources add URL [URL...] [--yes] [--file F]           # acha o feed, a IA preenche a entrada, confirma
herald sources validate [--only ID] [--status unchecked]     # rechecar feeds, atualizar status + relatório
herald sources report                                        # regerar docs/sources-report.md
herald sources health [--runs 14] [--apply]                  # instáveis vs mortas; --apply marca mortas
herald subscribers add|confirm|unsubscribe|list|export|delete|prune [EMAIL|TOKEN|telegram:CHAT_ID]
herald bot telegram                                          # bot do Telegram para assinantes (long polling)
herald notify preview [--channel TYPE] [--date YYYY-MM-DD] [--lang L] [--sample] [--alert]  # o que cada canal enviaria, sem rede
herald notify send [--channel TYPE] [--date YYYY-MM-DD] [--lang L] [--sample] [--alert]     # envia de verdade (checagens de lançamento)
herald dev sink [--port 8787] [--secret S | --standard-webhooks-secret S | --token T] [--out DIR]  # receptor local de webhook
```

Notícias já publicadas não se repetem nos dias seguintes. `herald --hours 12` é atalho para
`herald run --hours 12`.

## Adicionando uma fonte

As fontes ficam em `sources/*.yaml`, agrupadas por região e tema. O catálogo inclui:
- veículos brasileiros, americanos e europeus (jornais nacionais, emissoras, imprensa de negócios e
  de tecnologia);
- jornais e portais regionais brasileiros de todas as macrorregiões, além das agências de
  notícias dos governos estaduais e dos tribunais estaduais (TJs, TCEs), marcados com o `state`;
- edições em inglês da Ásia-Pacífico, da China, Hong Kong, Japão, Índia, Coreia, Taiwan, Sudeste
  Asiático e Austrália, além dos bancos centrais da região (`sources/apac.yaml`; veículos com
  paywall, como Nikkei Asia, SCMP e AFR, entram só com título e lide);
- veículos em inglês do Oriente Médio e da África, do Golfo, Israel, Irã, Turquia, Egito, África do
  Sul, Nigéria e Quênia, imprensa de fintech e startups e o Banco Central do Quênia
  (`sources/mea.yaml`; veículos com paywall, como Haaretz e Al-Monitor, entram só com título e
  lide);
- dados oficiais de bancos centrais, institutos de estatística e reguladores;
- jornais de referência, imprensa econômica, bancos centrais e institutos de estatística de
  Argentina, México, Chile, Colômbia, Peru e Uruguai, além de veículos regionais
  (`sources/latam.yaml`);
- veículos de esporte das três regiões;
- veículos de ciência, saúde, clima e energia, cultura e startups/VC, brasileiros e globais
  (`sources/topics.yaml`);
- comunidades.

O status de cada fonte está em [`docs/sources-report.md`](docs/sources-report.md).

**O jeito rápido: passe o site para o Herald.**

```bash
uv run herald sources add https://www.nexojornal.com.br https://example.com/feed/
```

Para cada URL, o Herald:
1. acha o feed (a própria URL, o autodiscovery de RSS da página e depois caminhos comuns como
   `/feed`);
2. confere o robots.txt e recusa fontes que proíbem o acesso ou que já estão no catálogo;
3. lê as manchetes mais recentes.

Depois, o provider de IA configurado (`ai.scoring`) propõe:
- o nome e o país;
- o `tier`;
- `paywall`;
- o `route` (só ids de categorias que existem; senão, `auto`);
- o arquivo do catálogo.

Você vê a entrada e confirma antes de ela ser gravada. `--yes` pula a pergunta e `--file`
escolhe o arquivo do catálogo. Sem provider de IA, a entrada recebe valores padrão tirados do
feed, para você editar. Uma sugestão de `paywall: true` vem com uma nota pedindo conferência.

**À mão:** acrescente uma entrada no arquivo que fizer sentido:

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
  state: RS                     # opcional: UF, para o `sources.states`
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

**Acompanhe o seu estado.** Fontes regionais e estaduais têm a marcação `state` (a UF, como
`RS`). Defina `sources.states` no config.json, por exemplo `"states": ["RS", "SC"]`, e o
Herald busca as fontes marcadas desses estados (inclusive portais locais de tier 3) e ignora as
fontes marcadas dos demais estados. Fontes sem marcação não são afetadas. O padrão, `[]`,
mantém todos os estados dentro de `max_tier`.

**Fontes que param de funcionar.** Alguns feeds falham de vez em quando (limite de requisições,
tempo esgotado); isso é ruído. O `herald sources health` lê o resultado de cada fonte nas últimas
execuções e separa em saudáveis, instáveis (alguns erros), silenciosas (nunca trazem nada) e
mortas (erro em cada uma das últimas 5 execuções). O relatório da execução cita as mortas numa
linha `health`. O `--apply` marca essas fontes como `dead` no catálogo, e elas deixam de ser
buscadas; entradas `pinned` ficam como estão, e o `herald sources validate` traz a fonte de volta
quando ela voltar a funcionar.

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

**Quantas notícias e de quais categorias.** O tamanho do briefing acompanha as categorias que
você segue. Com `digest.max_items: "auto"` (o padrão), são duas vagas por categoria, entre 20 e
50: 50 com as 34 categorias, 20 com cinco. Coloque um número para fixar o tamanho. As vagas são
preenchidas nesta ordem:
1. A mesma notícia vinda de vários veículos, mesmo em idiomas diferentes, vira uma entrada só,
   que lista todos os veículos. O modelo de pontuação faz isso numa chamada por execução.
2. Cada categoria que você segue ganha `digest.min_per_category` vagas (padrão 1), se tiver uma
   notícia acima da nota mínima.
3. As vagas restantes vão para as maiores notas, até o `max_items` de cada categoria.

Os perfis incluídos são as 34 categorias listadas em
[Escolha suas categorias](#1-escolha-suas-categorias). Para criar uma categoria, adicione um arquivo
de perfil com a região em `category:` (`brazil`, `latam`, `us`, `europe`, `apac`, `mea`, `global`, `topics`). Depois inclua o perfil
em `digest.profile_order` e num grupo do digest.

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
| `sources` | Arquivos do catálogo, `max_tier`, listas de liga/desliga, `states` a acompanhar, limites por tier, rate limits |
| `profiles` | As categorias que você acompanha (`enabled`, gerenciado por `herald init` / `herald categories`); ajustes de `threshold`/`max_items` por categoria |
| `watchlists` | Tickers, empresas, pessoas, palavras-chave; documentos de CVM/SEC |
| `prefilter`, `embeddings`, `cluster`, `routing` | A etapa barata de relevância e o agrupamento |
| `ai.scoring`, `ai.enrichment`, `ai.pricing` | Provedores, modelos, tabela de preços do relatório |
| `digest` | Tamanho do briefing (`max_items`, `"auto"` por padrão), mínimo por categoria (`min_per_category`), ordem das seções, grupos Brasil/América Latina/EUA/Europa/Ásia-Pacífico/Oriente Médio e África/mundo/temas/esportes (limites opcionais), diversidade |
| `output` | Idiomas (`["pt-BR", "en"]`) e o idioma principal |
| `history` | Janela para não repetir notícias e retenção |
| `calendars` | Provedores da agenda, datas do Copom, eventos manuais |
| `site` | Site estático em HTML e feeds; `base_url` (a URL pública dele) liga os feeds e aponta os eventos do webhook, o botão do WhatsApp e as notificações push para cada página; `feed_days` |
| `notifiers` | Canais de entrega |

## Servidor MCP

O `herald-mcp` deixa bots de conversa e agentes usarem o Herald. Funciona com OpenBot, OpenClaw,
Hermes, Claude Desktop, Claude Code e n8n; cada um tem uma receita em
[`docs/integrations/README.md`](docs/integrations/README.md).

**Ferramentas para bots:**

| Ferramenta | O que faz |
|---|---|
| `herald_briefing(date?, language?, category?)` | O briefing mais recente, ou o de um dia; inteiro ou de uma categoria |
| `herald_history_search(query, days?)` | Busca nas notícias já publicadas |
| `herald_categories()` | Todas as categorias e se você segue cada uma |
| `herald_follow(categories)` / `herald_unfollow(categories)` | Muda o que você segue (ids ou grupos como `br`, `sports`) |

**Ferramentas para agentes** que conduzem uma execução passo a passo: `herald_fetch`,
`herald_prefilter`, `herald_cluster`, `herald_score`, `herald_select`, `herald_enrich`,
`herald_render`, `herald_run`, `herald_get_run` e `herald_list_runs`.

**Dois transportes:**
- stdio (padrão), para um bot na mesma máquina: o próprio bot inicia o `herald-mcp`;
- HTTP, para um bot em outro lugar: `herald-mcp --http [--host 127.0.0.1] [--port 8765]` serve
  `http://HOST:PORTA/mcp`. Ele não inicia sem `HERALD_MCP_TOKEN` (16+ caracteres, no `.env`), e
  toda requisição precisa enviar `Authorization: Bearer <token>`. Mantenha em `127.0.0.1`, atrás
  de um proxy reverso com TLS, se o bot estiver em outra máquina.

**OpenClaw:**

```bash
# mesma máquina (stdio)
openclaw mcp set herald '{"command":"/caminho/para/herald/.venv/bin/herald-mcp",
  "env":{"HERALD_CONFIG":"/caminho/para/herald/config.json"}}'
# remoto (HTTP); HERALD_MCP_TOKEN precisa estar no ambiente do OpenClaw
openclaw mcp set herald '{"url":"https://herald.example.com/mcp","transport":"streamable-http",
  "headers":{"Authorization":"Bearer ${HERALD_MCP_TOKEN}"}}'
openclaw mcp doctor herald --probe
```

**Hermes** (`~/.hermes/config.yaml`, depois `/reload mcp`):

```yaml
mcp_servers:
  herald:
    command: "/caminho/para/herald/.venv/bin/herald-mcp"
    env:
      HERALD_CONFIG: "/caminho/para/herald/config.json"
  # ou remoto:
  # herald:
  #   url: "https://herald.example.com/mcp"
  #   headers:
  #     Authorization: "Bearer ${HERALD_MCP_TOKEN}"   # token no ~/.hermes/.env
```

**Claude Desktop / Claude Code:**

```json
{ "mcpServers": { "herald": { "command": "/caminho/para/herald/.venv/bin/herald-mcp",
  "env": { "HERALD_CONFIG": "/caminho/para/herald/config.json" } } } }
```

Para entregar o briefing por um bot num horário fixo, agende no bot uma tarefa que chame
`herald_briefing` e mande o resultado no canal dele. A execução do Herald precisa terminar antes
desse horário.

## Desenvolvimento

Os testes rodam num container isolado, sem acesso à rede. Eles usam só fixtures gravadas:

```bash
docker build --target test -t herald:test .
docker run --rm --network none herald:test            # ruff check + ruff format --check + pytest
```

Localmente, as mesmas checagens são:

```bash
uv sync
uv run pytest -q
uv run ruff check src tests && uv run ruff format src tests
```

**Testes de ponta a ponta (locais).** `scripts/e2e-local.sh <channel|all>` sobe substitutos
locais a partir do `docker-compose.e2e.yml` (Mailpit, um homeserver Matrix Conduit, um servidor
ntfy próprio e o `herald dev sink` com segredos HMAC e Standard Webhooks). Para cada canal
(`email`, `matrix`, `ntfy`, `webhook-hmac`, `webhook-standard-webhooks`) ele roda
`herald notify send --sample` com só aquele canal habilitado, confere a entrega pela API do
substituto e mostra PASS ou FAIL. Ele precisa de Docker, `curl` e `openssl`, escuta só em 127.0.0.1, limpa
tudo ao terminar e nunca roda na CI. Os canais que exigem contas reais estão listados em
[`docs/release-checklist.md`](docs/release-checklist.md).

**Novo tipo de fonte:** crie uma subclasse de `herald.sources.base.Source`, defina `type`,
implemente `async fetch(since) -> list[Item]`, decore com `@register` e adicione um teste com
fixture.

**Novo canal de entrega:** crie uma subclasse de `herald.notify.Notifier` e implemente
`async send(briefing)`.

**Novo provedor de IA:** implemente `complete()` (veja `herald.ai.base.LLM`) e registre em
`make_llm`.

## Licença

MIT © Felipe Bossolani
