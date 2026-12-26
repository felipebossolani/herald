# Provedores de IA

O Herald usa um modelo para dar nota às notícias candidatas e outro para escrever as entradas.
Cada um deles pode usar uma chave de API, um modelo local, sua assinatura do Claude ou do ChatGPT,
ou modelo nenhum.

Defina `HERALD_AI_PROVIDER` no `.env`. No `config.example.json`, ele vale para as duas etapas. Os
modelos vêm de `HERALD_SCORING_MODEL` e `HERALD_ENRICH_MODEL`; deixe-os vazios para usar o padrão do
provedor. Se um bloco de provedor não tiver `api_key`, o Herald lê a variável de ambiente do provedor.

| `HERALD_AI_PROVIDER` | Autenticação | Modelos padrão (nota / redação) | Observações |
|---|---|---|---|
| `anthropic` | `ANTHROPIC_API_KEY` | `claude-haiku-5-5` / `claude-opus-5-5` | System prompt em cache entre os lotes; `effort` define a profundidade do raciocínio |
| `openai` | `OPENAI_API_KEY` | definir explicitamente | Chat Completions; `base_url` para qualquer servidor compatível |
| `openrouter` | `OPENROUTER_API_KEY` | definir explicitamente (do catálogo da OpenRouter) | Uma chave, vários fornecedores |
| `opencode` | `OPENCODE_API_KEY` | definir explicitamente (da lista de modelos do plano Go) | Assinatura OpenCode Go; para o Zen, defina `base_url` como `https://opencode.ai/zen/v1` |
| `gemini` | `GEMINI_API_KEY` | definir explicitamente | `google-genai` |
| `ollama` | nenhuma | definir explicitamente | Modelos locais (`http://localhost:11434/v1`) |
| `claude-code` | seu login no `claude` | `haiku` / `opus` | Usa sua assinatura do Claude pelo CLI instalado |
| `codex` | seu login no `codex` | padrão da conta | Usa sua assinatura do ChatGPT pelo CLI instalado |
| `none` | | | Sem LLM: as notícias são ordenadas pelo pré-filtro e mantêm o título e o lide do feed, sem tradução e cortados numa palavra, em todos os idiomas do briefing; uma cujo feed não traz resumo fica só com o título. Só os títulos das seções seguem o idioma do briefing: um briefing em português traz notícias em inglês e em outras línguas, e um em inglês traz texto em português sob títulos em inglês. De graça, para uma primeira olhada ou um teste |

Nota e redação podem usar provedores diferentes: edite `ai.scoring` e `ai.enrichment` no
`config.json`.

## Escolhendo os ids dos modelos

`anthropic`, `claude-code` e `codex` funcionam com os modelos vazios (os padrões acima). `openai`,
`openrouter`, `opencode`, `gemini` e `ollama` não têm padrão no Herald, porque os catálogos mudam e
variam de conta para conta: escolha dois ids na lista do próprio provedor e copie-os exatamente.

- `HERALD_SCORING_MODEL`: um modelo pequeno e barato. Ele lê todas as notícias candidatas, em
  lotes.
- `HERALD_ENRICH_MODEL`: um modelo forte. Ele escreve as entradas escolhidas, em todos os idiomas
  do briefing.

| Provedor | Onde estão os ids |
|---|---|
| `openai` | https://platform.openai.com/docs/models, ou `GET /v1/models` com a chave |
| `openrouter` | https://openrouter.ai/models (os ids têm a forma `fornecedor/modelo`) |
| `opencode` | a lista de modelos do seu plano OpenCode (Go, ou Zen com o `base_url` dele) |
| `gemini` | https://ai.google.dev/gemini-api/docs/models |
| `ollama` | `ollama list` na máquina que roda o Ollama (baixe os modelos antes) |

Um id errado faz falhar a primeira chamada de IA da execução, e o relatório da execução diz o
provedor e o erro. A primeira execução com a chave mostra quanto o par custa na linha `total` do
relatório.

## Usando uma assinatura do Claude ou do ChatGPT (`claude-code`, `codex`)

O Herald roda, como subprocesso, o CLI original, sem modificações, que você instalou e em que fez
login, e lê a saída JSON dele. Ele nunca lê nem guarda as credenciais do CLI.

- Cada chamada começa num diretório temporário vazio, com todas as ferramentas desligadas: sem
  shell, arquivos, web, servidores MCP, plugins ou hooks. Texto vindo de um feed não consegue fazer
  o agente executar nada.
- O uso conta nos limites do seu plano. O relatório de custo mostra `$0.0000`.
- O `claude-code` remove as variáveis `ANTHROPIC_*` do processo filho, então a assinatura é usada
  mesmo que o `.env` também tenha uma chave de API.
- O Herald precisa rodar **na máquina onde o CLI está logado**, então o GitHub Actions não funciona
  com esses provedores. Eles também não funcionam dentro da imagem Docker, que não tem CLI logado:
  com esses provedores, rode o Herald no host (cron).
- **Execuções sem supervisão:** o login pelo navegador expira depois de um tempo. Para um job
  diário, rode `claude setup-token` uma vez num terminal, guarde o token num arquivo que só você
  pode ler, exporte-o como `CLAUDE_CODE_OAUTH_TOKEN` no script do cron e defina
  `"use_oauth_token_env": true` em `ai.scoring` e em `ai.enrichment`. Aí o Herald deixa o CLI ler
  essa variável; ele mesmo nunca lê nem guarda o valor. Sem a flag, a variável é removida como as
  outras.
- Isto é para uso pessoal. Os termos da Anthropic reservam os logins de assinatura para uso
  individual, então um briefing que você envia para outras pessoas deve usar uma chave de API.
