# Desenvolvimento

Como rodar os testes e o teste ponta a ponta local, e como estender o Herald. As regras de
contribuição estão no [`CONTRIBUTING.md`](../../CONTRIBUTING.md); os passos para lançar uma versão
estão em [`docs/release-checklist.md`](release-checklist.md).

## Testes

Os testes rodam num contêiner isolado, sem acesso à rede. Eles usam apenas fixtures gravadas:

```bash
docker build --target test -t herald:test .
docker run --rm --network none herald:test            # ruff check + ruff format --check + pytest
```

Localmente, as mesmas verificações são:

```bash
uv sync
uv run pytest -q
uv run ruff check src tests && uv run ruff format src tests
```

## Varredura de segredos

Nenhum literal com cara de chave entra num commit, nem mesmo um falso. Os testes tiram os segredos
da fixture `fake_secrets` em `tests/conftest.py`, gerados em tempo de execução; a única exceção são
os vetores de teste públicos do Standard Webhooks em
`tests/fixtures/vectors/standard-webhooks.json`, liberados pelo valor exato no `.gitleaks.toml`.
Três camadas fazem essa verificação:

- `tests/test_secret_scan.py` aplica as regras `herald-*` do `.gitleaks.toml` a `tests/`,
  `docs/`, `scripts/`, `site/`, aos READMEs e ao `config.example.json`, então o gate do Docker
  falha num vazamento mesmo sem o gitleaks instalado.
- O job `secrets` em `.github/workflows/ci.yml` roda um gitleaks com versão fixada e checksum
  verificado (as regras padrão mais as nossas) sobre os commits que um push ou pull request
  adiciona e sobre a árvore. Ele não varre o histórico inteiro, que guarda três falsos positivos já
  resolvidos.
- `.pre-commit-config.yaml` roda o gitleaks nas mudanças em stage antes de um commit e nos commits
  que vão sair antes de um push:

```bash
uv tool install pre-commit
pre-commit install --hook-type pre-commit --hook-type pre-push
docker run --rm -v "$PWD:/repo" -w /repo zricethezav/gitleaks:v8.28.0 dir . --config .gitleaks.toml --redact -v
```

As convenções e como triar um falso positivo estão no
[`CONTRIBUTING.md`](../../CONTRIBUTING.md#secrets-in-tests).

## Testes ponta a ponta (locais)

`scripts/e2e-local.sh <channel|all>` sobe substitutos locais a partir do
`docker-compose.e2e.yml` (Mailpit, um homeserver Matrix Conduit, um servidor ntfy auto-hospedado e
o `herald dev sink` com credenciais HMAC, Standard Webhooks e bearer). Para cada canal
(`email`, `matrix`, `ntfy`, `webhook-hmac`, `webhook-standard-webhooks`, `webhook-bearer`), ele
roda `herald notify send --sample`, mais `--alert` quando o canal manda alertas, com só aquele
notifier ligado, confere a entrega pela API do substituto e imprime PASS ou FAIL. O email vai para
um assinante por idioma de saída; os webhooks também provam que o sink recusa uma credencial
errada. Ele precisa de Docker, `curl` e `openssl`, escuta só em 127.0.0.1, limpa tudo ao terminar
e nunca roda no CI.

Os serviços que não têm um substituto auto-hospedável são cobertos na suíte de testes:
`tests/test_connector_contracts.py` roda `herald notify preview` para cada um deles com um briefing
longo em todos os idiomas de saída e confere cada requisição contra o contrato do serviço em `tests/contracts/`
e os limites de tamanho dele. O que cada conector tem, e as verificações ao vivo que precisam de
contas reais, estão em [`docs/release-checklist.md`](release-checklist.md).

## O site da documentação

https://herald.day/docs/ publica os guias de `docs/`, e https://herald.day/pt/docs/, a tradução
deles para o português do Brasil, em `docs/pt-BR/` (com os mesmos nomes de arquivo). O Markdown
continua sendo a fonte da verdade; `scripts/build_docs.py` renderiza cada `docs/**/*.md` em
`site/docs/<slug>/index.html` (`docs/integrations/README.md` vira `/docs/integrations/`) e cada
`docs/pt-BR/**/*.md` em `site/pt/docs/<slug>/index.html`, com o cabeçalho, o rodapé e o
`style.css` do site, além de um índice `/docs/` por idioma e das entradas da documentação no
`site/sitemap.xml`:

```bash
uv run python scripts/build_docs.py    # after any change under docs/; commit site/ with it
```

- **Renderizador:** markdown-it-py (CommonMark mais tabelas), no grupo de dependências `docs`,
  então ele nunca é instalado na imagem de runtime. HTML bruto no Markdown passa direto.
- **Navegação:** a lista `NAV` no script define os grupos da barra lateral, os rótulos e a ordem
  de anterior/próximo. Um guia novo precisa entrar ali, senão o build para e avisa. Os rótulos
  em português e o texto fixo das páginas ficam na entrada de idioma `PT` do script.
- **Tradução:** quem muda um guia atualiza a cópia em `docs/pt-BR/` no mesmo commit. A tradução
  mantém os títulos (mesmos níveis, mesma ordem) e cada bloco de código byte a byte; os links
  entre guias continuam relativos e usam as âncoras dos títulos em português, os links que saem
  de `docs/` ganham mais um `../`, e o README é o `README.pt-BR.md`.
  `tests/test_docs_translation.py` falha quando um guia não tem tradução ou quando o par se
  distancia. O relatório de fontes, que é gerado, fica só em inglês: a barra lateral em
  português aponta para a página em inglês, marcada "(em inglês)", como faria com qualquer guia
  ainda sem tradução.
- **Links:** `configuration.md#x` vira `/docs/configuration/#x` (`/pt/docs/configuration/#x` a
  partir de `docs/pt-BR/`); links para outros arquivos do repositório vão para o GitHub; as imagens da marca usam os assets publicados em `/brand/`; as
  outras imagens em `docs/` são copiadas para junto das páginas. Um link relativo quebrado para o
  build. Os ids dos títulos seguem os slugs do GitHub, então o mesmo `#fragment` funciona nos dois.
- **Metadados:** o título é o cabeçalho `#` do guia, e a descrição, os parágrafos iniciais
  (encurtados para 155 caracteres), ou um comentário `<!-- description: ... -->` quando eles não
  resumem o guia (as receitas de integração abrem com uma linha de status). Cada página tem URL
  canônica, alternativas hreflang entre o guia e a tradução, tags Open Graph e Twitter apontando
  para o card da documentação no idioma dela (`site/og/en/docs.png` ou `site/og/pt/docs.png`,
  gerados pelo `scripts/og-cards.sh` a partir de cada índice `/docs/`) e JSON-LD BreadcrumbList.
- **Nenhum JavaScript no cliente** além do `copy.js` nas páginas com blocos de código. Em telas
  pequenas, a lista de guias é um menu `<details>`.

As páginas vão para o repositório num commit, então o workflow do Pages as publica sem mudanças e
o IndexNow vê quais mudaram. `tests/test_docs_site.py` as reconstrói num diretório temporário e
falha quando a saída commitada está desatualizada; ele também confere a navegação, cada link e
âncora, e os metadados.

O briefing de exemplo em https://herald.day/sample/ e https://herald.day/pt/sample/ é uma execução
real de um dia fixo, com o HTML versionado em `site/sample/` e `site/pt/sample/`. Nenhum script o
gera de novo, e as notícias nunca são reescritas.

## Como estender o Herald

**Novo tipo de fonte:** crie uma subclasse de `herald.sources.base.Source`, defina `type`,
implemente `async fetch(since) -> list[Item]`, decore-a com `@register` e adicione um teste
baseado em fixtures.

**Novo notifier:** crie uma subclasse de `herald.notify.Notifier` e implemente
`async send(briefing)`.

**Novo provedor de IA:** implemente `complete()` (veja `herald.ai.base.LLM`) e registre-o em
`make_llm`.

## Lançamento de versão

Fazer push de uma tag de versão (`v1.0.0`, `v1.1.0-beta`, ...) roda o
`.github/workflows/release.yml`: primeiro os testes isolados, depois a publicação da imagem de
runtime em `ghcr.io/felipebossolani/herald:<version>`, mais `:beta` para uma tag `-beta` e
`:latest` para uma versão estável. Antes de criar a tag, percorra o
[`docs/release-checklist.md`](release-checklist.md) e adicione a versão ao
[`CHANGELOG.md`](../../CHANGELOG.md).
