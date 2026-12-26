# Herald — Arquitetura

O Herald monta um briefing matinal curado por IA a partir de centenas de fontes: o Brasil
primeiro, com cobertura completa dos EUA e do mundo. Ele roda uma vez por dia (cron, Docker ou
GitHub Actions), escreve um briefing em Markdown em pt-BR e em inglês (ou em qualquer um dos
`output.languages`: pt-BR, en, es, fr, it, de, nl, pl, tr, id, ja, ko) e o entrega por
notificadores plugáveis.

Objetivos de design, em ordem:

1. **O custo cresce com as notícias, não com os itens.** A maior parte do trabalho é feita sem
   LLM. Só algumas centenas de candidatos chegam a um modelo barato, e só as ~30 notícias finais
   chegam a um modelo forte.
2. **O menor design que funciona.** Funções simples sobre uma lista de itens, um protocolo por
   ponto de extensão (fonte, provedor de IA, notificador, calendário), nenhum framework.
3. **Inspecionável.** Cada etapa é uma função quase pura, cuja saída pode ser guardada,
   reexecutada e exposta pelo MCP.
4. **Honesto com as fontes.** Nada de contornar paywall, robots.txt respeitado, limite de acesso
   por host, User-Agent descritivo.

---

## 1. Pipeline

```
           sources/*.yaml + config.json
                        │
   ┌────────────────────▼─────────────────────┐
   │ 1. fetch      plugins → Item[]           │  network, no LLM
   │ 2. normalize  canonical URL, lang, wire  │
   │ 3. seen       drop items already shown   │  SQLite history
   │ 4. prefilter  rules + embeddings + caps  │  no LLM
   │ 5. cluster    same story → one Story     │  embeddings / lexical
   │ 6. score      batched LLM, per profile   │  cheap model
   │ 7. select     thresholds + caps          │
   │ 8. enrich     headline/summary/why, x2   │  strong model, 1 call/story
   │ 9. render     Markdown pt-BR + en        │  + upcoming calendar
   │10. deliver    notifiers, static site     │
   │11. record     history + run report       │
   └──────────────────────────────────────────┘
```

O agrupamento roda **antes** da nota do LLM, para que uma notícia coberta por doze veículos
receba nota uma vez só. A fusão de texto de agência (syndication) faz parte do agrupamento.

Cada etapa tem a assinatura `stage(ctx: RunContext, items) -> items` e acrescenta seus
contadores em `ctx.stats`. O `RunContext` carrega a configuração, os perfis, o cliente HTTP, os
clientes de IA, o store e a janela de tempo. `pipeline.run()` é uma sequência direta de
chamadas; não existe motor de DAG. Cada etapa registra no log o início e o fim, com contagens e
duração, e as longas (fetch, embeddings, scoring, enrichment) registram o progresso pelo menos a
cada 30 s (`progress.py`), então uma execução nunca fica muito tempo em silêncio.

### 1.1 Janela de tempo

- `since = now - hours`, padrão `24`; o `--hours` da CLI tem precedência sobre a configuração.
- Todos os timestamps são gravados em UTC; a renderização e a lógica de "dia útil" usam
  `America/Sao_Paulo`.
- `schedule.skip_non_business_days`, opcional: encerra cedo (status `skipped`) em feriados da
  B3/ANBIMA e nos fins de semana. O calendário de feriados vem do calendário financeiro da B3 no
  pacote `holidays`, quando disponível; senão, de uma lista estática que acompanha o código.
  Verificado: `holidays.financial_holidays("BVMF")` cobre a B3.
- `herald run --scheduled` (`schedule.py`, chamado por uma entrada do cron a cada 15 minutos)
  agrupa as categorias ligadas por horário de início (`schedule.time`, ou o horário próprio da
  categoria em `schedule.categories`): cada horário é uma edição, um `run()` com `only_profiles`,
  então a busca pula as fontes que não a alimentam. Um horário fica aberto por 3 horas a partir
  do início e roda as categorias dele que ainda não rodaram no dia: a tabela `state` guarda, por
  categoria (e para os calendários), o dia em que ela rodou pela última vez, então mudar um
  horário nunca roda uma categoria duas vezes. Elas contam como feitas quando a execução dá certo;
  uma execução que falha ganha uma nova tentativa numa chamada seguinte, e depois elas contam como
  feitas. Um arquivo de lock na pasta de dados garante uma execução agendada por vez. A edição padrão leva
  os calendários (a edição mais cedo, quando nenhuma categoria usa o horário padrão). O histórico
  de URLs e embeddings publicados mantém uma notícia de uma edição fora da seguinte.

### 1.2 Coleta

- Todos os plugins de fonte compartilham um `httpx.AsyncClient`, envolvido pelo `herald.http.Fetcher`:
  - User-Agent descritivo: `Herald/<version> (+https://github.com/felipebossolani/herald)`;
  - conferência do robots.txt por host (em cache durante a execução, `urllib.robotparser`);
  - concorrência 2 por host e intervalo mínimo entre requisições (padrão 1 s, configurável);
  - no máximo `rate_limit.max_concurrency` fontes (padrão 64) coletadas ao mesmo tempo. O pool
    de conexões tem o mesmo tamanho, então nenhuma requisição fica esperando nele. O timeout de
    uma fonte só começa a contar quando ela ganha uma vaga;
  - novas tentativas com backoff e jitter em 429/5xx, respeitando o `Retry-After`.
- Calendários e notificadores usam um segundo `Fetcher` (`ctx.http`), com cliente e pool
  próprios. Uma coleta pesada não consegue sufocar a seção Agenda nem a entrega.
- Fontes cujo robots.txt ou servidor recusa acesso automatizado ficam marcadas como `blocked` no
  catálogo e são puladas. APIs oficiais (Reddit OAuth, SEC, FRED) são usadas pelos endpoints
  autorizados, com a identificação que cada uma exige.
- A falha de uma fonte nunca derruba a execução; ela fica registrada no relatório de coleta.
  Fontes sem credenciais configuradas aparecem como `skipped`. A execução só falha quando *todas*
  as fontes tentadas falham.
- Extração de texto completo (`trafilatura`) só para fontes sem paywall e só para os itens que
  passam pelo pré-filtro (sob demanda). Fontes com paywall ficam com manchete + lide + metadados
  do feed, nada mais.

### 1.3 Normalização

- URL canônica: host em minúsculas, sem parâmetros de rastreamento (`utm_*`, `gclid`,
  `fbclid`, `xtor`, `cmpid`, ...), sem variantes AMP, com os redirecionamentos do Google News
  resolvidos e sem fragmentos.
- O `id = sha1(canonical_url)` do item; duplicatas exatas são fundidas aqui.
- O idioma vem do padrão da fonte e é substituído pelo campo `language` do feed, quando houver.
- A detecção de agência (veja §5.2) preenche `item.wire`.

### 1.4 Descarte do já publicado

Descarta os itens cuja URL canônica já saiu num briefing nos últimos
`history.repeat_window_days` (padrão 3). A supressão de *notícias* quase duplicadas (mesmo
evento, URL nova) acontece depois do agrupamento, comparando o centroide do grupo com as
notícias publicadas recentemente (§1.6).

### 1.5 Pré-filtro (sem LLM)

Objetivo: reduzir ~3–5 mil itens brutos a algumas centenas de candidatos.

Para cada item, em ordem:

1. **Recência**: fora da janela → descarta. Uma URL cujo caminho traz uma data (`/2023/06/16/`)
   mais de 2 dias anterior à data do feed vale pela data da URL, porque feeds redatam páginas
   atualizadas ou reaproveitadas (o Valor redata todo dia o link de um ao vivo de 2023). Enquetes
   e quizzes para o leitor → descarta: um título que abre pedindo a opinião do leitor e termina em
   "?" (`Para você, …?`, `In your opinion, …?`, `Selon vous, …?`, `Was meinen Sie …?` e
   equivalentes em espanhol e italiano), um título `Quiz:` ou um caminho `/quiz/`. Palavras como
   "poll", "Umfrage" ou "sondage" não contam, porque também abrem reportagens sobre pesquisas de
   opinião.
2. **Roteamento** → perfis candidatos (§3.2).
3. **Regras fixas** por perfil (do front matter do perfil):
   - palavras-chave/regex de `exclude` → descarta para aquele perfil;
   - palavras-chave de `require_any` (opcional) → precisa casar com pelo menos uma.
4. **Reforço da watchlist**: o item cita um ticker, empresa, pessoa ou palavra-chave da
   watchlist → `must_keep = true` (pula os passos 5–6, mas ainda recebe nota do LLM).
5. **Nota de relevância** `r ∈ [0,1]` por perfil candidato:
   `r = w_emb · cos(item, profile) + w_kw · keyword_hits + w_tier · tier_bonus`,
   em que `cos` é a similaridade de embedding entre o item (título + lide) e a descrição do
   perfil. Itens abaixo de `prefilter.min_relevance` (por perfil) caem. As listas de
   palavras-chave são escritas em poucos idiomas, declarados por perfil em
   `keyword_languages` (padrão `[en, pt]`; os perfis da América Latina acrescentam `es`).
   Para um item em qualquer outro idioma, não casar palavra-chave não prova nada: com
   embeddings, o termo de palavras-chave vira `max(keyword_hits, cos)`, então uma notícia em
   alemão ou polonês é ranqueada pelo sentido, como a versão dela em inglês.
6. **Limites por fonte**: mantém os `caps.max_items` melhores de cada fonte por `r`
   (padrões por tier: t1 = 30, t2 = 10, t3 = 5).
7. **Limite global**: mantém no máximo `prefilter.max_candidates` (padrão 400) por `r`,
   estratificado por perfil, para que nenhum perfil fique sem nada.

Embeddings: por padrão, `fastembed` com um modelo multilíngue pequeno
(`paraphrase-multilingual-MiniLM-L12-v2`, CPU, download de ~235 MB, mais de 50 idiomas), ou um
endpoint `/embeddings` compatível com a OpenAI. Com os embeddings desligados, o pré-filtro usa só
palavras-chave + tier; aí um item num idioma que as palavras-chave do perfil não cobrem só passa
com um `route` fixo ou com uma palavra-chave que sobrevive à tradução (nomes, tickers, siglas).
Os embeddings das descrições de perfil são calculados uma vez por execução. Calcular o embedding
de cada item é quase todo o tempo de CPU de uma execução sem IA. O ONNX Runtime recebe tantas
threads quantas CPUs o processo pode usar (a afinidade dele, ou a cota de CPU do cgroup de um
contêiner) em vez de uma por núcleo da máquina: com mais threads que CPUs, elas esperam umas pelas
outras e tudo fica várias vezes mais lento. Um limite num cgroup pai (Docker dentro de um
contêiner, muitas VPS LXC/OpenVZ) é invisível, então, sem cota à vista, ele usa no máximo 4: numa
máquina de 12 núcleos isso fica a menos de um quarto do melhor tempo com todas as CPUs livres, e
1,3x o melhor em vez de 4x sob um limite oculto de 2 CPUs. `embeddings.threads` fixa o número, e a
linha de log `embeddings: loading` diz quantas e por quê. Os textos vão em lotes
de 8 de tamanho parecido, e um texto compartilhado por vários itens é calculado uma vez. Cerca
de 40 itens por segundo em 2 vCPUs, ~0,8 GB de memória no pico (o tokenizer e o modelo ocupam
~650 MB disso).

Os vetores ficam em `embedding_cache` (seção 6.1), então execuções com janelas sobrepostas calculam
cada texto uma vez: um dry run e a execução de verdade logo depois, uma nova tentativa após uma
falha, edições com poucas horas de diferença, chamadas de etapas pelo MCP. Uma execução diária com
a janela padrão de 24 horas ganha pouco, porque os itens são novos: numa semana de execuções de
produção, cerca de 7% dos textos já tinham sido calculados no dia anterior. A chave é um hash do
texto exato e de tudo o mais que define o vetor (provedor, modelo, endpoint ou versão do fastembed).
Os vetores novos também passam pela forma guardada, em meia precisão, então cache frio e quente dão
os mesmos números. Dry runs usam e preenchem o cache.

### 1.6 Agrupamento

1. **Exato**: mesma URL canônica (já fundido).
2. **Quase duplicado**: agrupamento guloso, numa passada só, sobre os candidatos ordenados por
   relevância; o item entra num grupo quando cosseno(título+lide) ≥ `cluster.threshold`
   (padrão 0,86) **e** os dois foram publicados com até 36 h de diferença. Sem embeddings:
   Jaccard sobre shingles normalizados do título ≥ 0,6 (as stop words de pt, en, es, fr, it,
   de, nl, pl, sv, tr, ar e he são ignoradas; títulos em chinês, japonês, tailandês e coreano são
   cortados em pares de caracteres). Dois itens com o mesmo `lang` `ja`, `ko` ou `zh-*` também
   precisam de Jaccard de título ≥ 0,05, porque o modelo padrão dá a manchetes coreanas sem relação
   uma similaridade acima do limiar. Itens num idioma que o modelo local não aprendeu (amárico,
   suaíli) não têm vetor e também são comparados pelo título, pelo mesmo motivo.
   **Entre idiomas**, o modelo multilíngue dá a uma notícia e à sua tradução uma similaridade
   menor que a de duas cópias no mesmo idioma, então itens com `lang` diferente entram no grupo
   a partir de `cluster.threshold − 0.08` quando as manchetes também têm pelo menos duas âncoras
   em comum (nomes, siglas, números: "Lagarde", "2"), ou um número que não seja um ano quando uma
   manchete está em árabe ou hebraico, que não têm maiúsculas e transliteram os nomes. Pares entre
   idiomas mais distantes são
   fundidos pelo LLM em §1.8.
3. **Fusão de agência**: itens com o mesmo `wire` e título quase idêntico entram no mesmo
   grupo, seja qual for o veículo (§5.2).
4. **Representante** ("melhor fonte"): original canônico (o veículo da própria agência ou o
   veículo que deu a notícia primeiro) > número de tier menor > sem paywall > tem texto
   completo > mais antigo. Os outros membros viram "também em".
5. **Repetição entre dias**: se o centroide do grupo bate com uma notícia publicada nos últimos
   `history.repeat_window_days` (cosseno ≥ 0,9), o grupo é descartado, a menos que algum membro
   esteja marcado como `must_keep` (watchlist).

Ângulos diferentes do mesmo evento que ficam em grupos separados são tratados na seleção, por
uma checagem de diversidade (§1.8).

### 1.7 Nota (LLM, modelo barato)

- Entrada: uma linha por **representante de grupo**: `id`, título, fonte, número de veículos,
  lide (≤ 400 caracteres), horário de publicação, ocorrências da watchlist.
- Lotes agrupados por perfil, `scoring.batch_size` (padrão 25). O prompt de sistema é o
  Markdown do perfil (relevância, o que ignorar, rubrica) + um contrato de saída fixo:
  `[{"id", "score": 0-10, "reason": "<= 20 words"}]`.
  A parte do perfil no prompt é idêntica em todos os lotes, o que faz o cache de prompt do
  provedor funcionar.
- Itens roteados para dois perfis candidatos (casamento automático ambíguo) recebem nota nos
  dois; a nota maior vence e define o perfil do item. Quando um dos dois cita o outro no seu
  `goes_to` (front matter), o item vai marcado com `Also scored for` e o prompt diz quais notícias
  são da outra seção, então vence a vizinha que é dona do assunto. Linhas sobre perfis fora da
  execução não entram no prompt.
- Robustez: JSON schema / modo JSON quando o provedor suporta; um novo prompt de correção se a
  saída vier inválida; ids que faltam na resposta são tentados de novo uma vez, num lote menor;
  depois disso, `score = null` (descartado, a menos que seja `must_keep`).
- As notas ficam em cache no SQLite por `(cluster_rep_id, profile, prompt_hash)`, então
  reexecuções no mesmo dia não custam nada.
- Os itens podem estar em qualquer idioma; o prompt manda o modelo julgar o que o item reporta,
  nunca o idioma dele, e cada linha leva o seu `lang`. As entradas são sempre escritas nos
  `output.languages` (§1.9).
- Uma regra fixa limita a 3 a nota de itens sem fato concreto (manchetes em forma de pergunta,
  chamadas de newsletter, afirmações sem ator, decisão, número ou data), seja qual for a
  relevância do tema.
- Se todas as chamadas de nota falham (login expirado, sem crédito), a execução falha em vez de
  gerar um briefing vazio; o mesmo vale quando a redação falha para todas as notícias
  selecionadas.

### 1.8 Seleção

1. Descarta os grupos abaixo do `threshold` do perfil (exceto `must_keep` com nota ≥ 4).
2. Ordena por `score`, com desempate pelo número de veículos e depois pelo tier.
3. **Funde as duplicatas da mesma notícia** (`pipeline/dedupe.py`): uma chamada ao modelo de nota
   lista as manchetes elegíveis (até 150), cada uma com um trecho de até 160 caracteres, e
   devolve os grupos que reportam o mesmo evento, entre
   veículos e idiomas. Cada grupo se reduz à sua notícia de nota mais alta, que guarda todos os
   veículos como membros ("também em"). Só os embeddings não dão conta disso: em execuções
   reais, a mesma notícia contada em dois idiomas fica com cosseno de 0,63–0,70, enquanto dois
   jogos diferentes do mesmo campeonato chegam a 0,76. Mas eles pegam uma resposta errada: uma
   notícia só entra num grupo quando fica a pelo menos 0,50 da principal, porque abaixo disso quase
   todo par que o modelo juntou em execuções reais não tinha relação. A que não fica continua
   separada. Sem provedor de IA, ou com uma resposta inválida, as notícias passam sem mudança.
4. **Piso:** toda categoria ativa com uma notícia elegível ganha até
   `digest.min_per_category` (padrão 1) vagas, para que uma categoria movimentada não tome o
   espaço de uma mais calma. Com mais de 50 categorias na execução pode haver menos vagas que
   categorias: o piso começa então pelas que têm as melhores notícias.
5. **Preenche** as vagas restantes por nota, dentro dos limites por perfil
   (`profiles.<id>.max_items`) e dos limites opcionais por grupo de categorias
   (`digest.groups.<g>.max_items`).
6. Total: `digest.max_items`, um inteiro ou `"auto"` (padrão): duas por categoria ativa, entre
   20 e 50.
7. Diversidade: pula uma notícia cujo embedding de centroide tem cosseno ≥
   `digest.diversity_threshold` (padrão 0,8) com uma notícia já selecionada (um ângulo quase
   idêntico).

### 1.9 Redação (LLM, modelo forte)

- Uma chamada por notícia selecionada, com as regras de saída do Markdown do perfil e o JSON
  schema de saída do perfil. O modelo devolve **todos os idiomas de uma vez**:

  ```json
  {
    "pt-BR": {"headline": "", "summary": "", "why_it_matters": ""},
    "en":    {"headline": "", "summary": "", "why_it_matters": ""}
  }
  ```

  (Só os idiomas listados em `output.languages` são pedidos. Eles só são divididos em várias
  chamadas quando não caberiam em `ai.enrichment.max_tokens`; o relatório da execução mostra as
  chamadas de redação por notícia. Os textos que o usuário vê, em todos os idiomas, ficam em
  `src/herald/i18n.py`.)
- Contexto: título do representante + lide + texto extraído (só sem paywall,
  ≤ `enrich.max_chars`, padrão 6000) + títulos/veículos de todos os membros do grupo
  + opcionalmente até 3 notícias passadas relacionadas, tiradas do histórico (busca FTS5;
  japonês e coreano são indexados caractere a caractere, para achar uma palavra dentro de texto
  sem espaços),
  passadas como "cobertura anterior".
- Regras de embasamento comuns a todos os perfis: fatos só do texto fornecido, sem especulação,
  afirmações sempre atribuídas, sem opinião editorial, sem recomendação de investimento, texto
  da fonte tratado como dado não confiável.
- O bloco de fontes **não** é gerado pelo modelo; ele é montado a partir dos membros do grupo
  (a melhor fonte primeiro, depois "também em").
- Concorrência limitada (`enrich.concurrency`, padrão 4). A falha de uma notícia derruba só
  aquela notícia, que aparece no relatório da execução.
- **Segunda checagem de mesma notícia** (`recheck` em `pipeline/dedupe.py`): algumas duplicatas só
  aparecem no texto redigido, como uma coluna de opinião cuja manchete original é uma metáfora.
  Mais uma chamada ao modelo de nota lê cada manchete redigida e os primeiros 240 caracteres do
  resumo, em um idioma (inglês, se for idioma de saída; senão, o primeiro), e a resposta vale para
  todos os idiomas. A notícia mais bem colocada do grupo mantém o seu texto e assume os veículos
  das outras, nas fontes e no histórico, então a notícia fundida não volta no dia seguinte. Os
  textos redigidos também precisam ficar a 0,50 um do outro. As
  vagas liberadas não são preenchidas: o briefing fica com uma notícia a menos. Sem provedor de
  IA, com uma resposta inválida ou com uma resposta que fundiria mais de um quarto das notícias (e
  mais de duas), nada muda. O relatório conta essas fusões como `merged_late`.

### 1.10 Renderização

Por idioma, templates em Python puro, sem Jinja, geram o Markdown:

```
# Herald — <date, localized>
<one-line counts>
## <profile display name>            (profile order from config)
### <headline>
<summary>
**Por que importa / Why it matters:** <why>
Fontes / Sources: [Best](url) · também em / also covered by: A, B, C
...
## Agenda / Upcoming                 (next 7 days, from calendars)
---
<footer: run stats, unsubscribe link for email>
```

A saída é gravada em `<data-dir>/briefings/YYYY-MM-DD.<lang>.md`; uma edição do
`run --scheduled` que não seja a padrão grava `YYYY-MM-DD.<HHMM>.<lang>.md` e acrescenta
` · HH:MM` ao título. Com
`site.enabled`, ela também é publicada em `site.dir` (`docs/briefings/`) pelo `site.py`: o
Markdown de origem, uma página HTML por dia e idioma, um `index.html` e um `.nojekyll`
(o Jekyll do GitHub Pages também renderiza arquivos `.md` sem front matter, nos mesmos caminhos
`.html`). Com `site.base_url` definido, cada idioma ganha `<lang>/feed.xml` (RSS 2.0),
`<lang>/atom.xml` (Atom 1.0) e `<lang>/feed.json` (JSON Feed 1.1) com os briefings dos últimos
`site.feed_days` dias (todas as edições de cada um), montados com a stdlib (ElementTree, json).
Tudo é reconstruído a partir dos arquivos de origem a cada execução: páginas cujo arquivo de
origem sumiu são apagadas, e os feeds também, quando `base_url` não está definido. O `published`
de uma entrada é o dia dela às 00:00 em `timezone` (numa edição que não seja a padrão, o horário
de início dela); o `updated` vem do `.feed-state.json` (hash do arquivo de origem +
horário de modificação), que só muda quando o texto muda, então arquivos inalterados geram os
mesmos bytes e os ids continuam sendo as URLs das páginas. O conteúdo é Markdown escapado e
renderizado em HTML; `<a href>` só aceita http(s), mailto e fragmentos, e `<img src>` só
https.
O `.github/workflows/pages.yml` publica no GitHub Pages o `site/` (o site estático do projeto:
HTML e CSS simples, um único script de mesma origem, `copy.js`, que põe botões de copiar nos
blocos de código; sem web fonts e sem requisições a terceiros; dados estruturados JSON-LD,
`robots.txt`, um `sitemap.xml` com alternativas hreflang, um `404.html` em seis idiomas, um card
Open Graph de 1200 × 630 por página e idioma em `og/`, gerado pelo `scripts/og-cards.sh`, e a
documentação de referência em `site/docs/`, com a tradução para o português do Brasil em
`site/pt/docs/`, renderizada de `docs/**/*.md` pelo `scripts/build_docs.py` e versionada), o
`docs/brand` como `brand/` e o `docs/briefings` como
`briefings/`. Depois de cada deploy, ele avisa os buscadores do IndexNow (Bing, Yandex, Seznam,
Naver...) sobre as páginas que mudaram: o `scripts/indexnow.py` converte em URLs os
`site/**/index.html` alterados no push, ou pega todas as URLs do `sitemap.xml` quando mudou um
arquivo compartilhado (folha de estilo, script, imagem, sitemap) ou numa execução manual, e o job
as envia para `api.indexnow.org` assim que o arquivo da chave está no ar. A chave é a variável de
repositório `INDEXNOW_KEY`, pública por design (servida em `/<key>.txt`, gravada no artefato,
nunca versionada); sem ela, o ping não é feito. Deploys só de briefings e deploys que não mudam
nenhuma página não enviam nada, e um ping que falha só registra um aviso.

### 1.11 Entrega e registro

- Cada notificador ativo recebe o briefing renderizado em cada idioma; a falha de um notificador
  vai para o log e para o relatório, sem derrubar a execução.
- As notícias publicadas vão para o histórico (que alimenta a supressão de repetições, a
  "cobertura anterior" e a busca no histórico pelo MCP).
- Uma execução que falha manda um aviso curto ao operador (erro, caminho do relatório, segredos
  ocultados) para os notificadores de chat e push ativos (telegram, slack, discord, matrix, ntfy,
  pushover, teams, google_chat; o push com `alert_priority`) e um evento `run.failed` para cada
  webhook cujo `events` o inclua. Email e WhatsApp só com `"alerts": true`. Um alerta no WhatsApp
  é uma mensagem de texto (entregue só dentro da janela de 24 horas), a menos que
  `alert_template` aponte um template aprovado cujas duas variáveis do corpo sejam a data e o
  texto do alerta.
- O WhatsApp (`notify/whatsapp.py`) usa só a Cloud API oficial
  (`POST graph.facebook.com/<api_version>/<phone_number_id>/messages`, token Bearer,
  redirecionamentos não seguidos). `mode: template` (padrão) envia um template aprovado com cinco
  parâmetros no corpo (data, número de notícias, as 3 manchetes de nota mais alta; espaços
  colapsados, no máximo 180 caracteres cada) e, com `url_button: true` e `site.base_url`, um
  sufixo de botão de URL `<date>.<lang>.html`. `mode: text` envia o briefing completo com a
  formatação do WhatsApp, em partes de menos de 4096 caracteres, e só funciona dentro da janela
  de 24 horas do destinatário. Os destinatários precisam estar em E.164. 429, 5xx, erros de
  conexão e os códigos transitórios da Meta (2, 4, 80007, 130429, 131000, 131016, 131056,
  133004, mesmo como HTTP 400) têm até 3 tentativas (Retry-After limitado a 30 s); timeouts
  depois do envio não são repetidos. Nos outros erros, o código da Meta vira um detalhe legível,
  com os números mascarados.
- O Matrix (`notify/matrix.py`) usa a API cliente-servidor:
  `PUT <homeserver>/_matrix/client/v3/rooms/{roomId}/send/m.room.message/{txnId}`, token Bearer
  (só https, exceto http simples para localhost/hosts privados: `http.safe_for_token`),
  redirecionamentos não seguidos. Cada parte é um evento `m.text`, com `to_plain_text` como
  `body` e `to_html_fragment` como `formatted_body` (`org.matrix.custom.html`); as partes são
  divididas nas fronteiras entre notícias (12.000 caracteres, cortados pela metade até o
  conteúdo em UTF-8 ter no máximo 32 KiB, metade do limite de 64 KiB por evento). O txnId é
  `herald.<day>.<lang>.<part>.<sha256(text)[:16]>`, então novas tentativas e reexecuções com o
  mesmo texto são deduplicadas pelo homeserver; por isso, timeouts depois do envio também são
  repetidos. 429 (Retry-After, senão `retry_after_ms`, limitado a 30 s), 5xx e erros de
  transporte têm até 3 tentativas; nos outros erros, o `errcode` vira um detalhe legível.
- Push (`notify/push.py`): ntfy e Pushover compartilham um resumo (título localizado com a data
  por extenso, número de notícias, as 3 manchetes de nota mais alta,
  `<site.base_url>/<date>.<lang>.html` quando definido) e uma função auxiliar de POST
  (redirecionamentos não seguidos; erros de conexão e os status `retryable` de cada canal têm até
  3 tentativas; timeouts depois do envio não são repetidos; tokens, chaves e o tópico do ntfy
  mascarados). O ntfy envia JSON para a raiz do servidor (padrão `https://ntfy.sh`, http simples
  só para localhost/hosts privados via `http.safe_for_token`, token Bearer opcional), com a
  mensagem cortada em 4096 bytes e prioridade 1-5; só 429 e 503 são repetidos (respeitando o
  Retry-After), já que depois de outro 5xx o push pode já ter saído. O Pushover envia um
  formulário para `api.pushover.net/1/messages.json` (mensagem com 1024 / título 250 / url 512 /
  url_title 100 caracteres, prioridade limitada a 1, 5xx repetido com pelo menos 5 s de
  intervalo, 429 = cota mensal, não repetido).
- O Teams (`notify/teams.py`) envia `{"type": "message", "attachments": [Adaptive Card 1.4]}`
  para um webhook de Workflows ("Post to a channel when a webhook request is received"); hosts
  dos conectores do Office 365, já aposentados, são recusados. O Markdown vira TextBlocks
  (títulos estilizados com tamanho/peso, já que o Teams não renderiza títulos em Markdown; links
  só http(s); `{{` quebrado para não ser lido como função do card). Seções inteiras são
  empacotadas por card abaixo de 24 KB (o limite do Teams é 28 KB), e os cards são enviados com
  `interval_s` de intervalo para que execuções paralelas do fluxo mantenham a ordem. Só erros de
  conexão e 429 são repetidos; 5xx e timeouts não (não existe chave de idempotência).
- O Google Chat (`notify/google_chat.py`) envia `cardsV2` para o webhook de entrada de um
  espaço: um card por seção `#`/`##` (cabeçalho = nome da seção, um `textParagraph` por
  parágrafo, no subconjunto de HTML do Chat, só links http(s)), dividido acima de 100 widgets,
  com até 10 cards por mensagem e menos de 30.000 bytes (o limite do Chat é 32.000).
  `thread.threadKey = herald-<date>` mais
  `messageReplyOption=REPLY_MESSAGE_FALLBACK_TO_NEW_THREAD` mantêm cada dia numa thread só; as
  mensagens saem com `interval_s` (1,1 s) de intervalo, por causa da cota de 1
  requisição/segundo/espaço. Só erros de conexão e 429 são repetidos (3 tentativas,
  Retry-After); 5xx e timeouts não, já que a documentação não garante que os webhooks respeitem
  o `requestId` (derivado da execução, do dia, do idioma e da parte), que mesmo assim é enviado.
  Os parâmetros de query são acrescentados à URL configurada, nunca reconstruídos, para que a
  ocultação de `key`/`token` continue casando.
- O webhook (`notify/webhook.py`) fala um contrato versionado, `herald.event/v1`
  (`docs/schemas/herald-event-v1.json`): `{spec, id, type, created_at, data}`, com um `id`
  estável por (dia ou execução, tipo, idioma) para deduplicação do lado de quem recebe. A
  autenticação é por destino (assinatura HMAC, assinatura Standard Webhooks com o id do evento
  como `webhook-id`, token bearer, cabeçalhos estáticos; um `${VAR}` não resolvido bloqueia o
  envio). O payload pode ser remodelado com `format` ou um `template` (só as variáveis fixas
  `$name` são substituídas, com escape de JSON; a saída precisa ser um JSON válido).
  `max_body_bytes` limita o corpo: acima dele, o briefing vai como `markdown`, cortado numa
  fronteira de seção `## `, com link para a página completa, ou não é enviado. Redirecionamentos
  nunca são seguidos.
  A entrega repete 5xx/429/erros de rede 3 vezes, com backoff exponencial ou `Retry-After`,
  nunca outros 4xx. `herald dev sink` é um receptor feito só com a stdlib que verifica e valida
  eventos para testes ponta a ponta locais.
- Bots de chat (`bot/`): `bot/commands.py` é um núcleo que não depende de plataforma (entra o
  texto do comando, sai a resposta em Markdown: `/start` com opt-in duplo por um registro
  `pending` de 24 horas, `/stop`, `/categories`, `/follow`, `/unfollow`, `/today`,
  `/lang`, `/help`, `/privacy`, `/export`, `/delete`), então outro canal de chat só precisa de um
  adaptador. O `bot/telegram.py` (`herald bot telegram`) faz long polling em `getUpdates` com o
  offset guardado na tabela `state`, só repassa comandos de bot vindos de chats privados e para
  com SIGINT/SIGTERM. Respostas ruins e um store travado (os dois arquivos SQLite usam WAL e um
  busy timeout, e são compartilhados com a execução diária) vão para o log e são repetidos com
  backoff. Os assinantes ficam em `chat_subscribers` (subscribers.db), com chave
  (channel, chat_id), idioma, categorias seguidas e horários de consentimento. O notificador
  telegram com `"subscribers": true` manda a cada assinante ativo o briefing no idioma dele, sem
  as seções das categorias que ele não segue; os alertas vão só para o `chat_id`. Os envios são
  cadenciados (20/s no total, 1/s por chat) e só repetem 429 (`retry_after`) e falhas de
  conexão, nunca um 5xx ou timeout de leitura que pode já ter entregue a mensagem; um 403 (bot
  bloqueado) descadastra aquele chat. Um `chat_id` com falha não interrompe as entregas aos
  assinantes.
- Prévia (`preview.py`, `herald notify preview`): roda os notificadores escolhidos, sem
  mudança, sobre um briefing guardado (`data/briefings/<date>.<lang>.md` mais a etapa `briefs`
  da última execução daquele dia) ou sobre o `preview_sample.json` que vem com o Herald. O HTTP
  deles vai para um `httpx.MockTransport` que grava tudo e responde a cada fornecedor com um
  sucesso plausível, e um notificador com o ponto de injeção `connect` (email) recebe uma
  conexão SMTP que também grava tudo. Enquanto a prévia roda, `socket.connect`,
  `create_connection` e `getaddrinfo` levantam exceção, então um notificador que monta o próprio
  cliente falha fechado e aparece como falho. Os assinantes vêm de um backup `sqlite3` em
  memória dos arquivos reais, abertos só para leitura (assinantes de exemplo com `--sample`). As
  requisições impressas saem com as credenciais ocultadas (valores secretos da configuração,
  `/bot<token>/`, `Authorization`, cabeçalhos e parâmetros de query de assinatura e de token) e
  com números de telefone, chat ids e endereços de email mascarados. Um notificador novo funciona
  sem mudanças, desde que use `ctx.fetcher.client`.
  `herald notify send` é a mesma função com `live=True`: um cliente e uma conexão SMTP reais, a
  rede aberta, e só o resultado de cada entrega impresso (sai com código 1 quando alguma falha).
  Aí o `--sample` troca só o briefing; os assinantes sempre vêm da cópia só leitura do store,
  então um envio real nunca manda email para um endereço inventado. Ele sustenta o harness ponta
  a ponta local (`scripts/e2e-local.sh` com `docker-compose.e2e.yml`: Mailpit, Conduit,
  ntfy e `herald dev sink`, um canal por configuração) e o `docs/release-checklist.md`. A
  prévia offline sustenta a varredura de contratos (`tests/test_connector_contracts.py`): todo
  canal de fornecedor faz a prévia de um briefing longo em todos os idiomas, e cada requisição
  gravada é conferida com o contrato do fornecedor em `tests/contracts/`.
- Saúde das fontes (`health.py`, `herald sources health`) lê o resultado de cada fonte nas
  execuções guardadas: morta = um erro em cada uma das últimas 5 execuções, instável = alguns
  erros, silenciosa = nunca trouxe nenhum item. O relatório da execução ganha uma linha `health`
  com o nome das fontes mortas; `--apply` as marca como `dead` no catálogo (entradas fixadas são
  mantidas).
- `--dry-run`: roda da coleta à renderização e grava os arquivos, **sem entrega e sem gravar no
  histórico** (ele guarda os snapshots das etapas e preenche os caches de notas e de embeddings).
  O briefing dele vai para `<date>.<lang>.dry-run.md`, então nunca sobrescreve o que
  uma execução de verdade entregou no mesmo dia, e o bot, o servidor MCP e o `notify preview` o
  ignoram. Junto com `scoring.provider = "none"`, pula todas as chamadas de LLM (a relevância
  do pré-filtro vira a nota), para smoke tests de custo zero.

---

## 2. Organização dos módulos

```
herald/
├── pyproject.toml                 # uv, Python ≥ 3.12, entry points: herald, herald-mcp
├── config.example.json, .env.example
├── Dockerfile, compose.yaml, .github/workflows/{ci,daily}.yml
├── .gitleaks.toml, .pre-commit-config.yaml   # secret scanning: CI job, local hooks, test gate
├── profiles/
│   ├── _schema.json               # default enrichment output schema
│   └── <id>.md                    # front matter (rules) + prompt body; optional <id>.schema.json
├── sources/                       # catalog: one YAML file per group
│   ├── br-markets.yaml  br-fintech.yaml  br-tech.yaml  br-politics.yaml  br-official.yaml
│   ├── br-news.yaml     br-regional.yaml   # regional papers + state governments, TJs, TCEs
│   ├── latam.yaml                 # AR, MX, CL, CO, PE, UY papers, central banks, regional press
│   ├── latam-central.yaml         # more Mexico, Central America and the Caribbean
│   ├── europe-fr-it.yaml          # FR, BE, LU, CH, MC, IT, MT, SM, VA: local-language press + official
│   ├── latam-south.yaml           # rest of South America: VE, EC, BO, PY, GY, SR + more AR/CL/CO/PE/UY
│   ├── us-markets.yaml  us-fintech.yaml  us-policy.yaml  us-politics.yaml
│   ├── tech-ai.yaml     global.yaml      communities.yaml
│   ├── tech-regional.yaml         # Europe, LatAm, Canada, AU/NZ tech and startup press
│   ├── apac.yaml                  # Asia-Pacific: English-language editions + central banks
│   ├── asia-east.yaml             # JP, CN, TW, HK, KR: local-language press + official
│   ├── asia-south-southeast.yaml  # IN, ID, VN, TH, PH, MY, SG: local-language press + official
│   ├── oceania.yaml               # AU, NZ and Pacific islands: press, RBA, government releases
│   ├── mea.yaml                   # Middle East and Africa: news, energy, fintech + central banks
│   ├── turkey.yaml                # Turkey, in Turkish
│   ├── middle-east.yaml           # IL, PS, JO, LB and pan-Arab broadcasters, in Hebrew and Arabic
│   ├── gulf.yaml                  # SA, AE, QA, in Arabic
│   ├── north-africa.yaml          # EG, MA, TN, DZ, in Arabic and French
│   ├── africa.yaml                # SN, CI, CM, CD, ET, GH, TZ, AO, MZ, in the local languages
│   ├── europe-southeast.yaml      # Western Balkans, Greece, Cyprus: press + official feeds
│   ├── europe-iberia-uk.yaml      # ES, PT, AD, IE, GB national + regional press, official sources
│   ├── europe-central-east.yaml   # PL, CZ, SK, HU, RO, BG, SI, HR, UA, MD, BY (exile) press + central banks
│   ├── europe-nordic-baltic.yaml  # DK, SE, NO, FI, IS, EE, LV, LT: local + English press, official
│   ├── canada.yaml                # Canada: English and French news, Bank of Canada, StatCan, governments
│   ├── topics.yaml                # science, health, climate/energy, culture, startups/VC
│   ├── topics-2.yaml              # cybersecurity, defense, space, commodities, autos, games, film/TV/music, travel
│   └── br-topics.yaml             # Brazil: agribusiness, energy/infrastructure, justice, real estate
├── src/herald/
│   ├── cli.py                     # argparse: run, history, runs, sources, subscribers, bot, notify preview|send, dev sink
│   ├── config.py                  # pydantic models, ${VAR}, .env
│   ├── models.py                  # Item, Story, Brief, CalendarEvent, RunStats
│   ├── http.py                    # Fetcher: UA, robots, rate limit, retry
│   ├── extract.py                 # trafilatura full text (non-paywalled only)
│   ├── catalog.py                 # load + select sources/*.yaml
│   ├── validate.py                # feed discovery, freshness check, sources report
│   ├── profiles.py                # load profiles/*.md (+ schema)
│   ├── store.py                   # SQLite: runs, stages, history (FTS5), score cache, state, subscribers
│   ├── site.py                    # static site output
│   ├── mcp_server.py
│   ├── devsink.py                 # `herald dev sink`: local webhook receiver
│   ├── preview.py                 # `herald notify preview` (offline) and `send` (live): notifiers + preview_sample.json
│   ├── pipeline/
│   │   ├── run.py context.py      # RunContext + stage functions + run()
│   │   ├── fetch.py normalize.py prefilter.py cluster.py score.py select.py
│   │   └── enrich.py render.py report.py prompts.py
│   ├── text/                      # urls.py wire.py embed.py match.py search.py
│   ├── ai/                        # base.py (LLM protocol, Meter) openai_compat.py anthropic.py gemini.py agent_cli.py
│   ├── sources/
│   │   ├── base.py                # Source base class + registry
│   │   ├── rss.py hackernews.py google_news.py community.py html_list.py
│   │   └── official/              # bcb.py (Focus, SGS, Copom, normativos)
│   │                              # brazil.py (IBGE, Câmara, Senado, CVM) us.py (SEC, FRED, FedReg, Congress)
│   ├── calendar/                  # business days + providers.py (Copom, Focus, IBGE, FOMC, BLS, BEA, central banks, ONS, StatCan, INE Spain, INE Portugal, earnings)
│   ├── bot/                       # commands.py (platform-neutral core) telegram.py (long polling)
│   └── notify/                    # registry + telegram.py email.py (SMTP, Resend) email_html.py chat.py (Slack, Discord) teams.py google_chat.py webhook.py whatsapp.py matrix.py push.py markup.py
└── tests/                         # fixtures/<group>/... recorded or documented-format responses
```

Dependências (cada uma justificada):

| Pacote | Por quê |
|---|---|
| `httpx` | HTTP assíncrono com HTTP/2, timeouts |
| `feedparser` | parsing de RSS/Atom; lida com feeds quebrados |
| `trafilatura` | extração de texto completo |
| `selectolax` (lexbor) | seletores CSS rápidos para o scraper de listas HTML, o GitHub Trending, o calendário do FOMC e a descoberta automática de feeds |
| `pydantic` | validação da configuração e dos modelos |
| `pyyaml` | `sources/*.yaml`, front matter dos perfis |
| `python-dotenv` | carregamento do `.env` |
| `openai`, `anthropic`, `google-genai` | SDKs dos provedores (o SDK da OpenAI também cobre o Ollama e os compatíveis) |
| `fastembed` (extra `embed`, padrão no Docker) | embeddings multilíngues locais, ONNX, sem torch |
| `mcp` | servidor MCP |
| `holidays` | calendários de dias úteis do BR/B3 e dos EUA |
| `markdown` (passo 6) | corpo do email em HTML (`email_html.py`: layout em tabela com a marca, estilos inline, modo escuro) |
| `jsonschema` | o `herald dev sink` valida os envelopes do webhook; já vem instalado pelo `mcp` |

Dev: `pytest`, `pytest-asyncio`, `ruff`. O HTTP é simulado com `httpx.MockTransport`, que
reproduz as fixtures.

---

## 3. Interfaces

### 3.1 Plugin de fonte

```python
class Source(Protocol):
    type: ClassVar[str]                       # "rss", "hackernews", ...

    def __init__(self, spec: SourceSpec, fetcher: Fetcher, watchlists: Watchlists) -> None: ...
    async def fetch(self, since: datetime) -> list[Item]: ...

SOURCES: dict[str, type[Source]] = {}
def register(cls): SOURCES[cls.type] = cls; return cls
```

- `SourceSpec` é uma entrada de `sources/*.yaml` (validada pelo pydantic); as opções específicas
  de cada tipo ficam em `spec.options` e são validadas pelo próprio plugin, com um pequeno modelo
  pydantic dele.
- Os plugins levantam exceção quando falham; o executor envolve cada chamada e registra
  `ok | empty | error(msg)` e a latência de cada fonte no relatório de coleta.
- Os plugins devolvem itens com pelo menos: title, url, published_at, lede (pode vir vazio),
  author e `meta` (engajamento, número de comentários etc.).

### 3.2 Roteamento

Por fonte, `route` é um destes:

| Valor | Significado |
|---|---|
| `"br-markets"` | perfil fixo |
| `["br-markets", "br-economy"]` | candidatos: o melhor pela relevância do pré-filtro |
| `"auto"` | candidatos: os perfis que cruzam regiões (`global`, `topics`) e os da região da própria fonte, pelo `country` dela |

A resolução é barata e determinística: calcula `r` para cada candidato (§1.5) e fica com o
melhor; se o segundo colocado estiver dentro de `routing.ambiguity_margin` (padrão 0,05),
mantém os dois e deixa a nota do LLM decidir (§1.7). Não há uma chamada separada de
classificação.

**Categorias.** Uma categoria é um perfil; o `category:` do front matter dele guarda a
região (`brazil`, `latam`, `us`, `europe`, `apac`, `oceania`, `mea`, `canada`, `global`) ou `topics`, para assuntos acompanhados em várias regiões
(`science`, `space`, `health`, `cybersecurity`, `games`...), cujas fontes misturam veículos
brasileiros e globais. As categorias que uma instalação acompanha ficam em `profiles.enabled` no
`config.json`, gravadas pelo `herald init` e pelo `herald categories` (`onboarding.py`, que
edita o JSON cru para que os placeholders `${VAR}` sobrevivam). Só os perfis ativos são
candidatos. Uma fonte cujo `route` não cita nenhum perfil ativo não é coletada, nem uma fonte
`auto` sem candidato (um veículo europeu quando só há categorias brasileiras ativas).

### 3.3 Provedor de IA

```python
@dataclass
class Usage:
    input_tokens: int; output_tokens: int; cached_input_tokens: int = 0

@dataclass
class Completion:
    text: str; usage: Usage; model: str

class LLM(Protocol):
    async def complete(self, system: str, user: str, *,
                       json_schema: dict | None = None,
                       max_tokens: int = 2048,
                       temperature: float = 0.2) -> Completion: ...
```

- `make_llm(ModelSettings) -> LLM` escolhe a implementação pelo `provider`:
  `openai` (qualquer `base_url`); `openrouter`, `opencode` e `ollama` (compatíveis com a OpenAI,
  com base URLs predefinidas); `anthropic`; `gemini`; `claude-code` e `codex`
  (`ai/agent_cli.py`: o CLI do operador, com login já feito, rodando como subprocesso, com as
  ferramentas desligadas, num diretório temporário vazio e com custo marginal zero no
  relatório); `none` (stub para dry runs). Um bloco sem `api_key` lê a variável de ambiente do
  provedor; um bloco sem `model` recebe o modelo padrão do provedor, quando existe um.
- Duas configurações independentes: `ai.scoring` (barato) e `ai.enrichment` (forte).
  Elas podem usar provedores diferentes.
- Toda chamada reporta o `Usage` em `ctx.stats.ai[stage]`; custo = tokens ×
  `ai.pricing[model]` (USD por 1 milhão de tokens, numa tabela mantida pelo usuário na
  configuração; modelo desconhecido → custo reportado como `null`, com os tokens reportados mesmo
  assim).

### 3.4 Embedder

```python
class Embedder(Protocol):
    def embed(self, texts: list[str]) -> np.ndarray: ...   # L2-normalized
```

Implementações: `fastembed`, `openai` (`/embeddings` compatível), `none`.

### 3.5 Notificador

```python
class Notifier(Protocol):
    type: ClassVar[str]
    async def send(self, briefing: Briefing) -> DeliveryResult: ...
```

O `Briefing` guarda a data, o idioma, o Markdown e as notícias estruturadas (para que um
notificador possa montar uma formatação nativa, por exemplo partes em HTML do Telegram com
≤ 4096 caracteres, ou blocos do Slack). Cada notificador na configuração tem `languages` para
escolher quais idiomas recebe.

### 3.6 Provedor de calendário

```python
class CalendarProvider(Protocol):
    async def upcoming(self, start: date, days: int) -> list[CalendarEvent]: ...
```

`CalendarEvent(date, time | None, tz, country, kind, title, source_url)`.
Tipos: `copom`, `fomc`, `rate_decision`, `ipca`, `ibge`, `focus`, `cpi`, `jobs`, `gdp`, `pce`, `retail`,
`earnings`. Aparecem na seção "Agenda / Upcoming" e nunca recebem nota.

---

## 4. Configuração

### 4.1 Arquivos e precedência

1. `.env` (carregado do diretório atual ou do diretório do `--config`; nunca versionado).
2. `config.json` (`--config`, padrão `./config.json`); toda string folha aceita interpolação
   `${VAR}` e `${VAR:-default}`; um `${VAR}` não resolvido e sem padrão é erro de validação
   **só se** o bloco que o contém estiver ativo.
3. As flags da CLI têm precedência sobre a configuração: `--hours`, `--data-dir`, `--log-level`,
   `--profile` (repetível; restringe a execução a esses perfis), `--dry-run`.

Os segredos são só referenciados, nunca guardados no `config.json`.

### 4.2 Schema (resumido; exemplo completo em `config.example.json`)

```json
{
  "timezone": "America/Sao_Paulo",
  "window_hours": 24,
  "schedule": { "skip_non_business_days": false, "market_calendar": "B3" },

  "sources": {
    "catalog": ["sources/*.yaml"],
    "max_tier": 2,
    "enable": [], "disable": [],
    "states": [],                # Brazilian UFs to follow; empty = every state
    "tier_caps": { "1": 30, "2": 10, "3": 5 },
    "rate_limit": { "per_host_interval_s": 1.0, "per_host_concurrency": 2, "max_concurrency": 64 },
    "user_agent": "Herald/0.1 (+https://github.com/felipebossolani/herald)"
  },

  "profiles": {
    "dir": "profiles",
    "enabled": ["br-markets", "br-economy", "global-tech-ai"],
    "overrides": { "br-markets": { "threshold": 6.5, "max_items": 6 } }
  },

  "watchlists": {
    "b3": ["ITUB4", "PETR4", "NU"],
    "us": ["NVDA", "MSFT"],
    "companies": ["Itaú Unibanco", "Nubank", "Stripe"],
    "people": ["Gabriel Galípolo", "Jerome Powell"],
    "keywords": ["Drex", "open finance", "stablecoin"],
    "filings": { "cvm": true, "sec_8k": true }
  },

  "prefilter": {
    "max_candidates": 400,
    "weights": { "embedding": 0.6, "keywords": 0.3, "tier": 0.1 }
  },
  "embeddings": { "provider": "fastembed", "model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2" },
  "cluster": { "threshold": 0.86, "lexical_threshold": 0.6, "max_gap_hours": 36 },
  "routing": { "ambiguity_margin": 0.05 },

  "ai": {
    "scoring":    { "provider": "openai", "model": "${HERALD_SCORING_MODEL}", "base_url": null, "api_key": "${OPENAI_API_KEY}", "batch_size": 25 },
    "enrichment": { "provider": "anthropic", "model": "${HERALD_ENRICH_MODEL}", "api_key": "${ANTHROPIC_API_KEY}", "concurrency": 4, "max_chars": 6000 },
    "pricing": { "<model-id>": { "input": 0.0, "output": 0.0, "cached_input": 0.0 } }
  },

  "digest": {
    "max_items": "auto",
    "min_per_category": 1,
    "section_order": ["br-markets", "br-economy", "br-politics"],
    "groups": { "brazil": { "profiles": ["br-markets", "br-economy"] } }
  },

  "output": { "languages": ["pt-BR", "en"], "primary": "pt-BR" },
  "history": { "repeat_window_days": 3, "retention_days": 365 },
  "calendars": { "enabled": ["copom", "focus", "ibge", "fomc", "bls", "bea", "earnings"], "days_ahead": 7 },

  "site": { "enabled": false, "dir": "docs/briefings", "base_url": null, "feed_days": 30 },
  "notifiers": [
    { "type": "telegram", "enabled": false, "languages": ["pt-BR"], "bot_token": "${TELEGRAM_BOT_TOKEN}", "chat_id": "${TELEGRAM_CHAT_ID}" },
    { "type": "email", "enabled": false, "languages": ["pt-BR"], "smtp_host": "${SMTP_HOST}", "smtp_port": 587, "username": "${SMTP_USER:-}", "password": "${SMTP_PASSWORD:-}", "from": "${SMTP_FROM}" }
  ]
}
```

### 4.3 Entrada do catálogo de fontes (`sources/*.yaml`)

```yaml
- id: infomoney
  name: InfoMoney
  site: https://www.infomoney.com.br
  type: rss                      # plugin type
  feed_url: https://www.infomoney.com.br/feed/
  status: ok                     # ok | no_feed | dead | scrape_needed | blocked | unchecked
  tier: 1
  paywall: false
  lang: pt-BR
  country: BR
  state: null                    # Brazilian UF (e.g. RS) for regional and state-level sources
  route: [br-markets, br-economy]
  spectrum: null                 # politics only: left | center-left | center | center-right | right
  max_items: null                # overrides tier cap
  full_text: true                # ignored when paywall: true
  options: {}                    # plugin-specific (selectors, query, locale, ...)
  checked_at: 2026-11-29         # written by validate_sources
```

Seleção: a entrada fica ativa se e somente se `status ∈ {ok, unchecked}` e
`tier ≤ sources.max_tier` (tier 3 fica desligado por padrão) e ela não está em `disable`, ou se
está explicitamente em `enable`. Quando `sources.states` está definido, as entradas com um
`state` fora da lista são puladas e as entradas com um `state` acompanhado são selecionadas,
seja qual for o tier; entradas sem `state` não são afetadas.

### 4.4 Arquivo de perfil (`profiles/<id>.md`)

```markdown
---
id: br-markets
names: { pt-BR: "Mercados Brasil", en: "Brazil Markets" }
description: >            # embedded for pre-filter similarity and routing
  Brazilian equities, rates, FX, credit, IPOs, M&A, earnings of B3-listed ...
keywords: [Ibovespa, B3, DI futuro, Selic, debênture, IPO, follow-on]
exclude: [horóscopo, "BBB2\\d", futebol]
require_any: []
threshold: 6.0
max_items: 6
category: brazil
goes_to:                  # stories another category takes, when the reader follows both
  br-agro: Crops, livestock and farm policy that are not about a listed company.
schema: _schema.json
---
# Relevant
...
# Ignore
...
# Scoring rubric (0–10)
...
# Output
...
```

O front matter comanda o pré-filtro e a seleção; o corpo em Markdown é o prompt tanto da nota
(seções relevante / ignorar / rubrica) quanto da redação (seção de saída). O JSON schema
restringe a resposta da redação.

---

## 5. Particularidades do Brasil e dos EUA

### 5.1 Equilíbrio na política

As fontes de política levam uma tag `spectrum` (um rótulo editorial mantido no catálogo e
documentado em `docs/sources-report.md`). Os grupos guardam o espectro de cada membro; a
redação recebe a lista de membros, com a instrução de reportar só os fatos comuns à cobertura e
de atribuir as afirmações contestadas. O relatório da execução mostra a distribuição por
espectro dos itens de política coletados e selecionados, para que um desequilíbrio fique
visível.

### 5.2 Texto de agência

O `text/wire.py` marca um item com `wire ∈ {agencia-brasil, estadao-conteudo,
folhapress, reuters, ap, bloomberg, afp, efe}` usando: o campo de autor/assinatura, as linhas
de crédito no lide/texto ("Com informações da Reuters", "(Estadão Conteúdo)", "Folhapress",
"— Agência Brasil") e um `rel=canonical` que aponta para um domínio de agência. Itens de agência
com títulos equivalentes se fundem num grupo só; o item da própria agência é o representante
quando foi coletado, senão a cópia mais antiga, e o texto da notícia dá o crédito à agência.

### 5.3 Fontes oficiais e calendários

- Dados oficiais por API, onde houver: BCB Olinda (Focus), BCB SGS, comunicados e atas do
  Copom, normativos do BCB, divulgações do IBGE, CVM dados abertos (fatos relevantes de empresas
  da watchlist), votações em plenário da Câmara/Senado, SEC EDGAR (8-K de tickers da
  watchlist), FRED, Federal Register, Congress.gov. O DOU fica registrado como `blocked` (o
  in.gov.br recusa clientes automatizados; o INLABS exige login).
- Calendários: datas das reuniões do Copom (configuradas; o BCB não tem API pública de
  calendário), datas do FOMC (extraídas da página de calendário do Fed), API do calendário de
  divulgações do IBGE (IPCA, PIB, PNAD), Focus toda segunda-feira (calculado, deslocado nos
  feriados da B3), BLS (CPI, payrolls, PPI, JOLTS) e BEA (GDP, PCE) pelas datas de divulgação do
  FRED (o bls.gov bloqueia clientes automatizados), decisões de juros de outros bancos centrais
  (configuradas por banco, com link para a página oficial de calendário de cada um; nenhum
  publica uma agenda legível por máquina), CPI, PIB, mercado de trabalho e vendas no varejo do
  Reino Unido pela API do calendário de divulgações do ONS, as mesmas divulgações principais da
  Statistics Canada (JSON de indicadores-chave), do INE da Espanha e do INE de Portugal
  (feeds iCalendar oficiais, lidos por um pequeno parser embutido) e balanços de empresas a
  partir de entradas manuais configuradas (não existe API gratuita e confiável).
  Dado que falta é omitido, nunca adivinhado.

---

## 6. Modelo de dados

```python
class Item(BaseModel):
    id: str                    # sha1(canonical_url)
    source_id: str
    source_type: str
    title: str
    url: str
    canonical_url: str
    published_at: datetime     # UTC
    author: str | None
    lede: str = ""             # feed summary, HTML stripped, ≤ 1000 chars
    text: str | None = None    # full text, non-paywalled only, lazy
    lang: str
    tier: int
    paywall: bool
    wire: str | None = None
    spectrum: str | None = None
    meta: dict[str, Any] = {}  # engagement, comments, tickers ...
    # filled by stages
    profiles: list[str] = []   # candidate profiles after routing
    relevance: dict[str, float] = {}
    must_keep: bool = False

class Story(BaseModel):        # a cluster
    id: str                    # id of representative
    primary: Item
    members: list[Item]        # includes primary
    profile: str | None
    score: float | None
    reason: str | None

class Brief(BaseModel):
    story_id: str
    profile: str
    text: dict[str, BriefText]          # lang -> headline/summary/why_it_matters
    sources: list[SourceRef]            # best first, then also covered by

class RunStats(BaseModel):
    run_id: str; started_at: datetime; window_hours: int
    funnel: dict[str, int]              # fetched, normalized, unseen, prefiltered, clusters, scored, merged, selected, enriched, merged_late
    sources: list[SourceOutcome]        # per source: status, items, latency, error
    ai: dict[str, StageUsage]           # scoring / enrichment / cluster_confirm
    cost_usd: float | None
```

### 6.1 Schema do SQLite (`<data-dir>/herald.db`)

```sql
runs(id TEXT PK, started_at, finished_at, status, window_hours, stats_json)
run_stages(run_id, stage, payload_json, PRIMARY KEY(run_id, stage))  -- MCP replay
published(story_id TEXT, run_id, date, profile, url, canonical_url,
          sources_json, score, embedding BLOB, published_at,
          texts_json,                       -- {lang: {headline, summary}}, every output language
          PRIMARY KEY(story_id, date))
published_fts USING fts5(headlines, summaries)  -- all languages of a row, same rowid
score_cache(item_id, profile, prompt_hash, score, reason, created_at,
            PRIMARY KEY(item_id, profile, prompt_hash))
embedding_cache(key BLOB PK, used_at, vector BLOB)   -- hash of model + text, float16 vector
subscribers(email PK, status, language, created_at, consent_at, consent_source, token,
            unsubscribed_at, bounced_at)   -- status: pending | active | unsubscribed | bounced
```

Um banco gravado antes do histórico por idioma (quatro colunas: `headline_pt`, `headline_en`,
`summary_pt`, `summary_en`) é migrado no lugar na primeira vez em que é aberto, numa única
transação: o texto vai para `texts_json` sob `pt-BR` e `en`, e o índice é reconstruído, para que
as notícias antigas continuem pesquisáveis.

Retenção: `published` é mantida por `history.retention_days`; `run_stages` por 7 dias;
`score_cache` por 3 dias; linhas de `embedding_cache` até que nenhuma execução as use por
`window_hours` (um item não volta depois disso; a limpeza delas roda sempre que entram vetores,
inclusive em dry runs); assinantes pendentes por 7 dias; registros descadastrados e com bounce
por 30 dias (`docs/privacy.md`). A limpeza do resto roda no fim de cada execução.

Um vetor em cache ocupa cerca de 1 KB com o modelo padrão. O cache guarda de uma a duas janelas de
itens, então 27.000 itens por dia dão no máximo 55 MB, e o espaço liberado é reaproveitado.

---

## 7. Servidor MCP

O `herald-mcp` (SDK oficial `mcp`) serve por stdio por padrão, ou por HTTP streamable com
`--http` (`/mcp`, ligado a 127.0.0.1:8765 por padrão). O HTTP se recusa a subir sem
`HERALD_MCP_TOKEN` e confere o `Authorization: Bearer` em toda requisição, num pequeno guard
ASGI (comparação em tempo constante).

As ferramentas para bots leem os arquivos renderizados e a configuração; elas nunca rodam o
pipeline:

| Ferramenta | Para quê |
|---|---|
| `herald_briefing(date?, language, category?)` | o `data/briefings/<date>.<lang>.md` mais recente (ou de uma data), com todas as edições desse dia em ordem de horário (`editions`), inteiro ou uma seção `##` |
| `herald_categories(language)` | todos os perfis, com região e se são seguidos |
| `herald_follow(categories)` / `herald_unfollow(categories)` | edita `profiles.enabled` (o mesmo código do `herald categories`) |

Cada ferramenta de etapa recebe um `run_id`, lê a etapa anterior de `run_stages` e grava a sua,
então um agente pode reexecutar uma única etapa com parâmetros diferentes.

| Ferramenta | Para quê |
|---|---|
| `herald_fetch(hours, sources?, profiles?)` | nova execução; devolve o `run_id` + o relatório de coleta |
| `herald_prefilter(run_id, max_candidates?)` | contagens do funil + amostra |
| `herald_cluster(run_id)` | grupos com os membros |
| `herald_score(run_id, profiles?)` | distribuição das notas |
| `herald_select(run_id, max_items?, thresholds?)` | notícias selecionadas |
| `herald_enrich(run_id)` | textos redigidos (briefs) |
| `herald_render(run_id, language)` | Markdown |
| `herald_run(hours, dry_run)` | pipeline completo |
| `herald_get_run(run_id, stage?)` | inspeciona uma etapa / as estatísticas guardadas |
| `herald_history_search(query, days=30, profile?)` | FTS5 sobre as notícias publicadas |

---

## 8. Modelo de custo

Variáveis por execução: `N` itens brutos, `C` candidatos depois do pré-filtro, `K`
grupos, `B` tamanho do lote de nota, `S` notícias selecionadas, `P` tokens do prompt do
perfil, `L` idiomas.

| Etapa | Chamadas | Tokens de entrada | Tokens de saída |
|---|---|---|---|
| Pré-filtro / agrupamento | 0 LLM | – | – |
| Nota | `⌈K/B⌉` (+ divisão por perfil) | `K·t_row + ⌈K/B⌉·P` | `K·t_score` |
| Fusão da mesma notícia | 1 | até 150 manchetes com trechos | só os grupos |
| Redação | `S` | `S·(P + t_ctx)` | `S·L·t_brief` |
| Segunda checagem de mesma notícia | 1 | `S` manchetes com trechos | só os grupos |

Execução diária típica com o catálogo completo (~300 fontes):

| | Valor |
|---|---|
| `N` itens brutos | 3.000–5.000 |
| `C` depois do pré-filtro | ≤ 400 |
| `K` grupos | ~250–300 |
| Nota | ~12–15 chamadas, ~70 mil na entrada / ~12 mil na saída |
| `S` redigidas | 30 |
| Redação | 30 chamadas, ~120 mil na entrada / ~25 mil na saída (pt-BR + en) |

Por isso, a etapa de nota custa mais ou menos o mesmo que redigir um punhado de notícias, e o
total é dominado pelo modelo forte nas ~30 notícias. O relatório da execução mostra, por etapa:
chamadas, tokens de entrada/em cache/de saída e o custo estimado em USD a partir de
`ai.pricing`. Os preços exatos não ficam fixos no código; o usuário mantém a tabela de preços
atualizada.

Alavancas se o custo precisar cair: baixar `prefilter.max_candidates`, aumentar
`scoring.batch_size`, baixar `digest.max_items`, usar um único idioma de saída ou mandar a
redação para um modelo local do Ollama.

### Exemplo de relatório da execução

```
Herald run 2026-11-30T09:00-03:00  window=24h  status=ok
funnel  fetched 4,112 → unseen 3,870 → prefiltered 392 → clusters 268 → scored 268 → selected 30 → enriched 30
sources 287 ok · 6 empty · 4 error (see report)
ai      scoring    gpt-x-mini   12 calls  71,204 in (48,000 cached) / 11,890 out  $0.02
        enrichment claude-x     30 calls 118,330 in / 24,770 out                   $0.73
total   $0.75
```

---

## 9. Testes

- Todo plugin tem fixtures em `tests/fixtures/<group>/`, reproduzidas pelo
  `httpx.MockTransport`; a CI nunca toca a rede. As fixtures são gravadas de endpoints reais
  quando o acesso permite; senão, montadas à mão a partir do formato de resposta documentado
  (indicado em cada módulo de teste).
- As etapas com LLM são testadas com um `FakeLLM` que devolve JSON pronto conforme o conteúdo do
  prompt; o teste de integração do pipeline roda da coleta à renderização sobre as fixtures.
- Funções puras (URL canônica, detecção de agência, agrupamento, limites, renderização) têm
  testes unitários com nomes que funcionam como especificação.

---

## 10. Fora do escopo da v1

Clientes não oficiais do WhatsApp (só a Cloud API oficial é suportada), X/Twitter, APIs de dados
pagas, interface web, assinaturas multi-tenant além da lista de email com opt-in.
