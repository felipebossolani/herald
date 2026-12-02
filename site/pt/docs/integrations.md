# Receitas para plataformas de agentes

O Herald conversa com plataformas de agentes em duas direções:

- **Pull (MCP):** o agente se conecta ao `herald-mcp` e pede o briefing quando quiser.
- **Push (webhook):** o Herald faz POST de um evento `herald.event/v1` para a plataforma quando um
  briefing é publicado (ou uma execução falha), e a plataforma age em cima dele.

Use pull quando o agente deve responder perguntas ("o que aconteceu hoje nos mercados
brasileiros?") ou mudar o que você acompanha. Use push quando algo deve acontecer logo depois que o
Herald termina, sem polling.

| Plataforma | Pull via MCP | Push via webhook | Status |
|---|---|---|---|
| [OpenBot](openbot.md) | stdio ou streamable HTTP + bearer | rotina de webhook (Standard Webhooks, limite de 64 KiB) | MCP verificado (2026-11-29); push documentado |
| [Hermes Agent](hermes.md) | stdio ou streamable HTTP + bearer | rota de webhook (Standard Webhooks) | documentada |
| [OpenClaw](openclaw.md) | stdio ou streamable HTTP + bearer | hooks do gateway (bearer) | documentada |
| [Claude Desktop e Claude Code](claude.md) | stdio ou streamable HTTP + bearer | gatilho de API de uma rotina (Claude Code) | documentada |
| [n8n](n8n.md) | nó MCP Client Tool (HTTP + bearer) | nó Webhook (header auth) | documentada |

**verificada** quer dizer que a receita foi executada de ponta a ponta contra uma instalação real
na data indicada. **documentada** quer dizer que ela segue a documentação oficial da plataforma
(com o link em cada receita) e que todo trecho de configuração do Herald é conferido pelo
`tests/test_integration_docs.py`, mas ninguém a executou contra a plataforma ainda. Se você
executar uma, abra uma issue ou um PR para marcá-la como verificada, ou para adicionar uma
plataforma. Make, Zapier e outros consumidores genéricos de webhook seguem a receita de push do
[n8n](n8n.md): um endpoint HTTPS, um token bearer ou de header e o JSON do Herald.

## Pontos em comum

**Ferramentas MCP.** Ferramentas para bots, as somente leitura primeiro:

| Ferramenta | Muda alguma coisa? |
|---|---|
| `herald_briefing(date?, language?, category?)` | não |
| `herald_categories(language?)` | não |
| `herald_history_search(query, days?, profile?, limit?)` | não |
| `herald_follow(categories)` / `herald_unfollow(categories)` | sim: reescreve o `config.json` (a partir da próxima execução) |

Libere primeiro as somente leitura. Adicione `herald_follow` / `herald_unfollow` só para agentes
em que você confia para mudar a sua configuração. As ferramentas do pipeline (`herald_run`,
`herald_fetch`, ...) gastam créditos de IA; deixe-as fora de agentes de chat.

**Transportes.** stdio quando a plataforma roda na mesma máquina que o Herald (ela mesma inicia o
`herald-mcp`). Nos outros casos, streamable HTTP:

```bash
# HERALD_MCP_TOKEN (16+ characters) in Herald's .env
openssl rand -hex 32
uv run herald-mcp --http            # http://127.0.0.1:8765/mcp
```

Toda requisição HTTP precisa enviar `Authorization: Bearer <HERALD_MCP_TOKEN>`. Mantenha o
servidor em `127.0.0.1` e ponha um proxy reverso com TLS na frente se a plataforma rodar em outra
máquina.

**Webhook.** Um notifier `webhook` por destino, no `config.json`, em `notifiers`. Os segredos ficam
no `.env` e são referenciados como `${VAR}`. Eventos, modos de autenticação e formatos estão em
[Canais: Webhook para agentes](../channels.md#webhook-para-agentes); o lado de quem recebe está em [`../webhooks.md`](../webhooks.md).

## Testes sem a plataforma

Aponte primeiro o mesmo notifier para o `herald dev sink`. Ele confere a assinatura HMAC
(`--secret`), a assinatura Standard Webhooks (`--standard-webhooks-secret`) ou o token bearer
(`--token`), valida os envelopes contra o schema e salva cada corpo que recebe:

```bash
uv run herald dev sink --port 8787 --token "$HERALD_WEBHOOK_TOKEN" --out herald-sink
# in another shell: HERALD_WEBHOOK_URL=http://127.0.0.1:8787/ in .env, then a real run that
# delivers (not --dry-run) against a throwaway data dir, so your history is untouched:
uv run herald --data-dir /tmp/herald-try run --hours 6
```

Depois, reenvie um corpo salvo para a plataforma sem rodar o Herald de novo (com bearer ou sem
autenticação; as assinaturas HMAC e Standard Webhooks têm timestamp e expiram depois de cinco
minutos):

```bash
curl -i -X POST "$PLATFORM_WEBHOOK_URL" \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $PLATFORM_TOKEN" \
  --data-binary @herald-sink/evt_<id>.json
```

Para o lado do MCP, o `npx @modelcontextprotocol/inspector` se conecta ao `herald-mcp` (por stdio,
ou em `http://127.0.0.1:8765/mcp` com o header de bearer), lista as ferramentas e as chama.
