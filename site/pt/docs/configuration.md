# Configuração

As categorias que você segue, como o briefing é dimensionado e ajustado, e cada seção do
`config.json`. A instalação e a configuração inicial estão em [Primeiros passos](getting-started.md).

## Categorias

Uma categoria é um tema numa região, por exemplo "Mercados Brasil" ou "Política Europa", ou um
tema acompanhado em várias regiões, como "Ciência", com fontes brasileiras e globais. Cada uma é um
perfil em `profiles/` com suas próprias regras de relevância e sua rubrica de nota. São 52:

| Região | Categorias |
|---|---|
| Brasil | `br-markets`, `br-economy`, `br-politics`, `br-regulatory`, `br-fintech`, `br-tech-startups`, `br-agro`, `br-energy-infra`, `br-real-estate`, `br-justice`, `br-sports` |
| América Latina | `latam-economy`, `latam-politics`, `latam-tech`, `latam-sports` |
| Estados Unidos | `us-markets`, `us-economy-fed`, `us-politics`, `us-regulatory`, `us-sports` |
| Europa | `eu-markets`, `eu-economy`, `eu-politics`, `eu-regulatory`, `eu-sports` |
| Ásia-Pacífico | `apac-economy`, `apac-tech`, `apac-politics` |
| Oceania | `oceania-politics`, `oceania-economy`, `oceania-sports` |
| Oriente Médio e África | `mea-geopolitics`, `mea-economy`, `mea-fintech` |
| Canadá | `ca-politics`, `ca-economy` |
| Global | `global-tech-ai`, `global-fintech-crypto`, `global-macro` |
| Temas | `science`, `space`, `health`, `climate-energy`, `commodities-agri`, `cybersecurity`, `defense`, `autos-mobility`, `culture`, `entertainment`, `games`, `travel`, `startups-vc` |

Mude quando quiser:

```bash
herald categories list                  # all categories, [x] = followed (--lang en for English names)
herald categories add sports            # add the five sports categories
herald categories remove us-sports
herald categories set br eu-politics    # replace the whole selection
```

Onde um id de categoria é aceito, você também pode usar:
- o número mostrado por `list`;
- uma região: `br`, `latam`, `us`, `eu`, `apac`, `oceania`, `mea`, `ca`, `global` (todas as
  categorias da região, inclusive a de esportes, como `br-sports`);
- `topics` (as 13 categorias de temas);
- `sports` (as cinco categorias de esportes);
- `all`.

Fontes de categorias que você não segue nem chegam a ser buscadas, então uma seleção menor também
significa uma execução mais rápida. A configuração de exemplo segue as 13 categorias de negócios e
política, sem América Latina, Europa, Ásia-Pacífico, Oceania, Oriente Médio e África, Canadá, temas
ou esportes.

Uma categoria também pode sair no seu próprio horário, como esportes às 07:00 e o resto às 06:15:
`herald schedule set br-sports 07:00` ([Horários por categoria](scheduling.md#horários-por-categoria)).

## Ajustando o conteúdo

Os **perfis** ficam em `profiles/*.md`. Cada um tem:
- front matter YAML: palavras-chave do pré-filtro, exclusões, uma descrição usada na similaridade
  por embeddings, a nota de corte e os limites de itens. `keyword_languages` (padrão `[en, pt]`)
  lista os idiomas em que as palavras-chave estão escritas; itens em outros idiomas são comparados
  pelo sentido, em vez de serem penalizados por não terem as palavras-chave. `goes_to` traça a
  linha com as categorias vizinhas: cada entrada cita outra categoria e as notícias que são dela.
  Só vale quando você segue as duas e o item recebe nota nas duas, então quem segue uma só não
  perde nada;
- um corpo com as seções `# Relevant`, `# Ignore`, `# Scoring rubric (0–10)` e `# Output`. A
  rubrica decide o que o modelo considera importante.

Ajustes de `threshold` e `max_items` por perfil vão no `config.json`.

**Quantas notícias, e de quais categorias.** O tamanho do briefing acompanha as categorias que você
segue. Com `digest.max_items: "auto"` (o padrão) você recebe duas vagas por categoria, entre 20
e 50: 50 com 25 categorias ou mais, 20 com dez ou menos. Ponha um número no lugar para fixar o tamanho. As vagas
são preenchidas nesta ordem:
1. A mesma notícia vinda de vários veículos, mesmo em idiomas diferentes, vira uma entrada só, que
   lista todos os veículos. O modelo de nota decide isso uma vez antes de as vagas serem
   preenchidas e mais uma vez sobre os textos redigidos; uma fusão nesse ponto deixa o briefing
   com uma notícia a menos.
2. Cada categoria que você segue ganha `digest.min_per_category` vagas (padrão 1), se tiver uma
   notícia acima da sua nota de corte.
3. As vagas restantes vão para as maiores notas, até o `max_items` de cada categoria.

Os perfis que vêm com o Herald são as 52 categorias listadas em
[Categorias](#categorias). Para adicionar uma categoria, crie um arquivo de perfil com uma região em
`category:` (`brazil`, `latam`, `us`, `europe`, `apac`, `oceania`, `mea`, `canada`, `global`, `topics`). Depois, inclua-a em `digest.section_order` e
em um grupo do digest.

As **watchlists** no `config.json` cobrem tickers da B3 e dos EUA, empresas, pessoas e
palavras-chave. Os itens que batem com elas sempre chegam à etapa de nota. Tickers
só são encontrados em maiúsculas, porque muitos também são palavras (`NU` é "agora" em holandês e
sueco); o mesmo vale para qualquer termo de uma ou duas letras escrito em maiúsculas. O resto é
encontrado sem diferenciar maiúsculas nem acentos. As watchlists também
decidem de quais empresas o Herald busca fatos relevantes da CVM e 8-Ks da SEC.

**Seção de agenda.** Ela cobre:
- Copom (datas da configuração, já que o BCB não tem API pública de calendário);
- Boletim Focus (às segundas, remarcado nos feriados da B3);
- divulgações do IBGE;
- FOMC;
- divulgações do BLS/BEA;
- decisões de juros de outros bancos centrais (`central_banks`, datas da configuração);
- divulgações do Reino Unido pela API do calendário de divulgações do ONS (`ons`: inflação ao
  consumidor, PIB, mercado de trabalho, vendas no varejo);
- divulgações de outros institutos de estatística que têm um calendário oficial, legível por
  máquina e sem chave (tabela abaixo);
- eventos manuais, como balanços.

`central_banks`, `ons` e os provedores de institutos de estatística vêm desligados por padrão;
adicione-os a `calendars.enabled`.

```json
"calendars": {
  "enabled": ["copom", "focus", "ibge", "fomc", "bls", "bea", "central_banks", "ons", "statcan", "earnings"],
  "copom_dates": ["2027-01-27", "2027-03-17"],
  "central_bank_dates": {"cnb": ["2027-02-04", "2027-03-25"], "boe": ["2027-02-04"]},
  "manual": [{"date": "2027-02-05", "country": "BR", "kind": "earnings", "title": "Itaú (ITUB4): 4Q26 results"}]
}
```

Nenhum desses bancos centrais publica o calendário de decisões num formato legível por máquina,
então copie as datas da página oficial. Cada evento leva um link de volta para ela. Ids
desconhecidos fazem o provedor falhar (o erro aparece no relatório da execução), em vez de serem
adivinhados.

| Id | Banco | Calendário oficial |
|---|---|---|
| `banxico` | Banco de México | [Anuncios de política monetaria](https://www.banxico.org.mx/publicaciones-y-prensa/anuncios-de-las-decisiones-de-politica-monetaria/anuncios-politica-monetaria-t.html) |
| `bcch` | Banco Central de Chile | [Calendario de Política Monetaria y Financiera](https://www.bcentral.cl/web/banco-central/noticias-y-publicaciones/prensa/calendario-de-politica-monetaria-y-financiera) |
| `banrep` | Banco de la República (Colômbia) | [Calendario Junta Directiva](https://www.banrep.gov.co/es/calendario-junta-directiva) |
| `bcrp` | Banco Central de Reserva del Perú | [bcrp.gob.pe](https://www.bcrp.gob.pe/) (calendário nas suas *Notas Informativas*) |
| `boc` | Banco do Canadá | [Policy interest rate](https://www.bankofcanada.ca/core-functions/monetary-policy/key-interest-rate/) |
| `rba` | Reserve Bank of Australia | [Board meeting schedules](https://www.rba.gov.au/schedules-events/board-meeting-schedules.html) |
| `rbnz` | Reserve Bank of New Zealand | [OCR decision dates](https://www.rbnz.govt.nz/news-and-events/how-we-release-information/ocr-decision-dates-and-financial-stability-report-dates-to-feb-2028) |
| `boe` | Banco da Inglaterra | [Upcoming MPC dates](https://www.bankofengland.co.uk/monetary-policy/upcoming-mpc-dates) |
| `riksbank` | Sveriges Riksbank | [Calendar](https://www.riksbank.se/en-gb/press-and-published/calendar/) |
| `norges_bank` | Norges Bank | [Monetary policy meetings](https://www.norges-bank.no/en/topics/Monetary-policy/Monetary-policy-meetings/) |
| `snb` | Banco Nacional Suíço | [Time schedule](https://www.snb.ch/en/services-events/digital-services/event-schedule) |
| `nbp` | Narodowy Bank Polski | [Schedule of MPC meetings](https://nbp.pl/en/monetary-policy/schedule-of-mpc-meetings) |
| `cnb` | Banco Nacional Tcheco | [Bank Board](https://www.cnb.cz/en/about_cnb/bank-board/) |
| `mnb` | Magyar Nemzeti Bank | [The Monetary Council](https://www.mnb.hu/en/monetary-policy/the-monetary-council) |
| `bnr` | Banca Națională a României | [NBR Board meetings calendar](https://www.bnr.ro/en/2528-nbr-board-meetings-calendar) |
| `ecb` | Banco Central Europeu | [Meetings of the Governing Council](https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html) |
| `cbi` | Banco Central da Islândia | [Monetary Policy Committee](https://www.cb.is/monetary-policy/monetary-policy-committee) |
| `nbu` | Banco Nacional da Ucrânia | [Schedule of Board meetings on monetary policy](https://bank.gov.ua/en/monetary/schedule) |
| `bccr` | Banco Central de Costa Rica | [Calendario de reuniones de política monetaria](https://www.bccr.fi.cr/cr/es/politica-monetaria/informes-y-comunicados-sobre-politica-monetaria/calendario-politica-monetaria.html) |

`ecb` cobre todos os bancos centrais nacionais da zona do euro (por exemplo Banque de France,
Bundesbank, Banca d'Italia, Banco de Portugal, OeNB e os bancos centrais bálticos): eles não tomam
decisões de juros próprias. Ficaram de fora:

- BCRA (Argentina): hoje opera um regime de agregados monetários e não publica calendário de
  decisões de juros;
- Danmarks Nationalbank: move os juros junto com o BCE por causa da paridade da coroa, sem
  calendário próprio;
- os bancos centrais de Montenegro, Kosovo e El Salvador: não têm taxa básica própria (euro ou
  dólar);
- Banco Nacional da Sérvia, Banco da Albânia, NBRM (Macedônia do Norte), BCU (Uruguai), BCP
  (Paraguai), Banguat, BCH (Honduras) e Banco Central de la República Dominicana: não foi possível
  verificar uma página oficial de calendário (vários anunciam só a próxima reunião ou bloqueiam
  clientes automatizados). Se precisar delas, adicione as datas como eventos em `calendars.manual`.

Os provedores de institutos de estatística ficam só com as divulgações principais: inflação ao
consumidor, PIB, mercado de trabalho e vendas no varejo.

| Id | Instituto | Feed oficial |
|---|---|---|
| `ons` | Office for National Statistics (Reino Unido) | [Release calendar API](https://api.beta.ons.gov.uk/v1/search/releases) (JSON) |
| `statcan` | Statistics Canada | [Key indicators schedule](https://www.statcan.gc.ca/en/developers/schedule-key_indicators-eng-json) (JSON); os horários são os das 08:30 (hora do leste) do The Daily |
| `ine_es` | INE (Espanha) | [Statistics availability calendar](https://www.ine.es/en/daco/daco41/calen_ics_en.htm) (iCalendar) |
| `ine_pt` | INE (Portugal) | [Releases calendar](https://www.ine.pt/xportal/xmain?xpid=INE&xpgid=ics_feeds&xlang=EN) (iCalendar, títulos em inglês) |

Ainda não há provedor para estes institutos, porque não se encontrou para eles nenhum calendário de
divulgações oficial, legível por máquina, sem chave e permitido pelo robots.txt:

- ABS (Austrália), Stats NZ, INEGI (México, PDF anual);
- SCB (Suécia), SSB (Noruega), FSO (Suíça);
- Insee (França), CBS (Países Baixos);
- Destatis (Alemanha): um download `.ics` por divulgação, sem feed para assinar;
- Istat (Itália): seus feeds iCalendar ficam em `google.com/calendar`, que o robots.txt
  bloqueia;
- GUS (Polônia) e KSH (Hungria): só calendários de divulgações em HTML (os feeds de notícias deles
  estão no catálogo);
- CZSO (Tchéquia): os links de iCalendar do site dele respondem 404 (conferido em 2026-12-24);
- INE Chile, DANE (Colômbia), INEI (Peru): só calendários em HTML (o RSS do calendário do DANE
  lista eventos passados e está desatualizado);
- INS (Romênia): a cadeia de certificados TLS do site não passa na verificação, então nada pode
  ser buscado.

Se precisar delas, adicione as datas como eventos em `calendars.manual`.

**Política** usa veículos de todo o espectro. Cada fonte de política tem um rótulo `spectrum`, e
cada execução informa a mistura de rótulos entre as notícias candidatas e as selecionadas. As
entradas trazem os fatos comuns à cobertura e atribuem as afirmações a quem as fez.

**Textos de agência** são detectados pela assinatura e reunidos numa notícia só, com o crédito da
agência (Agência Brasil, Estadão Conteúdo, Folhapress, Reuters, AP, Bloomberg, AFP, EFE).

## Idiomas de saída

O Herald escreve o briefing em cada idioma listado em `output.languages`. O padrão é português do
Brasil e inglês; há suporte a doze idiomas:

| Código | Idioma |
|---|---|
| `pt-BR` | Português do Brasil |
| `en` | Inglês |
| `es` | Espanhol |
| `fr` | Francês |
| `it` | Italiano |
| `de` | Alemão |
| `nl` | Holandês (beta) |
| `pl` | Polonês (beta) |
| `tr` | Turco (beta) |
| `id` | Indonésio (beta) |
| `ja` | Japonês (beta) |
| `ko` | Coreano (beta) |

Os idiomas marcados como beta não foram revisados por falantes nativos: os rótulos, os nomes das
categorias e as respostas do bot podem soar estranhos em alguns pontos. Correções são bem-vindas nas
[issues](https://github.com/felipebossolani/herald/issues).

```json
"output": { "languages": ["pt-BR", "en", "es"], "primary": "pt-BR" }
```

- `herald config set languages pt-BR en es` grava as duas chaves (o primeiro código é o
  `primary`) e dá a todo canal em `notifiers` os mesmos `languages`; para mandar menos idiomas a
  um canal, edite o `languages` dele depois. Os códigos são conferidos antes de qualquer gravação.
- Códigos desconhecidos são rejeitados ao carregar a configuração, tanto em `output.languages`
  quanto no `languages` de cada notifier.
- `primary` é o idioma de um notifier sem `languages` e o idioma reserva do bot. Se ficar de fora,
  vale o primeiro idioma da lista; se for definido, precisa ser um deles.
- O modelo de redação escreve todos os idiomas de uma notícia numa chamada só. O Herald só divide
  o trabalho em várias chamadas quando os idiomas não cabem no orçamento de saída
  (`ai.enrichment.max_tokens`, cerca de 1.200 tokens por idioma, com folga para o
  raciocínio, 1.800 para polonês e turco e 2.400 para japonês e coreano). O
  relatório da execução mostra os idiomas e as chamadas de redação por notícia
  (`output  pt-BR, en, es  (1 enrichment call per story)`); cada idioma extra soma tokens de saída
  à linha de custo `enrichment`.
- Cada idioma tem seu próprio arquivo (`data/briefings/<date>.<lang>.md`), sua página no site e
  seus feeds. Os canais escolhem os deles com `languages`; os assinantes do email e do bot escolhem
  os próprios.
- Títulos de seção, datas, nomes de categoria e de região, o rodapé do email, as notificações push
  e as respostas do bot são traduzidos em `src/herald/i18n.py`; os nomes das categorias ficam em
  `names`, em cada perfil.

## Referência da configuração

`config.json` mais `.env`. Qualquer string pode referenciar variáveis de ambiente como `${VAR}` ou
`${VAR:-default}`, para que os segredos fiquem fora do `config.json`. O schema completo, com os
padrões, está em `src/herald/config.py`.

| Seção | Controla |
|---|---|
| `window_hours`, `timezone`, `schedule` | Janela de tempo, horário local (um nome IANA; `herald config set timezone Europe/Lisbon` confere e grava), pular feriados da B3/NYSE (`skip_non_business_days`, `market_calendar`); os horários de entrega do `run --scheduled`: `time` (o padrão, HH:MM), `days` (dias da semana do cron, todo dia quando ausente) e `categories` (o horário próprio de cada categoria), geridos pelo `herald schedule` ([Agendamento](scheduling.md#cron)) |
| `sources` | Arquivos do catálogo, `max_tier`, listas para ligar e desligar fontes, `states` a seguir, limites por tier, limites de acesso (`rate_limit`: `per_host_interval_s`, `per_host_concurrency`, `timeout_s` e `max_concurrency`, o número de fontes buscadas ao mesmo tempo e o tamanho do pool de conexões, padrão 64) |
| `profiles` | As categorias que você segue (`enabled`, gerenciado por `herald init` / `herald categories`); ajustes de `threshold`/`max_items` por categoria; `dir`, a pasta com os perfis das categorias (padrão `profiles`, relativa à pasta do arquivo de configuração; se ela não existir ou estiver vazia, `herald init` e `herald categories` param com um erro que mostra o caminho resolvido) |
| `watchlists` | Tickers, empresas, pessoas, palavras-chave; documentos da CVM/SEC |
| `prefilter`, `embeddings`, `cluster`, `routing` | A etapa barata de relevância e o agrupamento; `embeddings.threads`, as threads de CPU do modelo local (padrão: as CPUs que o Herald pode usar, no máximo 4 quando nenhum limite de CPU de contêiner está visível; a linha de log `embeddings: loading` diz quantas e por quê). Ponha o número de CPUs da máquina quando o limite fica oculto, como 2 numa VPS LXC de 2 CPUs ou no Docker dentro de um contêiner, ou mais numa máquina grande. Numa máquina compartilhada com outros trabalhos (serviços, runners de CI), ponha metade desse padrão (`2` com 4 CPUs ou mais, `1` com 2 ou 3), para que uma execução não sufoque esses trabalhos |
| `ai.scoring`, `ai.enrichment`, `ai.pricing` | Provedores, modelos, tabela de preços para o relatório de custo |
| `digest` | Tamanho do briefing (`max_items`, `"auto"` por padrão), mínimo por categoria (`min_per_category`), ordem das seções (`section_order`; a chave antiga `profile_order` ainda funciona, mas registra um aviso de descontinuação), grupos Brasil/América Latina/EUA/Europa/Ásia-Pacífico/Oceania/Oriente Médio e África/Canadá/global/temas/esportes (com limites opcionais), diversidade |
| `output` | Idiomas do briefing (`["pt-BR", "en"]` por padrão; também `es`, `fr`, `it`, `de` e, em beta, `nl`, `pl`, `tr`, `id`, `ja`, `ko`) e o idioma principal ([acima](#idiomas-de-saída)) |
| `history` | Janela para não repetir notícias e retenção |
| `calendars` | Provedores da seção de agenda, datas do Copom e de outros bancos centrais, eventos manuais |
| `site` | Site HTML estático e feeds; `base_url` (a URL pública dele) liga os feeds e faz os eventos de webhook, o botão do WhatsApp e as notificações push apontarem para cada página; `feed_days` |
| `notifiers` | Canais de entrega ([Canais](channels.md)); `herald config set channels telegram slack` liga esses tipos e desliga todos os outros |
