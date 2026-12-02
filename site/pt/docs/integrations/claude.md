# Claude Desktop e Claude Code

<!-- description: Use o Herald no Claude Desktop e no Claude Code: pergunte sobre o briefing de hoje por MCP e dispare uma rotina do Claude Code a cada briefing publicado. -->

Status: **documentada** (segue a documentação oficial; ainda não foi executada de ponta a ponta).

Documentação oficial usada:
[Claude Code MCP](https://code.claude.com/docs/en/mcp),
[permissões do Claude Code](https://code.claude.com/docs/en/permissions),
[rotinas do Claude Code](https://code.claude.com/docs/en/routines),
[canais do Claude Code](https://code.claude.com/docs/en/channels),
[conectar servidores locais (Claude Desktop)](https://modelcontextprotocol.io/docs/develop/connect-local-servers),
[conectores remotos personalizados](https://claude.com/docs/connectors/custom/remote-mcp),
[`mcp-remote`](https://github.com/geelen/mcp-remote).

## O que você ganha

- **Pull (nos dois):** pergunte ao Claude sobre o briefing de hoje, uma categoria dele ou notícias
  passadas, e mude o que você acompanha.
- **Push (Claude Code):** o Herald dispara uma rotina do Claude Code pelo gatilho de API dela quando
  um briefing é publicado; a rotina abre uma sessão na nuvem com o briefing na entrada. O Claude
  Desktop não tem webhook de entrada.

## Pull: MCP

### Claude Code

**Mesma máquina (stdio):**

```bash
claude mcp add --transport stdio --env HERALD_CONFIG=/path/to/herald/config.json herald -- /path/to/herald/.venv/bin/herald-mcp
```

Deixe uma opção como `--transport stdio` entre `--env` e o nome: `--env` aceita vários pares
`KEY=value` e leria o nome como mais um deles.

**Outra máquina (streamable HTTP).** Rode `uv run herald-mcp --http` junto do Herald (veja o
[índice](README.md#pontos-em-comum)) e depois:

```bash
claude mcp add --transport http herald https://herald.example.com/mcp --header "Authorization: Bearer $HERALD_MCP_TOKEN"
```

Para compartilhar o servidor com um repositório, use um `.mcp.json` na raiz dele
(`--scope project`); o Claude Code expande `${HERALD_MCP_TOKEN}` a partir do ambiente:

```json
{
  "mcpServers": {
    "herald": {
      "type": "http",
      "url": "https://herald.example.com/mcp",
      "headers": { "Authorization": "Bearer ${HERALD_MCP_TOKEN}" }
    }
  }
}
```

**Ferramentas a liberar.** Aprove de antemão as ferramentas somente leitura no
`.claude/settings.json`; o Claude Code continua perguntando antes de `herald_follow` /
`herald_unfollow`:

```json
{
  "permissions": {
    "allow": [
      "mcp__herald__herald_briefing",
      "mcp__herald__herald_categories",
      "mcp__herald__herald_history_search"
    ]
  }
}
```

### Claude Desktop

Edite o `claude_desktop_config.json` (macOS: `~/Library/Application Support/Claude/`, Windows:
`%APPDATA%\Claude\`) e reinicie o Desktop por completo.

**Mesma máquina (stdio):**

```json
{
  "mcpServers": {
    "herald": {
      "command": "/path/to/herald/.venv/bin/herald-mcp",
      "env": { "HERALD_CONFIG": "/path/to/herald/config.json" }
    }
  }
}
```

**Outra máquina.** Um conector personalizado (Settings > Connectors) precisa de uma URL HTTPS
pública, e os headers fixos de requisição ali são um beta que nem toda organização tem. O caminho
portável é a ponte `mcp-remote`, que o Desktop roda por stdio e que adiciona o header de bearer:

```json
{
  "mcpServers": {
    "herald": {
      "command": "npx",
      "args": ["mcp-remote", "https://herald.example.com/mcp", "--header", "Authorization:${HERALD_AUTH}"],
      "env": { "HERALD_AUTH": "Bearer <HERALD_MCP_TOKEN>" }
    }
  }
}
```

(Escrever o header sem espaço depois do `:` e deixar o `Bearer ...` na variável evita um bug de
escape de argumentos no Windows.) O Desktop pergunta antes de cada chamada de ferramenta; não há
lista de ferramentas liberadas no arquivo.

## Push: webhook (rotina do Claude Code)

**1. Crie a rotina** na web (veja [rotinas](https://code.claude.com/docs/en/routines)), com um
prompt que mande agir sobre a entrada, por exemplo: "A entrada é o briefing de hoje do Herald.
Escolha os cinco itens que mais importam para mim, uma linha cada, com links." Adicione um
**API trigger**: ele mostra a URL da rotina
(`https://api.anthropic.com/v1/claude_code/routines/trig_.../fire`) e um token, uma única vez. O
token vale só para essa rotina; não é o seu login do Claude.

**2. Aponte o Herald para ela.** O gatilho recebe `{"text": ...}` com autenticação bearer e dois
headers da Anthropic. No `.env` do Herald: `CLAUDE_ROUTINE_URL` (a URL `/fire`) e
`CLAUDE_ROUTINE_TOKEN`.

<!-- herald-config -->
```json
{
  "type": "webhook",
  "enabled": true,
  "name": "claude-routine",
  "languages": ["en"],
  "url": "${CLAUDE_ROUTINE_URL}",
  "auth": { "type": "bearer", "token": "${CLAUDE_ROUTINE_TOKEN}" },
  "headers": {
    "anthropic-beta": "experimental-cc-routine-2026-04-01",
    "anthropic-version": "2023-06-01"
  },
  "events": ["briefing.published"],
  "template": "{\"text\": \"$title ($count stories)\\n\\n$markdown\"}"
}
```

O valor do header beta vem da documentação de rotinas na época em que este guia foi escrito; se o
gatilho começar a responder 400, confira o valor atual na documentação. Cada entrega abre uma nova
sessão na nuvem, e o Herald repete em 5xx e 429, então uma entrega repetida pode abrir uma segunda
sessão.

**Alternativa: channels.** Os channels do Claude Code (uma research preview) empurram eventos para
uma sessão interativa aberta por meio de um servidor MCP local; a documentação traz um exemplo de
receptor de webhook. Só funciona enquanto essa sessão estiver aberta, então uma rotina combina
melhor com um briefing diário.

## Solução de problemas

| Sintoma | Causa |
|---|---|
| `claude mcp list` mostra o herald como failed | caminho errado para o `herald-mcp`, ou (HTTP) o servidor não está rodando ou a URL não termina em `/mcp` |
| 401 do `herald-mcp --http` | o bearer é diferente do `HERALD_MCP_TOKEN` do Herald; no `.mcp.json`, use um nome de variável seu, porque o Claude Code apaga algumas variáveis de credencial (como `ANTHROPIC_API_KEY`) nos headers remotos |
| O Desktop não mostra as ferramentas do Herald | a configuração foi editada, mas o Desktop não foi reiniciado por completo, ou o JSON do arquivo é inválido |
| Relatório da execução: `webhook:claude-routine HTTP 401` | token da rotina errado ou regenerado |
| A rotina ignora o briefing | a entrada chega marcada como não confiável; o prompt da rotina precisa mandar agir sobre ela |

## Testes sem o Claude

```bash
uv run herald dev sink --port 8787 --token "$CLAUDE_ROUTINE_TOKEN" --out herald-sink
# CLAUDE_ROUTINE_URL=http://127.0.0.1:8787/ in .env
uv run herald --data-dir /tmp/herald-try run --hours 6
```

O sink confere o token bearer e salva o corpo `{"text": ...}` como `herald-sink/evt_<id>.json`.
Quando estiver satisfeito, reenvie esse corpo para a rotina:

```bash
curl -i -X POST "$CLAUDE_ROUTINE_FIRE_URL" \
  -H "Authorization: Bearer $CLAUDE_ROUTINE_TOKEN" \
  -H "anthropic-beta: experimental-cc-routine-2026-04-01" -H "anthropic-version: 2023-06-01" \
  -H "Content-Type: application/json" --data-binary @herald-sink/evt_<id>.json
```
