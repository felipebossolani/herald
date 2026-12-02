# OpenBot

<!-- description: Conecte o Herald ao OpenBot: um agente com as ferramentas MCP do Herald, uma rotina de entrega diária e um evento de webhook assinado a cada briefing publicado. -->

Status: **MCP verificado** (2026-11-29, OpenBot v0.81.1, streamable HTTP com header de bearer).
Push por webhook: **documentado** (assinatura Standard Webhooks; segue a documentação oficial,
ainda não foi executado contra uma instalação real).

Documentação oficial usada (a documentação do OpenBot fica no repositório dele):
[webhooks](https://github.com/nightly-labs/openbot/blob/main/docs/webhooks.md),
[integrações](https://github.com/nightly-labs/openbot/blob/main/docs/architecture/integrations.md),
[glossário](https://github.com/nightly-labs/openbot/blob/main/docs/glossary.md),
[releases](https://github.com/nightly-labs/openbot/releases).

## O que você ganha

- **Pull:** um agente do OpenBot com as ferramentas MCP do Herald responde perguntas sobre o
  briefing de hoje, uma categoria dele ou notícias passadas, e pode mudar o que você acompanha.
- **Entrega diária:** uma rotina do OpenBot roda num horário fixo, pede o briefing e manda a
  resposta para onde você escolher.
- **Push:** quando o Herald publica, ele faz POST de um evento assinado para uma rotina de webhook
  do OpenBot, que age em cima dele na hora.

## Pull: MCP

**1. Sirva o Herald por HTTP.** No `.env` do Herald, defina `HERALD_MCP_TOKEN` (16 ou mais
caracteres, `openssl rand -hex 32`) e depois:

```bash
uv run herald-mcp --http            # http://127.0.0.1:8765/mcp
```

Se o OpenBot roda na mesma máquina que o Herald, dá para usar STDIO: comando
`/path/to/herald/.venv/bin/herald-mcp`, ambiente `HERALD_CONFIG=/path/to/herald/config.json`.

**2. Adicione o servidor no OpenBot.** Use **Add MCP server**:

- Transport: **Streamable HTTP**
- URL: `http://127.0.0.1:8765/mcp`
- Header: `Authorization` = `Bearer <HERALD_MCP_TOKEN>`

Essa é a combinação verificada em 2026-11-29. O OpenBot mascara os valores de header guardados
para os membros do workspace.

**3. Dê as ferramentas a um agente.** Os servidores MCP são atribuídos por agente. Dê o Herald ao
agente que vai usá-lo e diga a ele quais ferramentas usar, as somente leitura primeiro:
`herald_briefing`, `herald_categories`, `herald_history_search`. Adicione `herald_follow` /
`herald_unfollow` só para um agente que possa mudar o que você acompanha. A documentação do
OpenBot não descreve uma lista de permissões por ferramenta (só a atribuição por servidor); confira a documentação da sua versão.

Depois, peça ao agente: "Use o herald_briefing para a seção de mercados do Brasil de hoje."

## Entrega diária: rotina agendada

Crie uma **Routine** para o agente acima:

- Schedule: diária, num horário depois que a execução do Herald termina, no seu fuso horário
- Instruction: "Chame o herald_briefing e me mande os cinco itens que mais importam, uma linha
  cada, com links."
- **Send answers to:** o canal ou chat onde você quer receber

Isso usa só a conexão MCP acima, então não depende em nada do webhook.

## Push: webhook

As rotinas de webhook do OpenBot aceitam assinaturas
[Standard Webhooks](https://www.standardwebhooks.com/) (`webhook-id`, `webhook-timestamp`,
`webhook-signature`), que o Herald envia com `auth.type: "standard-webhooks"`. A rotina roda assim
que o Herald publica, com o evento inteiro como entrada.

**1. Crie a rotina.** No editor do agente (ou canal) que vai agir, ponha **When to run** em
**Webhook**, opcionalmente o tipo de evento `briefing.published`, e salve. O OpenBot mostra a URL
da rotina e um segredo de assinatura (`whsec_` mais base64) **uma única vez**: copie os dois.
Segredos de versões antigas do OpenBot são base64url; gere um novo para o Herald.

Instrução, por exemplo: "Chegou um evento do Herald. Se for briefing.published, me mande os cinco
itens que mais importam, uma linha cada, com links."

**2. Aponte o Herald para a rotina.** No `.env` do Herald: `OPENBOT_WEBHOOK_URL` (a URL da rotina)
e `OPENBOT_WEBHOOK_SECRET` (o segredo `whsec_`). O OpenBot rejeita corpos acima de 64 KiB, então
limite o Herald nesse valor:

<!-- herald-config -->
```json
{
  "type": "webhook",
  "enabled": true,
  "name": "openbot",
  "languages": ["en"],
  "url": "${OPENBOT_WEBHOOK_URL}",
  "auth": { "type": "standard-webhooks", "secret": "${OPENBOT_WEBHOOK_SECRET}" },
  "events": ["briefing.published"],
  "format": "full",
  "max_body_bytes": 65536
}
```

O OpenBot exige um objeto JSON com um `type` em string, que o envelope do Herald tem; a rotina
recebe o corpo inteiro como o `data` do evento. Um briefing completo pode passar de 64 KiB. Quando
isso acontece, o Herald envia no formato `markdown` (`{id, type, title, markdown}`), cortado entre
seções e terminando com um link para o briefing completo quando `site.base_url` está definido. Se
nem o cabeçalho couber, nada é enviado e o relatório da execução avisa.

O OpenBot confere se o timestamp está a até 5 minutos do relógio dele, então mantenha os dois
relógios sincronizados (NTP). Ele responde `202` quando a rotina começa (ou quando o evento é
filtrado) e `200` para um `webhook-id` repetido, então as novas tentativas do Herald nunca rodam a
rotina duas vezes.

## Solução de problemas

| Sintoma | Causa |
|---|---|
| O OpenBot não consegue conectar ao servidor | `herald-mcp --http` não está rodando, ou a URL não termina em `/mcp` |
| 401 do Herald | falta o `Bearer ` no header, ou o token é diferente do `HERALD_MCP_TOKEN` no `.env` do Herald |
| `herald-mcp --http` sai logo ao iniciar | `HERALD_MCP_TOKEN` não definido ou com menos de 16 caracteres |
| O agente não vê as ferramentas do Herald | o servidor não está atribuído a esse agente |
| O `herald_briefing` diz que não achou briefing | o Herald ainda não rodou hoje, ou a rotina roda antes de o Herald terminar; passe a rotina para mais tarde |
| A rotina responde no idioma errado | passe `language` explicitamente: "Chame o herald_briefing com language en" |
| Relatório da execução: `webhook:openbot HTTP 401` | o segredo é diferente do da rotina, é um segredo base64url antigo (gere outro) ou os relógios estão a mais de 5 minutos de distância |
| Relatório da execução: `webhook:openbot HTTP 404` | a rotina foi apagada, trocada para Schedule, ou a URL dela mudou (ao voltar para Webhook ou ao entrar em outra conta) |
| Relatório da execução: `webhook:openbot HTTP 413` | corpo acima de 64 KiB (ponha `max_body_bytes: 65536`), ou a instrução mais o evento passam de 100.000 caracteres: encurte a instrução |
| Relatório da execução: `auth.secret must be whsec_<base64>` | o segredo não é o valor `whsec_` que o OpenBot mostrou |

## Testes sem o OpenBot

Confira o lado do MCP com o MCP Inspector antes de adicionar o servidor ao OpenBot:

```bash
npx @modelcontextprotocol/inspector
# Transport: Streamable HTTP, URL: http://127.0.0.1:8765/mcp,
# header Authorization: Bearer <HERALD_MCP_TOKEN>; then list tools and call herald_briefing
```

Para o lado do push, aponte primeiro o notifier para o `herald dev sink`. Ele confere a assinatura
Standard Webhooks com o mesmo segredo (resistente a timing attacks, ±5 minutos) e salva cada corpo:

```bash
uv run herald dev sink --port 8787 --standard-webhooks-secret "$OPENBOT_WEBHOOK_SECRET" --out herald-sink
# OPENBOT_WEBHOOK_URL=http://127.0.0.1:8787/ in .env
uv run herald --data-dir /tmp/herald-try run --hours 6
```

Confira se o corpo salvo tem menos de 64 KiB. Um corpo salvo não pode ser reenviado ao OpenBot com
`curl`: a assinatura cobre o timestamp e expira depois de cinco minutos.
