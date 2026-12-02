# Hermes Agent (Nous Research)

<!-- description: Conecte o Herald ao Hermes Agent: leia o briefing por MCP em qualquer chat, receba-o num horário fixo ou envie cada briefing novo para uma rota de webhook do Hermes. -->

Status: **documentada** (segue a documentação oficial; ainda não foi executada contra uma
instalação real).

Documentação oficial usada:
[MCP](https://hermes-agent.nousresearch.com/docs/user-guide/features/mcp),
[referência de configuração do MCP](https://github.com/NousResearch/hermes-agent/blob/main/website/docs/reference/mcp-config-reference.md),
[webhooks](https://hermes-agent.nousresearch.com/docs/user-guide/messaging/webhooks),
[cron](https://hermes-agent.nousresearch.com/docs/user-guide/features/cron).

## O que você ganha

- **Pull:** o Hermes lê o briefing de hoje, uma categoria dele ou notícias passadas, e pode mudar o
  que você acompanha, em qualquer chat a que estiver conectado.
- **Pull agendado:** um job de cron do Hermes pede o briefing num horário fixo e o entrega no
  Telegram, no Discord ou em outro canal.
- **Push:** quando o Herald publica, ele faz POST para uma rota de webhook do Hermes; o Hermes
  transforma o evento num prompt e entrega a resposta.

## Pull: MCP

Os servidores ficam em `mcp_servers`, no `~/.hermes/config.yaml`. Recarregue com `/reload mcp` (um
gateway em execução também pega as mudanças no arquivo em cerca de um minuto).

**Mesma máquina (stdio):**

```yaml
mcp_servers:
  herald:
    command: "/path/to/herald/.venv/bin/herald-mcp"
    env:
      HERALD_CONFIG: "/path/to/herald/config.json"
    tools:
      include: [herald_briefing, herald_categories, herald_history_search]
```

**Outra máquina (streamable HTTP).** Rode `uv run herald-mcp --http` junto do Herald (veja o
[índice](README.md#pontos-em-comum)) e ponha o `HERALD_MCP_TOKEN` no `~/.hermes/.env`. Um servidor
com `url` usa streamable HTTP por padrão:

```yaml
mcp_servers:
  herald:
    url: "https://herald.example.com/mcp"
    headers:
      Authorization: "Bearer ${HERALD_MCP_TOKEN}"
    tools:
      include: [herald_briefing, herald_categories, herald_history_search]
```

Se o `HERALD_MCP_TOKEN` não estiver definido, o Hermes se recusa a conectar e diz o nome da
variável.

**Ferramentas a liberar.** O `tools.include` acima deixa tudo somente leitura. Adicione
`herald_follow` e `herald_unfollow` quando o Hermes puder mudar o que você acompanha.

**Entrega diária sem webhook.** Agende um job que chama a ferramenta depois que a execução do
Herald terminar:

```bash
hermes cron create "30 7 * * *" "Call herald_briefing and send me the five items that matter most, one line each, with links." --name "Herald" --timezone "America/Sao_Paulo"
```

Os destinos de entrega incluem `origin`, `telegram`, `telegram:<chat_id>` e `discord:#channel`; a
flag exata do CLI para o destino muda de versão para versão, então confira a documentação de cron
da sua. Os jobs só disparam enquanto o gateway está rodando.

## Push: webhook

O Herald assina com [Standard Webhooks](https://www.standardwebhooks.com/) (`webhook-id`,
`webhook-timestamp`, `webhook-signature`), um dos esquemas que o Hermes confere.

**1. Crie um segredo de assinatura.** Segredos do Standard Webhooks são `whsec_` mais base64. O
Hermes decodifica o base64 de um segredo `whsec_` e o Herald faz o mesmo, então os dois lados usam
a mesma chave:

```bash
echo "whsec_$(openssl rand -base64 32)"
```

**2. Ative o adaptador de webhook** no `~/.hermes/.env`, com esse valor como segredo:

```bash
WEBHOOK_ENABLED=true
WEBHOOK_PORT=8644
WEBHOOK_SECRET=<the whsec_... value from step 1>
```

**3. Adicione uma rota** para o Herald no `~/.hermes/config.yaml`. A URL da rota é
`http://HOST:8644/webhooks/herald`. `prompt` é um template sobre o corpo JSON (`{data.title}` lê
`data.title` do envelope do Herald), `deliver` escolhe para onde vai a resposta e
`signature: generic` restringe a rota a requisições assinadas (HMAC genérico ou Standard Webhooks),
então um token fixo é rejeitado:

```yaml
platforms:
  webhook:
    enabled: true
    extra:
      routes:
        herald:
          signature: "generic"
          prompt: "Herald published {data.title} ({data.story_count} stories). Pick the five items that matter most for me, one line each, with links:\n\n{data.markdown}"
          deliver: "telegram"
```

A rota usa o `WEBHOOK_SECRET` como segredo. O Hermes se recusa a iniciar uma rota sem segredo; um
`secret:` no nível da rota tem precedência.

**4. Aponte o Herald para a rota.** No `.env` do Herald:
`HERMES_WEBHOOK_URL=http://127.0.0.1:8644/webhooks/herald` e `HERMES_WEBHOOK_SECRET` (o mesmo
valor `whsec_` do `WEBHOOK_SECRET`). O Hermes rejeita corpos acima de 1 MB, então limite o Herald
nesse valor também:

<!-- herald-config -->
```json
{
  "type": "webhook",
  "enabled": true,
  "name": "hermes",
  "languages": ["en"],
  "url": "${HERMES_WEBHOOK_URL}",
  "auth": { "type": "standard-webhooks", "secret": "${HERMES_WEBHOOK_SECRET}" },
  "events": ["briefing.published"],
  "format": "full",
  "max_body_bytes": 1048576
}
```

Um briefing raramente chega perto de 1 MB. Se chegar, o Herald envia no formato `markdown`
(`{id, type, title, markdown}`, cortado entre seções), então os campos `{data.*}` ficam de fora do
prompt nessa entrega; o texto está em `{markdown}`.

O Hermes confere se o timestamp está dentro de ±5 minutos, então mantenha os dois relógios
sincronizados (NTP).

## Solução de problemas

| Sintoma | Causa |
|---|---|
| `/reload mcp` mostra um erro de conexão | `herald-mcp --http` não está rodando, a URL não termina em `/mcp` ou falta o `HERALD_MCP_TOKEN` no `~/.hermes/.env` |
| As ferramentas do Herald não aparecem no chat | um nome em `tools.include` está escrito errado, então nada bate |
| Relatório da execução: `webhook:hermes HTTP 404` | o Hermes responde 404 tanto para rota desconhecida quanto para assinatura inválida: confira o nome da rota, se os dois segredos são o mesmo valor `whsec_` e os dois relógios |
| `HTTP 413` | corpo acima do `max_body_bytes` do Hermes (1 MB por padrão); ponha o mesmo valor no `max_body_bytes` do Herald |
| `HTTP 429` | mais de 30 requisições por minuto na rota; o Herald tenta de novo com backoff |
| O agente responde, mas nada chega | o `deliver` é `log` por padrão; aponte-o para o seu canal |
| O prompt sai cortado | limite o prompt aos campos de que você precisa; `{__raw__}` (o corpo inteiro) é cortado em 4000 caracteres |

O agente do webhook recebe só um pequeno conjunto padrão de ferramentas (busca na web, extração,
visão, pedido de esclarecimento), não as ferramentas MCP do Herald; o briefing já vem no payload.

## Testes sem o Hermes

O sink confere assinaturas Standard Webhooks com o mesmo segredo:

```bash
uv run herald dev sink --port 8787 --standard-webhooks-secret "$HERMES_WEBHOOK_SECRET" --out herald-sink
# HERMES_WEBHOOK_URL=http://127.0.0.1:8787/ in .env
uv run herald --data-dir /tmp/herald-try run --hours 6
```

Ele verifica a assinatura (resistente a timing attacks, ±5 minutos), valida o envelope e o salva
como `herald-sink/evt_<id>.json`. Um corpo salvo não pode ser reenviado ao Hermes com `curl`: a
assinatura cobre o timestamp e expira depois de cinco minutos. Em vez disso, aponte o Herald para o
Hermes e rode de novo.
