# OpenClaw

<!-- description: Conecte o Herald ao OpenClaw: seu agente lê o briefing por MCP em qualquer canal, e o Herald chama o /hooks/agent dele quando sai um briefing novo. -->

Status: **documentada** (segue a documentação oficial; ainda não foi executada contra uma
instalação real).

Documentação oficial usada:
[registro de MCP](https://docs.openclaw.ai/cli/mcp/registry),
[transportes de MCP](https://docs.openclaw.ai/cli/mcp/transports),
[`openclaw mcp`](https://docs.openclaw.ai/cli/mcp),
[configuração](https://docs.openclaw.ai/gateway/configuration),
[configuração de hooks](https://docs.openclaw.ai/gateway/config-hooks),
[webhooks](https://docs.openclaw.ai/automation/cron-jobs/webhooks),
[`openclaw cron`](https://docs.openclaw.ai/cli/cron).

## O que você ganha

- **Pull:** o seu agente do OpenClaw lê o briefing de hoje, uma categoria dele ou notícias
  passadas, e pode mudar o que você acompanha, em qualquer canal a que o OpenClaw estiver
  conectado.
- **Push:** quando o Herald publica um briefing, ele chama o `/hooks/agent` do OpenClaw; o agente
  resume o briefing ou o repassa para o canal que você escolher.

## Pull: MCP

Os servidores MCP ficam em `mcp.servers.<name>`, no `~/.openclaw/openclaw.json` (o
`openclaw config file` mostra o caminho em uso). O `openclaw mcp set` grava essa entrada para
você.

**Mesma máquina (stdio).** O próprio OpenClaw inicia o `herald-mcp`:

```bash
openclaw mcp set herald '{"command":"/path/to/herald/.venv/bin/herald-mcp",
  "env":{"HERALD_CONFIG":"/path/to/herald/config.json"}}'
```

**Outra máquina (streamable HTTP).** Rode `uv run herald-mcp --http` junto do Herald (veja o
[índice](README.md#pontos-em-comum)), ponha o `HERALD_MCP_TOKEN` no ambiente do OpenClaw e depois:

```bash
openclaw mcp set herald '{"url":"https://herald.example.com/mcp","transport":"streamable-http",
  "headers":{"Authorization":"Bearer ${HERALD_MCP_TOKEN}"}}'
openclaw mcp doctor herald --probe
```

Defina `"transport": "streamable-http"` explicitamente: sem ele, o OpenClaw assume `sse`. O
`openclaw mcp doctor` também avisa quando um header guarda um segredo literal em vez de `${VAR}`.

**Ferramentas a liberar.** Comece somente leitura, com o filtro por servidor:

```bash
openclaw mcp tools herald --include 'herald_briefing,herald_categories,herald_history_search'
```

Adicione `herald_follow,herald_unfollow` à lista quando o agente puder mudar o que você acompanha.
O formato JSON do filtro (`toolFilter.include` / `toolFilter.exclude`) não está detalhado na
documentação; prefira o CLI, ou confira a documentação da sua versão antes de editá-lo à mão.

Depois, peça ao agente: "Use o herald_briefing para a seção de mercados do Brasil de hoje."

## Push: webhook

**1. Ative os hooks no OpenClaw** (`openclaw.json`, JSON5):

```json5
{
  hooks: {
    enabled: true,
    token: "${OPENCLAW_HOOKS_TOKEN}",
    path: "/hooks",
    allowedAgentIds: ["main"],
  },
}
```

O token vai como `Authorization: Bearer <token>` (ou `x-openclaw-token`). Um parâmetro de query
`?token=` é rejeitado.

**2. Aponte o Herald para o `/hooks/agent`.** O `template` do Herald monta o corpo que o OpenClaw
espera: `message` é o prompt, `channel` e `to` (sempre juntos) escolhem para onde vai a resposta e
`idempotencyKey` impede que uma entrega repetida inicie uma segunda execução. No `.env` do Herald:
`OPENCLAW_HOOK_URL=http://127.0.0.1:18789/hooks/agent` e `OPENCLAW_HOOKS_TOKEN` (o mesmo valor do
OpenClaw).

<!-- herald-config -->
```json
{
  "type": "webhook",
  "enabled": true,
  "name": "openclaw",
  "languages": ["en"],
  "url": "${OPENCLAW_HOOK_URL}",
  "auth": { "type": "bearer", "token": "${OPENCLAW_HOOKS_TOKEN}" },
  "events": ["briefing.published"],
  "template": "{\"name\": \"Herald\", \"agentId\": \"main\", \"idempotencyKey\": \"herald-$date-$language\", \"message\": \"Here is today's Herald briefing ($count stories). Send me the five items that matter most, one line each, with links.\\n\\n$markdown\", \"deliver\": true, \"channel\": \"telegram\", \"to\": \"${OPENCLAW_DELIVER_TO}\"}"
}
```

Troque `telegram` pelo seu canal e defina `OPENCLAW_DELIVER_TO` com o id de chat que o OpenClaw
usa nele. O OpenClaw responde `200 {"ok": true, "runId": ...}` quando aceita a execução; isso não
quer dizer que a resposta foi entregue.

**Alternativa: um hook mapeado.** Para manter o envelope completo do Herald (`"format": "full"`) e
montar o prompt do lado do OpenClaw, adicione uma entrada em `hooks.mappings` com `match.path` (por
exemplo `herald`) e um `messageTemplate` como `{{payload.data.title}}: {{payload.data.markdown}}`,
e aponte o Herald para `/hooks/herald`. Os campos do mapeamento estão na documentação de
[configuração de hooks](https://docs.openclaw.ai/gateway/config-hooks).

**Falhas também.** Para receber um alerta quando uma execução falha, adicione um segundo notifier
com `"events": ["run.failed"]` e um template cujo `message` seja `$text`.

## Solução de problemas

| Sintoma | Causa |
|---|---|
| `openclaw mcp doctor --probe` não conecta por HTTP | falta o `transport` (o padrão é `sse`), URL errada (precisa terminar em `/mcp`) ou `herald-mcp --http` não está rodando |
| O probe recebe 401 | o `HERALD_MCP_TOKEN` não está definido no ambiente do OpenClaw, ou é diferente do do Herald |
| Relatório da execução: `webhook:openclaw HTTP 401` | o `OPENCLAW_HOOKS_TOKEN` é diferente nos dois lados |
| `HTTP 400` | `channel` sem `to` (ou o contrário), `channel: "last"` (não permitido no `/hooks/agent`) ou o `agentId` não está em `allowedAgentIds` |
| `HTTP 404` | `hooks.enabled` está false, ou o caminho não é `/hooks/agent` |
| `HTTP 413` | corpo acima de 1 MiB; use `$text` ou um prompt mais curto em vez de `$markdown` |
| `HTTP 429` / `503` | limitação de autenticação ou gateway ocupado; o Herald tenta de novo (respeitando o `Retry-After`) e o `idempotencyKey` garante uma execução só |
| Relatório da execução: `webhook url not resolved: ${OPENCLAW_HOOK_URL}` | a variável falta no `.env` do Herald; nada foi enviado |

## Testes sem o OpenClaw

1. Rode o sink com o mesmo token e aponte o `OPENCLAW_HOOK_URL` para ele:

   ```bash
   uv run herald dev sink --port 8787 --token "$OPENCLAW_HOOKS_TOKEN" --out herald-sink
   # OPENCLAW_HOOK_URL=http://127.0.0.1:8787/ in .env
   uv run herald --data-dir /tmp/herald-try run --hours 6
   ```

   O sink imprime `briefing.published evt_...: non-envelope payload` e salva o corpo que o
   OpenClaw receberia em `herald-sink/evt_<id>.json`.
2. Reenvie esse corpo ao OpenClaw com `"deliver": false` editado nele, para nada ir para um chat:

   ```bash
   curl -i http://127.0.0.1:18789/hooks/agent \
     -H "Authorization: Bearer $OPENCLAW_HOOKS_TOKEN" -H "Content-Type: application/json" \
     --data-binary @herald-sink/evt_<id>.json
   ```
