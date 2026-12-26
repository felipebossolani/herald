# Canais

Todas as formas de o Herald entregar o briefing, como configurar cada uma, como testar um canal
sem ter conta e o que acontece quando uma execução falha.

Ligue um ou mais canais na lista `notifiers` do `config.json` (`"enabled": true`), ou com
`herald config set channels telegram slack` (os tipos listados ligam, todos os outros
desligam). Cada canal
escolhe os próprios `languages` entre os de `output.languages` (`pt-BR`, `en`, `es`, `fr`, `it`,
`de`, `nl`, `pl`, `tr`, `id`, `ja`, `ko`; veja [Idiomas de saída](configuration.md#idiomas-de-saída)); sem `languages`, ele recebe o
`output.primary`.

| Canal | O que você recebe | Chaves de configuração |
|---|---|---|
| `telegram` | Uma mensagem do seu próprio bot, dividida sem cortar nenhuma notícia; com `subscribers`, um briefing personalizado para cada pessoa que assinou o bot ([abaixo](#bot-do-telegram-para-assinantes)) | `bot_token`, `chat_id`, `subscribers`, `privacy_url` |
| `email` | Um email diário para assinantes confirmados (double opt-in, LGPD), por SMTP ou pela API do Resend ([abaixo](#email-para-assinantes)) | `transport`, `from`, `unsubscribe_base_url`, `privacy_url`, `logo_url`; SMTP: `smtp_host`, `smtp_port`, `starttls`/`ssl`, `username`, `password`; Resend: `api_key` |
| `slack` | Um post num canal ([abaixo](#slack-e-discord)) | `webhook_url` (incoming webhook) |
| `discord` | Um post num canal, sem prévia de links ([abaixo](#slack-e-discord)) | `webhook_url` |
| `teams` | Adaptive Cards num canal do Microsoft Teams, por um webhook do Workflows ([abaixo](#microsoft-teams-webhook-do-workflows)) | `webhook_url`, `interval_s` |
| `google_chat` | Cards num espaço do Google Chat, uma thread por dia ([abaixo](#google-chat-webhook-do-espaço)) | `webhook_url`, `interval_s` |
| `webhook` | Eventos JSON versionados para qualquer plataforma de agentes ou um serviço seu ([abaixo](#webhook-para-agentes)) | `url`, `auth`, `headers`, `events`, `format`/`template` |
| `whatsapp` | Um template aprovado (data, número de notícias, as 3 principais manchetes, link opcional) ou o texto completo, pela Cloud API oficial da Meta ([abaixo](#whatsapp-cloud-api-oficial)) | `phone_number_id`, `access_token`, `recipients`, `template`, `mode` |
| `matrix` | Uma mensagem numa sala de qualquer homeserver, formatada em HTML e dividida abaixo do limite de tamanho de evento ([abaixo](#matrix)) | `homeserver`, `access_token`, `room_id` |
| `ntfy` | Um push no celular: data, número de notícias, as 3 principais manchetes e um link para a página ([abaixo](#push-no-celular-ntfy-e-pushover)) | `server`, `topic`, `token`, `priority` |
| `pushover` | O mesmo push, pelo Pushover ([abaixo](#push-no-celular-ntfy-e-pushover)) | `token`, `user`, `device`, `priority` |
| site estático | Páginas HTML, mais RSS, Atom e JSON Feed por idioma ([abaixo](#site-estático-e-feeds)) | `site.enabled`, `base_url`, `feed_days` |

## Quando uma execução falha

Em vez de silêncio, você recebe um alerta curto: os canais Telegram, Slack, Discord, Teams,
Google Chat, Matrix, ntfy e Pushover que estiverem ligados recebem o erro (os de push, com
prioridade mais alta) e o caminho do relatório da execução (no Telegram, só o `chat_id`, nunca os
assinantes do bot), e cada webhook recebe um evento `run.failed` (tire-o dos `events` dele para
não receber). Email (seus assinantes) e WhatsApp nunca recebem alertas, a menos que você ponha
`"alerts": true` neles (no WhatsApp, veja a ressalva das 24 horas [abaixo](#whatsapp-cloud-api-oficial));
use `"alerts": false` para silenciar um canal. Uma execução também conta como falha quando o
provedor de IA não responde a nenhuma das chamadas de nota ou de redação (login expirado, crédito
esgotado), então você nunca recebe um briefing vazio. Cada canal recebe o alerta no primeiro dos
seus `languages` (padrão: `output.primary`).

## Teste um canal sem ter conta

`herald notify preview` mostra exatamente as requisições que cada canal ligado enviaria (método,
URL, headers e corpo, ou o email, no caso do SMTP) sem tocar na rede. Cada canal roda o código de
sempre contra um fake que grava as requisições e responde como o serviço de verdade; qualquer
outra tentativa de conexão é recusada. Tokens, assinaturas e URLs de webhook saem ocultos, e
números de telefone, ids de chat e endereços de email saem mascarados, então dá para colar a saída
numa issue sem risco.

```bash
# the latest stored briefing, every enabled channel
uv run herald notify preview
# a bundled sample briefing (and sample subscribers), one channel even if it is disabled
WHATSAPP_TOKEN=dummy WHATSAPP_PHONE_NUMBER_ID=123 \
  uv run herald --config config.example.json notify preview --sample --channel whatsapp
# the failed-run alert instead of the briefing
uv run herald notify preview --sample --alert
```

As credenciais só precisam estar definidas, não válidas, então você vê o que o WhatsApp ou qualquer
outro canal enviaria antes de abrir conta no serviço. Cada canal termina com `-> ok: N requests
built, not sent` ou com `-> failed:` e a configuração que falta: a prévia resolve e confere as
mesmas configurações de que um envio precisa (o `from` do email, o login SMTP) e sai com código 1
quando algum canal falha. Sem `--sample`, ele lê
`data/briefings/<date>.<lang>.md` (`--date`, por padrão o mais recente), as notícias da execução
daquele dia e uma cópia somente leitura dos seus assinantes; nada é gravado. `--sample` ignora
`--date`; o briefing de exemplo está escrito nos doze idiomas de saída, então qualquer `languages`
de canal tem algo para mostrar.

`herald notify send` aceita as mesmas opções e entrega de verdade, mostrando só o resultado de cada
entrega (código de saída 1 quando alguma falha, ou quando um canal não chega a ninguém em nenhum
dos seus idiomas: `-> warning: email reaches nobody in any of its languages`). Um idioma sem
endereço confirmado enquanto outro tem algum mostra `-> nobody: no active en subscribers` e não é
erro: cada endereço recebe um idioma. Com `--sample`, ele envia o briefing de exemplo,
mas nunca os assinantes de exemplo: os destinatários vêm do seu banco, então use um `--data-dir`
descartável num teste. Os passos de cada canal no lançamento de uma versão estão em
[`docs/release-checklist.md`](release-checklist.md).

## Telegram em cinco minutos

1. No Telegram, mande uma mensagem para o **@BotFather**, envie `/newbot` e escolha um nome. Ele
   responde com um token como `123456:ABC...`.
2. Abra o seu bot novo e mande qualquer mensagem para ele, para que ele tenha permissão de escrever
   para você.
3. Abra `https://api.telegram.org/bot<TOKEN>/getUpdates` no navegador e copie o número em
   `"chat":{"id": ...}`.
4. Ponha os dois valores no `.env`:
   ```
   TELEGRAM_BOT_TOKEN=123456:ABC...
   TELEGRAM_CHAT_ID=12345678
   ```
5. Ponha `"enabled": true` no bloco `telegram` do `config.json` e rode `uv run herald` sem
   `--dry-run` (com ele, nada é enviado).

## Bot do Telegram para assinantes

O mesmo bot pode ter assinantes: qualquer pessoa que abrir o bot pode assinar, escolher categorias
e pedir o último briefing, e cada assinante recebe o briefing diário no seu idioma, só com as
categorias que acompanha.

1. Ponha `"subscribers": true` (e `"enabled": true`) no bloco `telegram`. O `chat_id` passa a ser
   opcional: se estiver definido, ele continua recebendo o briefing completo nos seus `languages`,
   além dos alertas de falha. Os assinantes podem escolher qualquer idioma de `output.languages`.
2. Inicie o bot, que responde aos comandos por long polling (não precisa de URL pública):
   ```bash
   uv run herald bot telegram
   ```
3. Rode o briefing diário na mesma máquina (ou no mesmo volume do Docker), porque os assinantes
   ficam em `data/subscribers.db`. O workflow do GitHub Actions não guarda esse arquivo.

| Comando | O que faz |
|---|---|
| `/start` | Explica o que o bot envia e o que guarda, com um botão de confirmação (double opt-in). Só um `/start confirm` vindo do mesmo chat em até 24 horas conclui a assinatura, então um link não consegue pular a explicação |
| `/stop` | Cancela a assinatura |
| `/today` | O último briefing (com [horários por categoria](scheduling.md#horários-por-categoria), todas as edições do dia), só com as suas categorias |
| `/categories` | As categorias que este Herald publica, com as que você acompanha marcadas |
| `/follow <id>`, `/unfollow <id>` | Muda as suas categorias; ids ou grupos (`br`, `us`, `eu`, `global`, `sports`, `all`). Enquanto você acompanha tudo, o primeiro `/follow` restringe ao que você escolher |
| `/lang pt`, `/lang en`, `/lang es`, `/lang fr`, `/lang it` ou `/lang de` | Idioma do briefing e das respostas (só os que estão em `output.languages`) |
| `/privacy`, `/export`, `/delete` | O que fica guardado, uma cópia disso e a exclusão |
| `/help` | A lista de comandos |

O bot só lê comandos enviados a ele em chats privados e responde no idioma do assinante. Se alguém
bloquear o bot, a próxima entrega marca aquele chat como descadastrado. Como operador, você atende
pedidos sobre os dados com `herald subscribers export|unsubscribe|delete
telegram:<chat_id>`. As regras de consentimento e retenção estão em [`docs/privacy.md`](privacy.md).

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
loginctl enable-linger "$USER"      # keep it running after you log out
journalctl --user -u herald-bot -f  # logs
```

Ou com Docker (ele compartilha o volume `herald-data` com a execução diária):

```bash
docker compose --profile bot up -d bot
docker compose logs -f bot
```

## WhatsApp (Cloud API oficial)

O Herald fala só com a WhatsApp Business Cloud API oficial da Meta
(`POST https://graph.facebook.com/<version>/<phone_number_id>/messages`). Não há automação do
WhatsApp Web nem biblioteca não oficial: elas violam os termos de uso e fazem números serem
banidos.

**A regra das 24 horas.** Uma empresa só pode mandar mensagens livres até 24 horas depois da última
mensagem que o destinatário mandou para ela (a janela de atendimento ao cliente). Fora dessa
janela, que é o caso normal de um briefing matinal, só passa um **template aprovado**. Por isso
existem dois modos:

- `"mode": "template"` (padrão): um template curto com a data, o número de notícias, as 3
  principais manchetes e, se você quiser, um botão que abre a página do briefing.
- `"mode": "text"`: o briefing completo em texto puro, dividido abaixo do limite de 4096
  caracteres. A Meta só entrega para quem escreveu para o seu número nas últimas 24 horas; os
  demais recebem o erro 131047 (re-engagement required).

**Configure a Meta (uma vez só):**

1. Crie uma conta Meta Business e um app do tipo *Business* em
   [developers.facebook.com](https://developers.facebook.com/) e depois adicione o produto
   **WhatsApp**. A Meta dá um **número de teste** gratuito para desenvolvimento. Ele só envia para
   os números que você adiciona e verifica em *WhatsApp > API Setup*; qualquer outro número recebe
   o erro 131030.
2. Copie o **Phone number ID** em *API Setup*. O token de acesso temporário que aparece ali expira
   em cerca de um dia. Para execuções diárias, crie um **System User** no Business Settings, dê a
   ele o app e a conta do WhatsApp e gere um token com `whatsapp_business_messaging` e
   `whatsapp_business_management`.
3. No WhatsApp Manager, crie um template chamado `herald_daily` com a categoria *Utility* (a Meta
   pode reclassificá-lo como *Marketing*, que custa mais) e uma tradução por idioma do briefing:
   *English (US)* (`en_US`) e/ou *Portuguese (BR)* (`pt_BR`). O corpo precisa ter exatamente cinco
   variáveis, nesta ordem: data, número de notícias, manchetes 1 a 3. Texto sugerido:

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
   *Visit website* com a URL dinâmica `<site.base_url>/{{1}}` (valor de exemplo
   `2026-11-30.en.html`) e ponha `"url_button": true`. O prefixo da URL no template precisa ser
   exatamente o `site.base_url` sem a barra final, seguido de `/`. O Herald envia só o nome da
   página (`<date>.<lang>.html`) e a Meta o acrescenta ao prefixo. `url_button` exige
   `site.base_url`, e um template sem esse botão rejeita o parâmetro extra (erro 132000). A revisão
   pode levar até 24 horas.
4. Ponha os valores no `.env` e ligue o bloco `whatsapp` no `config.json`:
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
do Herald para o código da Meta, padrão `{"pt-BR": "pt_BR", "en": "en_US", "es": "es", "fr": "fr",
"it": "it", "de": "de", "nl": "nl", "pl": "pl", "tr": "tr", "id": "id", "ja": "ja", "ko": "ko"}`; o template precisa de uma tradução aprovada em cada um), `url_button`
(padrão `false`) e `alert_template` (abaixo). Cada destinatário recebe todos os idiomas de
`languages`, então use um idioma por bloco.

**Alertas.** O WhatsApp só recebe alertas de falha de execução com `"alerts": true`. Sem mais
configuração, o alerta é um texto livre, e a Meta o rejeita (erro 131047) a menos que o
destinatário tenha escrito para o seu número nas últimas 24 horas, o que em geral não acontece.
Para alertas que sempre chegam, crie um segundo template *Utility*, por exemplo `herald_alert` com
o texto `Herald failed on {{1}}: {{2}}. Check the run report.`, e ponha
`"alert_template": "herald_alert"`. As duas variáveis dele são a data e o texto do alerta (numa
linha só, com no máximo 500 caracteres).

**Destinatários e consentimento.** Escreva os números em E.164 (`+`, código do país, DDD e número,
como em `+5511999990000`). Só adicione um número depois que a pessoa concordar explicitamente em
receber o briefing pelo WhatsApp. Guarde um registro de quando e como ela concordou. O Herald ainda
não trata sozinho as respostas `STOP` / `PARAR` (isso vem com o bot interativo). Até lá, quando
alguém pedir para sair, tire o número dessa pessoa de `recipients` no mesmo dia.

**Erros.** Os códigos de erro da Meta viram uma linha legível no relatório da execução: 131047
(janela de 24 horas fechada), 131026 (não entregável), 131030 (fora da lista do número de teste),
132001 (template inexistente ou não aprovado naquele idioma), 132000/132018 (as variáveis não batem
com o template), 190 (token expirado) e 130429 (limite de envio). Respostas 429 e 5xx, falhas de
conexão e os códigos transitórios da Meta (2, 4, 80007, 130429, 131000, 131016, 131056, 133004)
ganham no máximo duas novas tentativas, com backoff, respeitando o `Retry-After`. Um timeout
depois que a requisição já saiu não é repetido, para ninguém receber a mensagem duas vezes, e
redirecionamentos nunca são seguidos. Números de telefone saem mascarados em logs e relatórios, e o
token nunca vai para o log.

**Custo.** A Meta cobra por mensagem de template entregue, com um preço que depende do país do
destinatário e da categoria do template (utility sai mais barato que marketing). Respostas livres
dentro da janela de 24 horas contam como mensagens de serviço, e cada número tem 1.000 mensagens de
serviço grátis por mês. O número de teste é gratuito. Veja os valores atuais em
[preços do WhatsApp](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing).

## Matrix

O Herald posta numa sala Matrix de qualquer homeserver pela API client-server
(`PUT /_matrix/client/v3/rooms/{roomId}/send/m.room.message/{txnId}`). Cada mensagem é um evento
`m.text` com um `formatted_body` em HTML e um `body` em texto puro. Um briefing longo é dividido sem
cortar nenhuma notícia, então cada evento fica bem abaixo do limite de 64 KiB por evento do Matrix.

1. Crie um usuário para o bot no seu homeserver, faça login uma vez e copie o token de acesso dele
   (no Element: *Settings > Help & About > Access Token*). Uma conta só para o bot é melhor que a
   sua, porque o token pode fazer tudo o que a conta pode.
2. Convide o bot para a sala e entre nela com ele. Copie o **room ID**, que começa com `!`
   (no Element: *Room settings > Advanced*). Um alias como `#news:example.org` não é aceito.
3. Ponha o token no `.env` e ligue o bloco `matrix` no `config.json`:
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

O id de transação de cada evento vem do dia, do idioma, da parte e do texto. Uma requisição
repetida, ou uma nova execução do mesmo briefing, é deduplicada pelo homeserver em vez de sair
postada duas vezes. Respostas 429 (respeitando `Retry-After` ou `retry_after_ms`), respostas 5xx,
timeouts e falhas de conexão ganham no máximo duas novas tentativas. Redirecionamentos nunca são
seguidos, e o token nunca vai para o log. O homeserver precisa usar `https://`; `http://` puro só é
aceito para localhost e hosts de rede privada, para o token nunca atravessar a internet em texto
claro. O Matrix recebe alertas de falha de execução por padrão (`"alerts": false` desliga). Salas
criptografadas não são suportadas: use uma sala sem criptografia de ponta a ponta. Para testar
contra um homeserver local, veja [`docs/matrix.md`](matrix.md).

## Push no celular (ntfy e Pushover)

A opção mais leve: um push curto por idioma quando o briefing fica pronto, como
"Seu Herald de segunda-feira, 30 de novembro de 2026 está pronto", com o número de notícias e as 3
principais manchetes. Com `site.base_url` definido, um toque nele abre a página do dia.

**ntfy.** Instale o app do ntfy, assine um tópico e ponha o mesmo tópico no bloco `ntfy`. No
servidor público (`https://ntfy.sh`, o padrão), qualquer pessoa que saiba o nome do tópico pode
lê-lo, então escolha um nome longo e aleatório e guarde-o no `.env`. Num servidor seu, defina
`server` e, se ele exigir login, um token de acesso (`tk_...`) em `NTFY_TOKEN`. O Herald posta JSON
na raiz do servidor (`topic`, `title`, `message`, `click`, `tags`, `priority`).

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

**Pushover.** Crie um aplicativo em [pushover.net](https://pushover.net/apps/build) para obter um
token de API e copie a sua user key no painel (os dois têm 30 letras e dígitos). O Herald posta em
`https://api.pushover.net/1/messages.json` com o título, a mensagem (cortada em 1024 caracteres)
e, com `site.base_url`, o link da página. `device` limita o push a um dos seus dispositivos, e
`sound` escolhe um som.

```
PUSHOVER_TOKEN=your-pushover-app-token
PUSHOVER_USER=your-pushover-user-key
```
```json
{
  "type": "pushover", "enabled": true, "languages": ["pt-BR"],
  "token": "${PUSHOVER_TOKEN}", "user": "${PUSHOVER_USER}", "priority": 0, "alert_priority": 1
}
```

Os dois recebem alertas de falha de execução por padrão, com `alert_priority` (ntfy `4`, alta;
Pushover `1`, alta); `"alerts": false` desliga. A prioridade de emergência do Pushover (`2`) não é
usada, porque exige confirmação de recebimento. Falhas de conexão ganham no máximo duas novas
tentativas. No ntfy, as respostas 429 e 503 também, respeitando o `Retry-After`; outras respostas
5xx não são repetidas, porque o push pode já ter saído. O Pushover repete respostas 5xx com pelo
menos 5 segundos de intervalo, como a API dele pede; o 429 dele significa que a cota mensal
acabou, então não é repetido. Um timeout depois que a requisição já saiu não é repetido, para
ninguém receber o push duas vezes, e redirecionamentos nunca são seguidos. O servidor do ntfy
precisa usar `https://`; `http://` puro só é aceito para localhost e hosts de rede privada. Tokens,
chaves e o tópico do ntfy ficam fora de logs e relatórios.

## Slack e Discord

Os dois postam o briefing num canal por um incoming webhook.

1. **Slack:** crie um app em [api.slack.com/apps](https://api.slack.com/apps), ative
   *Incoming Webhooks*, adicione um webhook ao canal e copie a URL dele. **Discord:** nas
   configurações do canal, escolha *Integrations > Webhooks > New Webhook* e copie a URL. Qualquer
   pessoa com a URL consegue postar no canal, então trate-a como segredo.
2. Ponha a URL no `.env` e ligue o bloco no `config.json`:
   ```
   SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...
   DISCORD_WEBHOOK_URL=https://discord.com/api/webhooks/...
   ```
   ```json
   { "type": "slack", "enabled": true, "languages": ["en"], "webhook_url": "${SLACK_WEBHOOK_URL}" },
   { "type": "discord", "enabled": true, "languages": ["en"], "webhook_url": "${DISCORD_WEBHOOK_URL}" }
   ```

O Slack recebe seções no formato do Slack, divididas abaixo do limite de 3.000 caracteres por
bloco. O Discord renderiza o Markdown como está, dividido abaixo do limite de 2.000 caracteres por
mensagem, sem prévias de link, para o briefing não virar um paredão de embeds, e com as menções
desligadas, para o texto de um feed nunca notificar ninguém. Um briefing longo vira de 20 a 40
mensagens no Discord: quando um dos dois serviços responde "too many requests", o Herald espera o
tempo pedido (até um minuto) e manda a mesma mensagem de novo, em até três tentativas. Os dois
recebem alertas de falha de execução por padrão (`"alerts": false` desliga).

## Microsoft Teams (webhook do Workflows)

O Herald posta Adaptive Cards num canal do Teams por um webhook do Workflows (Power Automate). Os
antigos webhooks de conector do Office 365 (`*.webhook.office.com`, MessageCard) foram desativados
pela Microsoft em maio de 2026; o Herald recusa essas URLs com uma dica para criar um webhook do
Workflows no lugar.

1. No Teams, abra o canal, escolha **⋯ > Workflows** e pegue o template
   **Post to a channel when a webhook request is received**. Escolha a equipe e o canal e conclua.
   O Teams mostra a URL do webhook: copie. Qualquer pessoa com a URL consegue postar no canal, então
   trate-a como segredo.
2. Ponha a URL no `.env` e ligue o bloco `teams` no `config.json`:
   ```
   TEAMS_WEBHOOK_URL=https://...powerplatform.com/.../triggers/manual/paths/invoke?...&sig=...
   ```
   ```json
   { "type": "teams", "enabled": true, "languages": ["pt-BR"], "webhook_url": "${TEAMS_WEBHOOK_URL}" }
   ```

O Teams rejeita mensagens acima de 28 KB, então o briefing costuma chegar em alguns cards, cada um
com seções inteiras. Os cards saem com um segundo de intervalo (`interval_s`), porque cada chamada
ao webhook inicia uma execução separada do fluxo, e chamadas enviadas juntas podem chegar fora de
ordem. Os posts aparecem com a identidade do Workflows; o Teams não deixa um webhook escolher o
próprio nome ou ícone.

Os alertas de falha de execução vêm ligados por padrão (`"alerts": false` desliga). Uma chamada ao
Workflows não é idempotente: o Herald só repete falhas de conexão e 429 (respeitando o
`Retry-After`), nunca 5xx ou timeouts, então um card nunca é postado duas vezes. Os erros mostram o
código de erro do fluxo (por exemplo `WorkflowNotFound` depois que o fluxo foi apagado), o `sig` da
URL sai oculto e redirecionamentos nunca são seguidos.

## Google Chat (webhook do espaço)

O Herald posta o briefing num espaço do Google Chat pelo incoming webhook do espaço, um card por
seção. Os webhooks exigem uma conta do Google Workspace cujo administrador os permita.

1. No Google Chat, abra o espaço, clique no nome dele e escolha **Apps & integrations > Webhooks >
   Add webhook**. Dê um nome (por exemplo Herald) e salve. Copie a URL: ela leva uma `key` e um
   `token`, e qualquer pessoa com ela consegue postar no espaço, então trate-a como segredo.
2. Ponha a URL no `.env` e ligue o bloco `google_chat` no `config.json`:
   ```
   GOOGLE_CHAT_WEBHOOK_URL=https://chat.googleapis.com/v1/spaces/AAAA.../messages?key=...&token=...
   ```
   ```json
   { "type": "google_chat", "enabled": true, "languages": ["pt-BR"], "webhook_url": "${GOOGLE_CHAT_WEBHOOK_URL}" }
   ```

Todas as mensagens de um dia (todos os idiomas e um eventual alerta de falha) vão para uma thread
só, com a chave `herald-<date>`. Num espaço sem threads, elas simplesmente aparecem uma depois da
outra. O Chat limita uma mensagem a 32.000 bytes, então um briefing longo é dividido em várias
mensagens entre uma seção e outra, enviadas com 1,1 segundo de intervalo (`interval_s`), porque o
Chat aceita uma mensagem por segundo por espaço.

Os alertas de falha de execução vêm ligados por padrão (`"alerts": false` desliga). O Herald só
repete falhas de conexão e 429 (até 3 tentativas, respeitando o `Retry-After`), nunca 5xx ou
timeouts, porque a mensagem pode já estar no espaço. Toda mensagem também leva um `requestId` que
continua igual entre essas tentativas, então o Chat pode devolver a mensagem que já criou em vez de
postá-la duas vezes. Os erros mostram o status do Google (por exemplo `UNAUTHENTICATED` para uma
key ou um token errado), a `key` e o `token` saem ocultos e redirecionamentos nunca são seguidos.

## Email para assinantes

O email só vai para quem confirmou a assinatura, então adicione pelo menos o seu próprio endereço,
com `--confirmed`, já que você consente por si (sem ele o Herald manda antes um link de
confirmação). Cada endereço recebe um idioma; adicioná-lo de novo com outro `--lang` troca o idioma.

```bash
uv run herald subscribers add someone@example.com --lang pt-BR --source "site form"
uv run herald subscribers confirm <token>       # usually triggered by the confirmation link
uv run herald subscribers list|export|unsubscribe|delete|prune
```

Cada endereço recebe um idioma; adicioná-lo de novo com outro `--lang` troca o idioma dele. Uma
execução ou um `notify send` cujo canal de email não encontra endereço confirmado em nenhum dos
seus idiomas avisa (o relatório da execução lista o aviso em `warnings:`) em vez de dar sucesso
calado. Um idioma sem ninguém enquanto outro tem assinantes vira só uma linha de info no log.

Veja [`docs/privacy.md`](privacy.md) para as regras de consentimento, descadastro e retenção.

O email é uma página HTML responsiva no visual do Herald (fonte serifada sobre papel, um único
destaque em cor quente) que fica boa no Gmail, no Outlook e no Apple Mail, no tema claro ou escuro,
com uma alternativa em texto puro e uma linha de prévia feita das primeiras manchetes. Ele fica
abaixo dos 102 KB a partir dos quais o Gmail corta a mensagem: um briefing longo demais mostra as
primeiras seções inteiras e um link para a página completa no site estático. O logo é um PNG:
defina `logo_url` ou publique o [site estático](#site-estático-e-feeds) com `site.base_url`, e o
Herald usa a cópia que ele põe ao lado dos briefings. Sem nenhum dos dois, o email mostra o nome em
texto. Todo email leva um link de descadastro e os headers `List-Unsubscribe`; com um
`unsubscribe_base_url` em `https://`, o Gmail e o Yahoo mostram um botão de descadastro com um
clique (RFC 8058). O endpoint é opcional: sem ele (`HERALD_UNSUBSCRIBE_URL` vazio) o link é um
`mailto:` para o remetente, o que basta quando você manda para si mesmo; uma lista com outras
pessoas deve ter um ([email.md](email.md)).

Dois transportes enviam a mesma mensagem:

| `transport` | Chaves | Observações |
|---|---|---|
| `smtp` (padrão) | `smtp_host`, `smtp_port` (padrão 587), `starttls` (padrão `true`) ou `ssl` (porta 465), `username`, `password` | Qualquer provedor ou um servidor próprio. Ajuste a porta e os campos de TLS no bloco para um servidor que não use a 587 com STARTTLS. Com `username` vazio (`SMTP_USER` não definido, como o `${SMTP_USER:-}` permite) o Herald não faz login |
| `resend` | `api_key: "${RESEND_API_KEY}"` | API do [Resend](https://resend.com); repete 429, 5xx e erros de rede com uma chave de idempotência, então uma nova tentativa dentro da janela de idempotência de 24 horas do Resend nunca envia o email duas vezes |

```json
{ "type": "email", "enabled": true, "transport": "resend", "api_key": "${RESEND_API_KEY}",
  "from": "Herald <briefing@news.example.com>",
  "unsubscribe_base_url": "${HERALD_UNSUBSCRIBE_URL}", "privacy_url": "https://example.com/privacy" }
```

**Bounces.** Quando o servidor recusa um endereço de vez (um `5xx` do SMTP como "user unknown", ou
o Resend rejeitando o endereço `to`), o Herald marca o assinante como `bounced` e para de mandar
email para ele; a execução continua verde e informa quantos voltaram. Uma recusa temporária
(`4xx`) não é repetida: aquele endereço fica sem o email de hoje, a entrega aparece como falha e o
assinante continua ativo para a próxima execução. Recusas por política e por autenticação
(`5.7.x`, `530`, `535`) são culpa do remetente, não do endereço, então fazem a entrega falhar sem
marcar ninguém; o mesmo vale para uma execução em que nada foi entregue. Os relatórios da execução
mostram só códigos de status (como `SMTP 550 5.1.1`), nunca o texto de resposta do servidor nem
endereços. Para reativar um endereço, adicione-o de novo com `--confirmed`.

Antes do primeiro envio, configure SPF, DKIM e DMARC no domínio do `from` e teste localmente com o
Mailpit: [`docs/email.md`](email.md) tem os registros de DNS e um checklist de entregabilidade.

## Webhook para agentes

O canal `webhook` faz POST de eventos JSON versionados que qualquer plataforma de agentes (ou um
serviço seu) pode consumir. Adicione uma entrada por destino; cada uma tem os próprios `languages`,
`events`, autenticação e formato.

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

- **Eventos:** `briefing.published` (um por idioma) e `run.failed` (`date`, `language`,
  `run_id` e o erro, com os segredos ocultos). Por padrão, `events` tem os dois.
- **`id`** é o mesmo para o mesmo dia, tipo e idioma (no `run.failed`: a mesma execução), então
  descarte os eventos cujo `id` você já viu. Os headers `X-Herald-Event` e `X-Herald-Event-Id`
  levam o tipo e o id em todos os formatos.
- **Autenticação:** `{"type": "hmac", "secret": ...}` adiciona `X-Herald-Signature: t=<ts>,v1=<hex>`,
  um HMAC-SHA256 de `"<ts>." + body`; `{"type": "standard-webhooks", "secret": "whsec_..."}` assina
  conforme o [Standard Webhooks](https://www.standardwebhooks.com/) (`webhook-id` = o `id` do
  evento, `webhook-timestamp`, `webhook-signature: v1,<base64>`), que o OpenBot e o Hermes aceitam;
  `{"type": "bearer", "token": ...}` envia `Authorization: Bearer <token>`; `headers` adiciona
  headers fixos. Os valores vêm do `.env` como `${VAR}`. Se algum deles ainda for um `${VAR}` não
  resolvido, nada é enviado e o relatório da execução diz qual variável falta. Um `secret` no nível
  de cima (configs antigas) ainda significa HMAC.
- **Formato:** `"full"` (o envelope), `"markdown"` ou `"text"` (`{id, type, title, markdown}`
  ou `{..., text}`), ou um `template` para plataformas que querem o próprio formato, como
  `"template": "{\"message\": \"$text\"}"`. Variáveis: `$date`, `$language`, `$title`,
  `$markdown`, `$text`, `$url`, `$count`, inseridas com escape de JSON; qualquer outro `$` fica
  como está (escreva `$date`, não `${date}`, que é lido como variável de ambiente). O resultado
  precisa ser JSON válido, senão a entrega falha. `$url` e `data.url` apontam para a página do
  briefing quando `site.base_url` está definido.
- **Limite de tamanho:** `max_body_bytes` (opcional, por destino; o OpenBot aceita 65536). Um corpo
  maior sai no formato `markdown`, cortado entre seções e terminando com um link para o briefing
  completo quando `site.base_url` está definido; se nem assim couber, nada é enviado e o relatório
  da execução diz por quê.
- **Entrega:** `timeout_s` (padrão 10). Até 3 novas tentativas com backoff exponencial (2, 4, 8 s,
  ou o `Retry-After` do receptor) em 5xx, 429 e erros de rede; nunca nos outros 4xx.
  Redirecionamentos não são seguidos: um 3xx conta como falha. As falhas vão para o relatório da
  execução.

O JSON Schema é [`docs/schemas/herald-event-v1.json`](../schemas/herald-event-v1.json); exemplos de
verificação de assinatura em Python e Node estão em [`docs/webhooks.md`](webhooks.md). Para testar
sem nenhuma plataforma de agentes, rode o receptor local e aponte `url` para ele:

```bash
uv run herald dev sink --port 8787 --secret "$HERALD_WEBHOOK_SECRET" --out herald-sink
# HERALD_WEBHOOK_URL=http://127.0.0.1:8787/ in .env, then: uv run herald
```

Ele confere a assinatura (`--standard-webhooks-secret` para Standard Webhooks, `--token` para
bearer), valida o envelope, imprime uma linha por evento e salva cada um como JSON em `--out`. Sem
`--secret`, ele aceita qualquer assinatura, o que basta para ver os eventos chegarem sem pôr o
segredo no seu shell.

Com a imagem Docker, `127.0.0.1` dentro do contêiner do Herald é o próprio contêiner. Rode o
receptor num contêiner próprio, numa rede Docker privada, rode o contêiner do Herald na mesma rede
(`--network herald-test`) e aponte a URL para o nome do contêiner do receptor. Nenhuma porta abre
no host, então um firewall no host (o ufw descartando o tráfego de entrada) não bloqueia o teste:

```bash
docker network create herald-test
docker run -d --name herald-sink --network herald-test --user "$(id -u):$(id -g)" -v "$PWD/data:/app/data" ghcr.io/felipebossolani/herald:beta dev sink --host 0.0.0.0 --port 8787 --out /app/data/sink
# HERALD_WEBHOOK_URL=http://herald-sink:8787/ in .env, then run Herald with --network herald-test
```

Não publique a porta do receptor com `-p 8787:8787`: ele não tem autenticação e grava arquivos, e
as portas publicadas pelo Docker passam por cima de firewalls no host, como o ufw. Se uma porta no
host for mesmo necessária, prenda-a só ao host, `-p 127.0.0.1:8787:8787`. Depois,
`docker rm -f herald-sink` e `docker network rm herald-test` removem os dois.

Receitas passo a passo para plataformas de agentes (OpenBot, Hermes, OpenClaw, Claude Desktop /
Claude Code, n8n) estão em [`docs/integrations/README.md`](integrations/README.md).

## Site estático e feeds

Com `site.enabled`, cada briefing também é publicado em `site.dir` (padrão `docs/briefings`) como
HTML simples, que qualquer hospedagem estática serve: uma página por dia e idioma
(`2026-11-30.en.html`), o Markdown de origem (`2026-11-30.en.md`) e um histórico em `index.html`,
além dos logos em PNG que o email usa (`email-logo.png`, `email-logo-dark.png`). Com
[horários por categoria](scheduling.md#horários-por-categoria), cada edição que não seja a padrão
ganha a sua página, como `2026-11-30.2000.en.html`.

Defina `site.base_url` com a URL pública dessa pasta e cada idioma ganha também três feeds, com uma
entrada por briefing (cada edição de um dia é uma entrada) cobrindo os últimos `site.feed_days`
dias (padrão 30):

| Arquivo | Formato |
|---|---|
| `<lang>/feed.xml` | RSS 2.0 |
| `<lang>/atom.xml` | Atom 1.0 |
| `<lang>/feed.json` | JSON Feed 1.1 |

```json
"site": {
  "enabled": true,
  "dir": "docs/briefings",
  "base_url": "https://you.github.io/herald/briefings",
  "feed_days": 30
}
```

Por exemplo, `https://you.github.io/herald/briefings/en/feed.xml`. Toda página aponta para os seus
feeds no `<head>`, então os leitores de feed os encontram pelo endereço da página. Sem `base_url`
não há feeds, porque feeds precisam de links absolutos. Páginas e feeds são refeitos a partir do
Markdown em cada execução; apague um `.md` e a página dele some junto. O horário de atualização de
uma entrada só muda quando o texto dela muda (registrado em `.feed-state.json`), então os leitores
não veem dias antigos como novos. A pasta também ganha um `.nojekyll`: quando ela é a raiz de um
deploy por branch do GitHub Pages, o Pages serve os arquivos como estão, em vez de renderizar os
`.md` por cima das páginas `.html` (se a origem for uma pasta acima, como `/docs`, ponha um
`.nojekyll` lá). O workflow diário do GitHub Actions faz commit da pasta.

**GitHub Pages.** O `.github/workflows/pages.yml` publica o site do projeto (`site/`), os arquivos
da marca e `docs/briefings` (como `briefings/`) a cada push na `main` que mexa neles e depois de
cada execução diária. Ative uma vez em Settings → Pages → Source: "GitHub Actions" e depois defina
`base_url` como `https://<user>.github.io/<repo>/briefings`.
