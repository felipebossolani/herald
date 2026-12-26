# Checklist de lançamento

Cada caminho de entrega é provado isoladamente antes de uma versão que o altere: um canal, uma
execução real, nada mais no circuito. Três camadas rodam sem nenhuma conta nos serviços (a suíte de
testes, a varredura de contratos e o teste ponta a ponta local); o que elas não conseguem provar
precisa das contas reais do dono. Issue de acompanhamento: #21.

## Como cada verificação roda

Toda verificação tem dois passos:

1. **Prévia, offline.** `herald notify preview --sample --channel <type>` imprime as requisições
   exatas que o canal enviaria, com a rede desligada. As credenciais só precisam estar definidas.
2. **Envio ao vivo.** `herald notify send --sample --channel <type>` entrega de verdade o briefing
   de exemplo incluído, pelo mesmo código do notifier, imprime `-> ok` ou `-> failed` por entrega e
   sai com código 1 quando uma delas falha. Adicione `--alert` para mandar no lugar o alerta de
   execução com falha.

`--channel` escolhe todos os notifiers daquele tipo na configuração, ligados ou não, e nada mais.
Se a sua configuração tem dois notifiers do mesmo tipo (dois webhooks, digamos), use uma cópia só
com o que está em teste. Os assinantes vêm do banco, nunca dos exemplos: rode os envios ao vivo com
um `--data-dir` descartável, para que só o chat do operador configurado (`chat_id`, `room_id`,
tópico) seja alcançado, e adicione ali um assinante de teste quando o canal manda para uma lista
(email). Nunca aponte uma verificação ao vivo para o `data/` de produção.

Os comandos abaixo supõem o `.env` real carregado e um diretório de dados descartável. O exemplo
incluído tem 3 notícias; para as verificações de tamanho, copie para lá um dia longo de verdade (os
dados da execução não guardam credenciais, e o `subscribers.db` fica de fora):

```bash
D="$(mktemp -d)"
cp -r data/briefings data/herald.db "$D"/   # optional: then add --date YYYY-MM-DD to a send
```

## Status dos conectores

| Conector | Testes com um fake | Contrato do serviço | Varredura longa, todos os idiomas | Ponta a ponta local | Status |
|---|---|---|---|---|---|
| Email por SMTP | `test_email.py`, `test_notify.py` | cabeçalhos brutos verificados | n/a (SMTP) | Mailpit, todos os idiomas | e2e local passa; corrigido em #139, #140 |
| Email pelo Resend | `test_email.py` (`FakeResend`) | `resend.json` | sim | nenhum (só API) | só contrato |
| Canal do Telegram | `test_notify.py`, `test_preview.py` | `telegram.json` | sim | nenhum | só contrato; ao vivo em 2026-11-30 |
| Bot do Telegram | `test_bot.py` (`FakeBotAPI`) | `telegram.json` | n/a | nenhum | só contrato |
| WhatsApp Cloud API | `test_whatsapp.py` | `whatsapp.json` | sim, template e texto | nenhum | só contrato |
| Slack | `test_chat.py` | `slack.json` | sim | nenhum | só contrato; corrigido em #141 |
| Discord | `test_chat.py` | `discord.json` | sim | nenhum | só contrato; corrigido em #141 |
| Microsoft Teams | `test_teams.py` | `teams.json` | sim | nenhum | só contrato |
| Google Chat | `test_google_chat.py` | `google_chat.json` | sim | nenhum | só contrato |
| Matrix | `test_matrix.py` | `matrix.json` | sim | Conduit: briefing e alerta | e2e local passa |
| ntfy | `test_push.py` | `ntfy.json` | sim | ntfy auto-hospedado: briefing, alerta, link de clique | e2e local passa |
| Pushover | `test_push.py` | `pushover.json` | sim | nenhum | só contrato |
| Webhook (HMAC, Standard Webhooks, bearer) | `test_webhook.py`, `test_integration_docs.py` | `docs/schemas/herald-event-v1.json` | sim, completo e com limite de 64 KiB | `herald dev sink`: briefing, `run.failed`, credencial errada recusada | e2e local passa |

"Só contrato" significa que cada requisição que o Herald monta é conferida contra a API documentada
do serviço, mas nenhum servidor do serviço respondeu a ela nesta versão: a verificação ao vivo
abaixo é a prova.

## Varredura de contratos (na suíte de testes)

`tests/test_connector_contracts.py` roda `herald notify preview` para cada canal de serviço com um
briefing longo em todos os idiomas de saída (`tests/long_briefing.py`: 60 notícias em 24 seções mais
uma agenda, 63-72 KB de Markdown por idioma, montado com o renderizador real e semeado com
colchetes, `&`, `<`, `>`, uma URL de 300 caracteres e um emoji). Cada requisição gravada precisa
passar no contrato do canal em `tests/contracts/` (ou no schema de evento publicado) e no limite de
tamanho do serviço, e, nos canais que levam o briefing inteiro, as mensagens de cada idioma juntas
precisam conter as 60 notícias. Ela roda no gate do Docker e no CI.

No que um idioma longo se transforma: Telegram 18-21 mensagens, Discord 37-41, WhatsApp em texto
17-19, Matrix 6 eventos, Teams 4 cards, Google Chat 3-4 mensagens, Slack 1 mensagem de cerca de
26 blocos (75 KB), email 1 mensagem (HTML cortado em seções inteiras abaixo de 100 KB), os canais
de push e o template do WhatsApp 1 mensagem curta.

## Coberto pelo teste ponta a ponta local

`scripts/e2e-local.sh <channel|all>` sobe substitutos locais a partir do `docker-compose.e2e.yml`
(Mailpit, um homeserver Matrix Conduit, um servidor ntfy auto-hospedado e três receptores
`herald dev sink`) e então, um canal por vez, com uma configuração que só tem aquele notifier
(`scripts/e2e/<channel>.json`) e um volume de dados novo, roda `herald notify send --sample` (e
`--alert` quando o canal manda alertas) na imagem de runtime e confere a entrega pela API do
próprio substituto. Ele imprime PASS/FAIL por canal e sai com código diferente de zero numa falha.
Precisa de Docker, `curl` e `openssl`, gera credenciais de webhook novas a cada execução, abre
portas só em 127.0.0.1 e remove tudo no fim (`E2E_KEEP=1` mantém os substitutos no ar para você
dar uma olhada; `docker compose -p herald-e2e down -v` os remove depois). É opcional e nunca roda
no CI.

| Canal | Substituto | Verificado por |
|---|---|---|
| `email` (SMTP) | Mailpit | um assinante por idioma: assunto naquele idioma, partes de texto e HTML, `<html lang>`, um `List-Unsubscribe: <https://...>` literal e o `List-Unsubscribe-Post` de um clique nos cabeçalhos brutos (`scripts/e2e/check_email.py`) |
| `matrix` | Conduit (usuário do bot e sala registrados pelo script) | `GET /rooms/{room}/messages`: `m.text` com um `formatted_body` `org.matrix.custom.html`, a manchete do exemplo e depois o alerta |
| `ntfy` | ntfy auto-hospedado | `GET /<topic>/json?poll=1`: a manchete principal, o link `click` para a página do dia e depois o alerta |
| `webhook-hmac` | `herald dev sink --secret` | envelopes `briefing.published` e `run.failed` salvos pelo sink, que os valida contra o schema; um segredo errado é recusado com 401 |
| `webhook-standard-webhooks` | `herald dev sink --standard-webhooks-secret` | o mesmo, com assinatura Standard Webhooks |
| `webhook-bearer` | `herald dev sink --token` | o mesmo, com `Authorization: Bearer` |

- [ ] `scripts/e2e-local.sh all` imprime PASS para todos os canais no commit da versão.

O teste local prova o lado do Herald em cada protocolo. Ele não substitui as verificações com
contas reais abaixo para os serviços hospedados (ntfy.sh, um homeserver público, um provedor SMTP
real).

## Verificações ao vivo, por importância para o lançamento

Cada item: de que conta você precisa, o que configurar, o que rodar, o que procurar. Rode a prévia
primeiro; ela precisa imprimir `-> ok` para cada idioma antes que qualquer coisa saia.

- [ ] **Email por um provedor real** (Resend com um domínio verificado, ou o seu provedor SMTP).
  - Conta: o provedor, um (sub)domínio de envio com SPF, DKIM e DMARC ([email.md](email.md)),
    uma caixa de entrada do Gmail e mais uma (Outlook ou Apple Mail).
  - Configure: uma cópia da configuração só com o bloco `email`: `transport`, `from` naquele
    domínio e uma `unsubscribe_base_url` `https://` que você controla; `RESEND_API_KEY` ou
    `SMTP_*` no `.env`.
  - Rode:
    ```bash
    uv run herald --config config.email.json notify preview --sample --channel email
    uv run herald --config config.email.json --data-dir "$D" subscribers add you@gmail.com --lang pt-BR --confirmed
    uv run herald --config config.email.json --data-dir "$D" notify send --sample --channel email
    uv run herald --config config.email.json --data-dir "$D" notify send --date YYYY-MM-DD --channel email
    ```
  - Procure: o botão **Cancelar inscrição** do Gmail ao lado do remetente (um clique: apertá-lo
    precisa chegar ao seu endpoint como um `POST` com `List-Unsubscribe=One-Click`); *Mostrar
    original* diz `PASS` para SPF, DKIM e DMARC; no dia longo, nada de "[Mensagem cortada]", e o
    email termina com o aviso "N de M seções (cortado pelo limite de tamanho)" e um link para a
    página completa (com `site.enabled` e `site.base_url`); os modos claro e escuro legíveis.
    Envie uma vez para o [mail-tester.com](https://www.mail-tester.com/).
- [x] **Canal do Telegram**: validado para a 0.1.0-beta em 2026-11-30. Confira de novo com um dia
  longo:
  ```bash
  uv run herald --data-dir "$D" notify send --date YYYY-MM-DD --channel telegram
  ```
  Procure: cerca de 20 mensagens por idioma, em ordem, links como links de texto, nenhum erro
  "can't parse entities". O Telegram permite cerca de 20 mensagens por minuto num grupo: num chat
  de grupo, a execução espera o `retry_after` em vez de falhar.
- [ ] **Bot do Telegram** (precisa de uma segunda conta do Telegram como assinante).
  - Configure: `"subscribers": true` no bloco `telegram`; rode
    `uv run herald --data-dir "$D" bot telegram` num terminal.
  - Rode, da segunda conta, num chat privado: `/start`, aperte confirmar, `/lang en`,
    `/follow br`, `/today`, `/export`; depois, do seu terminal,
    `uv run herald --data-dir "$D" notify send --sample --channel telegram`; por fim `/stop`,
    `/start` de novo e `/delete`.
  - Procure: respostas no idioma escolhido; o `/today` chega inteiro em várias mensagens; o
    `notify send` chega ao assinante em inglês; `uv run herald --data-dir "$D" subscribers list`
    mostra o chat depois da confirmação e nada depois do `/delete`.
- [ ] **WhatsApp** (Cloud API). Comece cedo: a Meta demora a aprovar o template.
  - Conta: um app do Meta Business com WhatsApp, o número de teste (ou um real) e o seu telefone
    verificado como destinatário; um token de System User; o template `herald_daily` aprovado em
    `pt_BR` (e `en_US`) com exatamente cinco variáveis
    ([channels.md](channels.md#whatsapp-cloud-api-oficial)).
  - Configure: `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_TOKEN`, o seu número em `recipients`.
  - Rode:
    ```bash
    uv run herald notify preview --sample --channel whatsapp
    uv run herald --data-dir "$D" notify send --sample --channel whatsapp
    ```
  - Procure: o template com a data, o número de notícias e três manchetes, no idioma certo. Os
    erros 132000 ou 132001 querem dizer que as variáveis ou o idioma do template não batem. Depois,
    mande uma mensagem do seu telefone para o bot e, dentro de 24 horas, teste `"mode": "text"` com
    um dia longo: cerca de 18 mensagens, em ordem.
- [ ] **Push por webhook para o OpenBot** (Standard Webhooks), conforme
  [integrations/openbot.md](integrations/openbot.md):
  ```bash
  uv run herald --config config.openbot.json notify preview --sample --channel webhook
  uv run herald --config config.openbot.json --data-dir "$D" notify send --sample --channel webhook
  uv run herald --config config.openbot.json --data-dir "$D" notify send --sample --alert --channel webhook
  ```
  Procure: a rotina dispara uma vez por evento e verifica a assinatura; um dia longo fica abaixo do
  limite de 64 KiB do OpenBot com `max_body_bytes` (corpo `markdown` truncado).
- [x] **OpenBot via MCP**: validado para a 0.1.0-beta em 2026-11-30 (veja
  [integrations/openbot.md](integrations/openbot.md)). Confira de novo:
  `uv run herald-mcp --http`, depois peça `herald_briefing` ao agente do OpenBot.
- [ ] **Push por webhook para o Hermes**, conforme
  [integrations/hermes.md](integrations/hermes.md): os mesmos três comandos com
  `config.hermes.json` (uma cópia só com o webhook do Hermes).
- [ ] **Webhook genérico** contra um request bin e cada receita restante em
  [integrations/](integrations/): os mesmos comandos com a cópia de configuração daquela receita.
- [ ] **Slack** (um workspace onde você possa adicionar um app com incoming webhook num canal de
  teste).
  ```bash
  uv run herald notify preview --sample --channel slack
  uv run herald --data-dir "$D" notify send --sample --channel slack
  uv run herald --data-dir "$D" notify send --date YYYY-MM-DD --channel slack
  ```
  Procure: uma mensagem por idioma, com títulos de seção em negrito e links como rótulos. O dia
  longo é a questão em aberto: o Slack documenta 3.000 caracteres por bloco e 50 blocos por
  mensagem, mas nenhum tamanho total, e um dia longo é uma mensagem de cerca de 26 blocos. Se o
  Slack responder `invalid_blocks`, `msg_too_long` ou algo parecido, abra uma issue com a resposta.
- [ ] **Discord** (um servidor de teste onde você possa criar um webhook de canal).
  ```bash
  uv run herald notify preview --sample --channel discord
  uv run herald --data-dir "$D" notify send --date YYYY-MM-DD --channel discord
  ```
  Procure: de 20 a 40 mensagens por idioma, em ordem, sem prévia de links e sem marcar ninguém;
  `-> ok` mesmo quando o Discord limita a taxa (a execução pausa e reenvia).
- [ ] **Microsoft Teams** (uma equipe onde você possa adicionar o fluxo de trabalho "Post to a
  channel when a webhook request is received").
  ```bash
  uv run herald notify preview --sample --channel teams
  uv run herald --data-dir "$D" notify send --date YYYY-MM-DD --channel teams
  ```
  Procure: alguns cards em ordem, com títulos de seção em negrito e links que funcionam; o
  histórico de execuções do fluxo mostra que todas deram certo.
- [ ] **Google Chat** (uma conta do Google Workspace cujo admin permita webhooks, e um espaço).
  ```bash
  uv run herald notify preview --sample --channel google_chat
  uv run herald --data-dir "$D" notify send --date YYYY-MM-DD --channel google_chat
  uv run herald --data-dir "$D" notify send --sample --alert --channel google_chat
  ```
  Procure: todas as mensagens do dia, e o alerta, numa única thread `herald-<date>`; cards com
  títulos de seção e links.
- [ ] **ntfy no ntfy.sh** (o app do ntfy no seu celular, inscrito num tópico longo e aleatório).
  ```bash
  uv run herald --data-dir "$D" notify send --sample --channel ntfy
  uv run herald --data-dir "$D" notify send --sample --alert --channel ntfy
  ```
  Procure: o push com a data, o número de notícias e três manchetes; com `site.base_url`, tocar
  nele abre a página do dia; o alerta chega com prioridade alta.
- [ ] **Pushover** (um token de aplicativo e a sua user key).
  ```bash
  uv run herald notify preview --sample --channel pushover
  uv run herald --data-dir "$D" notify send --sample --channel pushover
  ```
  Procure: o mesmo push curto, o link da página (com `site.base_url`) e o alerta com prioridade
  alta com `--alert`.
- [ ] **Matrix num homeserver público** (uma conta de bot e uma sala sem criptografia em que ela
  entrou).
  ```bash
  uv run herald --data-dir "$D" notify send --date YYYY-MM-DD --channel matrix
  ```
  Procure: o Element renderiza títulos, negrito e links; um dia longo dá cerca de 6 eventos, em
  ordem.

## Outras verificações do lançamento

- [ ] **Site estático e feeds no GitHub Pages**: o workflow `pages` publica; abra a página do dia e
  valide as URLs do RSS, do Atom e do JSON Feed.
- [ ] **Alerta de falha, forçado.** Primeiro por canal (`--alert` acima), depois uma execução real
  com falha:
  ```bash
  uv run herald notify preview --sample --alert
  # a real failure: an invalid AI key makes scoring fail and the run sends the alert
  ANTHROPIC_API_KEY=invalid HERALD_AI_PROVIDER=anthropic uv run herald --data-dir "$D" run --hours 6
  ```
- [ ] **Imagem Docker do GHCR numa máquina limpa** (sem checkout, só uma configuração e o `.env`).
  O primeiro comando precisa imprimir `herald <version>` da tag que você baixou:
  ```bash
  docker run --rm ghcr.io/felipebossolani/herald:<version> --version
  docker run --rm --env-file .env -v "$PWD/config.json:/app/config.json:ro" \
    ghcr.io/felipebossolani/herald:<version> notify preview --sample --channel telegram
  docker run --rm --env-file .env -v "$PWD/config.json:/app/config.json:ro" \
    -v herald-check:/app/data ghcr.io/felipebossolani/herald:<version> run
  docker volume rm herald-check
  ```
- [ ] **Credenciais trocadas antes do lançamento público.**
