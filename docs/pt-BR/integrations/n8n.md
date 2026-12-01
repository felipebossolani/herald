# n8n

<!-- description: Conecte o Herald ao n8n: dispare um workflow com o briefing completo em JSON a cada publicação do Herald, ou dê as ferramentas MCP do Herald a um AI Agent do n8n. -->

Status: **documentada** (segue a documentação oficial; ainda não foi executada contra uma
instalação real).

Documentação oficial usada:
[nó Webhook](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/),
[problemas comuns do Webhook](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.webhook/common-issues),
[nó MCP Client Tool](https://docs.n8n.io/integrations/builtin/cluster-nodes/sub-nodes/n8n-nodes-langchain.toolmcp/),
[nó MCP Client](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-langchain.mcpclient),
[Schedule Trigger](https://docs.n8n.io/integrations/builtin/core-nodes/n8n-nodes-base.scheduletrigger/).

A receita de push funciona do mesmo jeito para qualquer consumidor genérico de webhook (Make,
Zapier, um serviço seu): um endpoint HTTPS, um token bearer ou de header e o JSON do Herald.

## O que você ganha

- **Push:** um workflow que dispara toda vez que o Herald publica, com o briefing completo em JSON
  estruturado (seções, notícias, fontes), para levar a qualquer lugar que o n8n alcance.
- **Pull:** um AI Agent do n8n que pode chamar as ferramentas MCP do Herald.

## Push: webhook

**1. Crie o gatilho.** Adicione um nó **Webhook**:

- HTTP Method: `POST`
- Path: `herald`
- Authentication: **Header Auth**, com uma credencial de nome `Authorization` e valor
  `Bearer <token>` (gere o token com `openssl rand -hex 32`)
- Respond: **Immediately**, para o Herald receber um 2xx na hora

O nó mostra uma URL de teste (que escuta por 120 segundos depois que você clica para escutar) e uma
URL de produção (`https://your-n8n.example/webhook/herald`, que passa a valer quando o workflow é
publicado).

**2. Aponte o Herald para ele.** No `.env` do Herald: `N8N_WEBHOOK_URL` (a URL de produção) e
`N8N_WEBHOOK_TOKEN` (o token sem `Bearer`).

<!-- herald-config -->
```json
{
  "type": "webhook",
  "enabled": true,
  "name": "n8n",
  "languages": ["en"],
  "url": "${N8N_WEBHOOK_URL}",
  "auth": { "type": "bearer", "token": "${N8N_WEBHOOK_TOKEN}" },
  "events": ["briefing.published", "run.failed"],
  "format": "full"
}
```

**3. Use os dados.** O nó Webhook entrega `body`, `headers`, `params` e `query`. O envelope do
Herald fica em `body`, então, nos nós seguintes:

- `{{ $json.body.type }}`: `briefing.published` ou `run.failed` (crie ramos a partir dele com um
  nó **If** ou **Switch**)
- `{{ $json.body.data.title }}`, `{{ $json.body.data.markdown }}`
- `{{ $json.body.data.sections }}`: divida com o **Split Out** para tratar cada notícia
- `{{ $json.body.id }}`: o id do evento; o Herald pode entregar o mesmo id duas vezes depois de uma
  nova tentativa, então descarte os ids que você já tratou se uma duplicata atrapalhar

Se preferir assinaturas HMAC (`"auth": {"type": "hmac", ...}`), a opção **Raw Body** do nó Webhook
e o nó **Crypto** (Hmac, SHA256, HEX, segredo na credencial do Crypto) conseguem recalcular
`"<t>." + body`; o header bearer é mais simples e basta sobre HTTPS.

## Pull: MCP

O n8n costuma rodar em outra máquina, então use streamable HTTP: rode `uv run herald-mcp --http`
atrás de um proxy reverso com TLS (veja o [índice](README.md#pontos-em-comum)).

Num workflow com **AI Agent**, adicione o **MCP Client Tool** como ferramenta:

- Endpoint: `https://herald.example.com/mcp`
- Authentication: **Bearer**, com o `HERALD_MCP_TOKEN` como token
- Tools to Include: **Selected**: `herald_briefing`, `herald_categories`,
  `herald_history_search` (adicione `herald_follow` / `herald_unfollow` só se o agente puder mudar
  o que você acompanha)

O Herald serve só streamable HTTP, não SSE. A documentação do MCP Client Tool mostra um campo de
endpoint SSE; as versões mais novas do n8n trazem uma escolha de transporte. Confira a documentação
da sua versão e escolha HTTP Streamable.

Para postar o briefing num horário fixo sem webhook, comece o workflow com um **Schedule Trigger**
marcado para depois da execução do Herald e faça o agente chamar `herald_briefing`.

## Solução de problemas

| Sintoma | Causa |
|---|---|
| Relatório da execução: `webhook:n8n HTTP 404` | o workflow não está publicado (URL de produção), ou você usou a URL de teste quando ninguém estava escutando |
| `HTTP 403` / `401` | a credencial do Header Auth não bate: o nome precisa ser `Authorization` e o valor, `Bearer <token>` |
| Relatório da execução: `HTTP 3xx` | a URL do n8n redireciona (muitas vezes de `http` para `https`); o Herald não segue redirecionamentos, então use a URL final |
| O MCP Client Tool não conecta | transporte SSE selecionado (o Herald só fala streamable HTTP), URL que não termina em `/mcp` ou bearer errado |
| As expressões vêm vazias | leia dentro de `body`: `$json.body.data...`, não `$json.data...` |

## Testes sem o n8n

```bash
uv run herald dev sink --port 8787 --token "$N8N_WEBHOOK_TOKEN" --out herald-sink
# N8N_WEBHOOK_URL=http://127.0.0.1:8787/ in .env
uv run herald --data-dir /tmp/herald-try run --hours 6
```

O sink confere o token, valida o envelope contra o schema e o salva como
`herald-sink/evt_<id>.json`. Depois, clique em "Listen for test event" no nó Webhook e reenvie:

```bash
curl -i -X POST "$N8N_TEST_URL" -H "Content-Type: application/json" \
  -H "Authorization: Bearer $N8N_WEBHOOK_TOKEN" --data-binary @herald-sink/evt_<id>.json
```
