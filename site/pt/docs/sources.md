# Fontes

O que o Herald lê, como adicionar uma fonte, os tipos de plugin, as credenciais de API opcionais e
como o Herald lida com as fontes que param de funcionar.

## O catálogo

As fontes ficam em `sources/*.yaml`, agrupadas por região e tema. O catálogo inclui:
- veículos brasileiros, americanos e europeus (jornais nacionais, emissoras, imprensa de negócios e
  de tecnologia);
- jornais e portais regionais brasileiros de todas as macrorregiões, além das agências de notícias
  dos governos estaduais e dos tribunais estaduais (TJs, TCEs), marcados com o seu `state`;
- edições em inglês da Ásia-Pacífico, da China, de Hong Kong, do Japão, da Índia, da Coreia, de
  Taiwan, do Sudeste Asiático e da Austrália, além dos bancos centrais da região
  (`sources/apac.yaml`; veículos com paywall, como Nikkei Asia, SCMP e AFR, entram só com manchete
  e lide);
- imprensa asiática nos próprios idiomas: japonês, chinês (continente, Taiwan e Hong Kong) e coreano
  (`sources/asia-east.yaml`), e hindi, indonésio, vietnamita, tailandês, malaio e filipino, além de
  mais veículos em inglês desses países e de Singapura (`sources/asia-south-southeast.yaml`). Os
  dois têm imprensa geral, de negócios e de tecnologia, os feeds oficiais que existem e redações que
  escrevem de fora, como BBC, DW e RFI. A mídia controlada pelo Estado ou por um partido leva
  `spectrum: official`, com um `note` que diz quem a controla;
- Oceania: imprensa nacional e estadual da Austrália, notícias de negócios e da ASX, o RBA e
  comunicados do governo, jornais, emissoras e comunicados do Beehive da Nova Zelândia, e veículos e
  fontes oficiais do Pacífico, de Fiji, Samoa, Tonga e Ilhas Salomão (`sources/oceania.yaml`; as
  entradas australianas e neozelandesas de `sources/apac.yaml` também alimentam a região);
- veículos em inglês do Oriente Médio e da África, do Golfo, de Israel, do Irã, da Turquia, do
  Egito, da África do Sul, da Nigéria e do Quênia, imprensa de fintech e de startups e o Banco
  Central do Quênia (`sources/mea.yaml`; veículos com paywall, como Haaretz e Al-Monitor, entram só
  com manchete e lide);
- a mesma região nos próprios idiomas, direcionada aos perfis `mea-*` e aos temas: Turquia
  (`sources/turkey.yaml`); Israel em hebraico, os territórios palestinos, Jordânia, Líbano e as
  emissoras pan-árabes (`sources/middle-east.yaml`); Arábia Saudita, Emirados e Catar
  (`sources/gulf.yaml`); Egito, Marrocos, Tunísia e Argélia em árabe e francês
  (`sources/north-africa.yaml`); Senegal, Costa do Marfim, Camarões, RD Congo, Etiópia, Gana,
  Tanzânia, Angola e Moçambique em francês, amárico, inglês, suaíli e português, com o banco
  central regional e reguladores (`sources/africa.yaml`). A mídia estatal leva
  `spectrum: official`, e a `note` diz quem é dono ou financia um veículo próximo de um governo ou
  de um partido. Os grandes veículos que recusam acesso automatizado aparecem como `blocked`;
- Bálcãs Ocidentais, Grécia e Chipre: imprensa nacional em grego, sérvio, bósnio, macedônio e
  albanês, veículos em inglês, imprensa de negócios e os feeds oficiais que existem (banco central,
  instituto de estatística, governo) de Sérvia, Bósnia e Herzegovina, Montenegro, Macedônia do
  Norte, Albânia, Kosovo, Grécia e Chipre, direcionados aos perfis `eu-*`
  (`sources/europe-southeast.yaml`; Kathimerini e Phileleftheros entram só com manchete e lide);
- imprensa nacional e regional da Espanha, de Portugal, de Andorra, da Irlanda e do Reino Unido (em
  espanhol, catalão, português europeu e inglês), além do ONS, da FCA, do HM Treasury, do GOV.UK e
  do governo português (`sources/europe-iberia-uk.yaml`; veículos com paywall, como New Statesman,
  entram só com manchete e lide);
- imprensa em francês, italiano, alemão e holandês, bancos centrais, institutos de estatística e
  comunicados de governo da França, Bélgica, Luxemburgo, Suíça, Mônaco, Itália, Malta, San Marino e
  Vaticano (`sources/europe-fr-it.yaml`; veículos com paywall, como Le Temps, Corriere della Sera e
  Tages-Anzeiger, entram só com manchete e lide);
- imprensa nacional, veículos de negócios, bancos centrais e institutos de estatística da Europa
  Central e do Leste, de Polônia, Tchéquia, Eslováquia, Hungria, Romênia, Bulgária, Eslovênia,
  Croácia, Ucrânia e Moldávia, além de veículos bielorrussos independentes no exílio, cada um no
  próprio idioma (`sources/europe-central-east.yaml`, direcionados aos perfis `eu-*`);
- veículos nórdicos e bálticos da Dinamarca, Suécia, Noruega, Finlândia, Islândia, Estônia, Letônia
  e Lituânia nas línguas locais, além de edições em inglês, com bancos centrais e institutos de
  estatística onde existe feed (`sources/europe-nordic-baltic.yaml`, direcionados aos perfis
  `eu-*`; jornais com paywall, como Dagens Nyheter, Aftenposten e Helsingin Sanomat, entram só com
  manchete e lide);
- imprensa em alemão e holandês da Alemanha, Áustria, Liechtenstein e Países Baixos, além do
  Bundesbank, do DNB, do CBS, da FMA Austria e de comunicados de governo
  (`sources/europe-de-nl.yaml`; veículos com paywall, como manager magazin, Die Presse e De
  Telegraaf, entram só com manchete e lide);
- veículos canadenses em inglês e francês: jornais e emissoras nacionais, os grandes do Quebec e
  das províncias, imprensa de negócios e de tecnologia, além do Bank of Canada, do Statistics Canada
  e de comunicados dos governos federal e provinciais (`sources/canada.yaml`; veículos com paywall,
  como The Globe and Mail e Le Devoir, entram só com manchete e lide);
- imprensa regional de tecnologia e startups: veículos nacionais de tecnologia da Europa nas línguas
  locais e veículos de tecnologia e startups da América Latina, do Canadá, da Austrália e da Nova
  Zelândia, direcionados aos perfis de tecnologia e de startups, e a imprensa de startups
  australiana e neozelandesa também a `oceania-economy` (`sources/tech-regional.yaml`;
  InnovationAus entra só com manchete e lide);
- dados oficiais de bancos centrais, institutos de estatística e reguladores;
- jornais de referência, imprensa econômica, bancos centrais e institutos de estatística da América
  Latina, de Argentina, México, Chile, Colômbia, Peru e Uruguai, além de veículos regionais
  (`sources/latam.yaml`);
- mais veículos e fontes oficiais do México, além de imprensa nacional e fontes oficiais da América
  Central (Guatemala, Belize, Honduras, El Salvador, Nicarágua, Costa Rica, Panamá) e do Caribe
  (Cuba, República Dominicana, Porto Rico, Jamaica, Haiti, Trinidad e Tobago), direcionados aos
  perfis `latam-*` (`sources/latam-central.yaml`);
- o resto da América do Sul: Venezuela, Equador, Bolívia, Paraguai, Guiana (em inglês) e Suriname
  (em holandês), com mais veículos argentinos, chilenos, colombianos, peruanos e uruguaios e as
  fontes oficiais que publicam feed, direcionados aos perfis `latam-*`
  (`sources/latam-south.yaml`);
- veículos de esporte do Brasil, dos EUA e da Europa (`sources/sports.yaml`), além de América
  Latina, Canadá, Austrália e Nova Zelândia, ligas nacionais europeias, tênis, ciclismo e
  automobilismo (`sources/sports-world.yaml`);
- veículos de ciência, saúde, clima e energia, cultura e startups/VC, brasileiros e globais
  (`sources/topics.yaml`), e imprensa de cibersegurança, defesa, espaço, commodities e
  agricultura, automóveis, games, cinema, TV e música, e viagens (`sources/topics-2.yaml`);
- imprensa setorial, tribunais e agências do Brasil para agronegócio, energia e infraestrutura,
  justiça e mercado imobiliário (`sources/br-topics.yaml`);
- comunidades.

O status atual de cada fonte está em [`docs/sources-report.md`](../sources-report.md).

## Como adicionar uma fonte

**O jeito rápido: passe o site para o Herald.**

```bash
uv run herald sources add https://www.nexojornal.com.br https://example.com/feed/
```

Para cada URL, o Herald:
1. encontra o feed (a própria URL, o autodiscovery de RSS da página e, depois, caminhos comuns como
   `/feed`);
2. confere o robots.txt e recusa fontes que não permitem o acesso ou que já estão no catálogo;
3. lê as manchetes mais recentes.

Em seguida, o provedor de IA configurado (`ai.scoring`) propõe:
- o nome e o país;
- o `tier`;
- o `paywall`;
- o `route` (só ids de categorias que existem; senão, `auto`);
- o arquivo do catálogo.

Você vê a entrada e confirma antes que ela seja acrescentada. `--yes` pula a pergunta e `--file`
escolhe o arquivo do catálogo. Sem provedor de IA, a entrada recebe valores padrão tirados do feed,
para você editar à mão. Uma sugestão de `paywall: true` vem com uma nota pedindo que você confira.

**À mão:** ponha uma entrada no arquivo que fizer mais sentido:

```yaml
- id: my-outlet
  name: My Outlet
  site: https://myoutlet.com.br
  type: rss
  feed_url: https://myoutlet.com.br/feed/   # optional: the validator can discover it from `site`
  status: unchecked
  tier: 2                       # 1 always fetched, 2 capped harder, 3 disabled by default
  paywall: false                # true: headline + lede + metadata only, never the article page
  lang: pt-BR
  state: RS                     # optional: Brazilian UF, for `sources.states`
  route: [br-markets, br-economy]   # fixed profile, list of candidates, or "auto"
```

Depois, valide a entrada:

```bash
uv run herald sources validate --only my-outlet
```

O `--only` aceita uma lista separada por vírgulas (`--only my-outlet,other-outlet`) e pode ser
repetido. Um id que não está no catálogo para o comando com um erro que o nomeia (código de saída
2) antes de qualquer busca.

O validador faz três coisas:
- encontra o feed quando só o `site` está preenchido;
- confere se o feed está no ar e atualizado, e se dá para ler as datas dele (um feed sem elas fica
  `no_feed`, já que uma execução descartaria todos os itens, a não ser que a fonte defina
  `allow_undated`);
- grava o `status` (`ok`, `no_feed`, `dead`, `scrape_needed`, `blocked`, `unchecked`) e atualiza o
  `docs/sources-report.md`.

Só as fontes `ok` e `unchecked` dentro de `sources.max_tier` são buscadas.

Os resultados são gravados no próprio arquivo: só mudam os campos que pertencem ao validador
(`status`, `feed_url`, `checked_at`, `last_item_at` e a `note` dele), e comentários, ordem das chaves
e aspas ficam como você escreveu. A `note` só é substituída quando o status muda ou quando a entrada
não tem nenhuma, então a nota que você escreveu numa fonte cujo status se mantém é preservada. As
entradas marcadas com `pinned: true` mantêm o status e a nota que vieram de pesquisa (só o
`checked_at` muda); quando uma fonte fixada volta a validar como `ok`, o comando a lista para você
revisar a nota e tirar o `pinned` à mão.

Quando um arquivo do catálogo ou o relatório não pode ser gravado, como na imagem Docker publicada,
em que `/app/sources` é somente leitura, o comando ainda confere e registra cada fonte, imprime
`results not saved to <file>` (ou `report not saved to <file>`) e sai com 0. Monte a sua própria
pasta `sources/`, ou rode a partir de um clone, para guardar os resultados.

**Bancos centrais e institutos de estatística sem feed.** Muitos sites oficiais publicam um feed que
o autodiscovery não encontra: uma página índice de RSS (`/rss-feeds/`, `rss_eng`), canais em inglês
ou um canal de comunicados à imprensa. Confira esses primeiro; Norges Bank, CNB, GUS, KSH, INE
Portugal e Statistics Iceland foram encontrados assim. Os demais ficam como `scrape_needed` ou
`no_feed`, com uma nota. O Herald não faz scraping deles por padrão: as decisões de juros de um
banco central chegam mesmo assim à seção Agenda do briefing pela agenda `central_banks` (os bancos
nacionais da zona do euro, pela `ecb`), e os institutos que têm um iCalendar oficial chegam a ela
pelos próprios provedores de agenda (veja [Configuração](configuration.md#ajustando-o-conteúdo)).

## Fontes em qualquer idioma

Uma fonte pode estar em qualquer idioma: defina o `lang` dela (`es`, `fr`, `de`, `pl`, `sv`, ...) e
o briefing continua sendo escrito nos idiomas de `output.languages`. Nada no pipeline a rebaixa por
não estar em português ou em inglês:
- o modelo de embeddings padrão é multilíngue, então o pré-filtro associa o item a uma categoria
  pelo significado; as palavras-chave da categoria só dão impulso a itens nos idiomas em que foram
  escritas (`keyword_languages` no front matter do perfil), e não bater com elas não conta contra
  os outros idiomas;
- a mesma notícia em dois idiomas cai no mesmo grupo quando as manchetes são traduções próximas, com
  os mesmos nomes ou números, e a etapa de fusão por LLM junta coberturas entre idiomas mais
  distantes;
- o prompt da nota julga o que o item relata, nunca o idioma dele;
- manchetes em escritas sem espaço entre as palavras (chinês, japonês, tailandês) e em coreano são
  comparadas por pares de caracteres, e um termo da watchlist é encontrado dentro do texto corrido;
- feeds em codificações antigas (Shift_JIS, EUC-KR, GB2312, Big5) são lidos, inclusive os caracteres
  que esses nomes deixam de fora.

O modelo padrão é mais fraco em coreano e pode tomar manchetes sem relação pela mesma notícia. Por
isso, dois itens da mesma edição em chinês, japonês ou coreano só se juntam quando as manchetes
também têm alguns caracteres em comum.

Dois idiomas do catálogo, amárico e suaíli, não estão entre os que o modelo padrão aprendeu. Os
itens deles ficam sem embedding: um `route` fixo e as palavras-chave os direcionam, e só manchetes
com as mesmas palavras caem no mesmo grupo, até a etapa de fusão por LLM.

Árabe, hebraico e turco são comparados sem as variantes de grafia (hamza, sinais de vogal, algarismos
arábico-índicos, i com e sem pingo), e um termo da watchlist em árabe ou hebraico também é encontrado
com "e", "em", "para" ou "o" colado nele.

Sem embeddings (`embeddings.provider: "none"`), só as palavras-chave direcionam os itens, então dê
um `route` fixo a uma fonte em língua estrangeira.

Uma fonte `auto` chega às categorias que cruzam regiões (`global` e `topics`) e, entre as
regionais, só às da própria região, que vem do `country` dela: a notícia de um veículo espanhol
nunca cai em Mercados Brasil, e uma instalação que só acompanha categorias brasileiras nem coleta
essa fonte. Uma fonte `auto` sem `country` só chega às categorias que cruzam regiões. Um `route`
fixo vai para onde diz, seja qual for o país.

## Acompanhe o seu estado

As fontes regionais e estaduais têm uma tag `state` (uma UF, como `RS`). Defina `sources.states` no
config.json, por exemplo `"states": ["RS", "SC"]`, e o Herald busca as fontes marcadas desses
estados (incluindo os portais locais de tier 3) e pula as fontes marcadas de todos os outros
estados. Fontes sem a tag não são afetadas. O padrão, `[]`, mantém todos os estados dentro de
`max_tier`.

## Fontes que param de funcionar

Alguns feeds falham de vez em quando (limites de acesso, timeouts); isso é ruído. O
`herald sources health` lê o resultado de cada fonte nas últimas execuções e as separa em
saudáveis, instáveis (alguns erros), silenciosas (nunca trouxeram nenhum item) e mortas (erro em
cada uma das últimas 5 execuções). O relatório da execução cita as fontes mortas numa linha
`health`. `--apply` as marca como `dead` no catálogo, para que deixem de ser buscadas; as entradas
fixadas ficam como estão, e o `herald sources validate` traz uma fonte de volta quando ela voltar a
funcionar.

## Plugins e opções

**Opções úteis de RSS** (em `options:`):
- `feeds`: URLs de feeds extras da mesma fonte;
- `timezone`: para datas sem indicação de fuso;
- `date_format`: o formato `strptime` de um feed cujas datas não seguem nenhum padrão, como
  `'%d.%m.%Y %H:%M:%S'`;
- `url_date`: para feeds sem datas cujos links trazem uma: uma expressão regular cujo primeiro
  grupo é a data, lida com `date_format`;
- `allow_undated`: para feeds cujos itens não têm data.

Datas com meses em português ou francês ou com algarismos arábico-índicos são lidas sem opção
nenhuma. Um feed datado só no calendário islâmico (Hijri) conta como feed sem datas legíveis.

Uma notícia datada só pelo dia (sem horário, ou 00:00), num feed ou numa página `html_list`, conta
como publicada no fim daquele dia, ou agora se o dia ainda não acabou, então uma que saiu depois da
sua execução diária ainda chega à seguinte.

**Sites sem feed** usam `html_list` com seletores CSS:

```yaml
  type: html_list
  options:
    list_url: https://portal.febraban.org.br/
    item: article.fbr-card
    title: .fbr-card__title
    date: time.fbr-card__date
    date_format: '%d/%m/%Y'
```

**Tipos de plugin:**
- Feeds e páginas: `rss` (com extração do texto completo nas fontes sem paywall), `html_list`.
- Comunidades: `hackernews`, `lobsters`, `reddit` (API OAuth oficial), `github_trending`,
  `github_releases`, `google_news`, `gdelt`.
- Dados oficiais: `bcb_focus`, `bcb_sgs`, `bcb_copom`, `bcb_normativos`, `ibge_releases`,
  `camara`, `senado`, `cvm_filings`, `sec_edgar`, `fred`, `federal_register`, `congress`.

O Herald respeita o robots.txt e os limites de acesso em cada redirecionamento e envia um
User-Agent descritivo. Nunca passa de um paywall. Fontes que recusam acesso automatizado são
marcadas como `blocked` e deixadas de lado.

O GDELT pede no máximo uma requisição a cada 5 segundos. Todas as fontes `gdelt` de uma execução
dividem uma única fila de requisições: elas saem uma por vez, com 6 segundos de intervalo, a
checagem do robots.txt conta como uma requisição dessa fila, e um 429 espera o `Retry-After` antes
de uma nova tentativa limitada. O GDELT também restringe alguns endereços (servidores movimentados
ou compartilhados) abaixo desse limite; neles, as fontes `gdelt` continuam falhando com HTTP 429, e
o `herald sources health` acaba apontando-as como mortas. Por isso `gdelt-br` e `gdelt-us` são tier
3, desligadas por padrão; para testá-las no seu endereço, inclua-as em `sources.enable` no
config.json: `"enable": ["gdelt-br", "gdelt-us"]`.

## Credenciais de API opcionais

| Variável | O que libera |
|---|---|
| `FRED_API_KEY` | Séries do FRED, além das datas de divulgação do BLS/BEA na seção Agenda |
| `CONGRESS_API_KEY` | Projetos de lei do Congresso dos EUA |
| `SEC_USER_AGENT` | Formulários 8-K da SEC (precisa conter os seus dados de contato, como a SEC exige) |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | Reddit pela API oficial |
| `GITHUB_TOKEN` | Limites de acesso maiores na API do GitHub |

Sem elas, as fontes afetadas são puladas, o que não é um erro. O log traz uma linha por plugin e
motivo:

```text
reddit: 6 sources skipped, missing configuration: REDDIT_CLIENT_ID/REDDIT_CLIENT_SECRET not set
```

O relatório da execução as lista com o motivo em `skipped sources (not errors)`, e o
`herald sources health` nunca as conta nem as marca como mortas.
