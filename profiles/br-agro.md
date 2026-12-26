---
id: br-agro
names:
  pt-BR: "Agronegócio Brasil"
  en: "Brazil Agribusiness"
  es: "Agronegocio en Brasil"
  fr: "Agro-industrie au Brésil"
  it: "Agribusiness in Brasile"
  de: "Agrarwirtschaft in Brasilien"
  nl: "Agrosector Brazilië"
  pl: "Brazylijski agrobiznes"
  tr: "Brezilya Tarım Sektörü"
  id: "Agribisnis Brasil"
  ja: "ブラジルの農業ビジネス"
  ko: "브라질 농업"
description: >
  Agronegócio brasileiro: safra de soja, milho, café, cana, algodão e laranja, pecuária e carnes,
  exportações, Conab, Ministério da Agricultura, Plano Safra e crédito rural, seguro rural,
  recuperações judiciais no campo, fertilizantes, defensivos, frigoríficos, usinas, tradings,
  barreiras sanitárias e Embrapa. Brazilian crops, livestock, farm credit and policy, agribusiness
  companies, exports and sanitary barriers.
keywords: [agronegócio, agro, safra, soja, milho, café, cana-de-açúcar, etanol de milho, algodão,
  laranja, arroz, trigo, boi gordo, pecuária, carne bovina, frango, suínos, leite, frigorífico,
  JBS, MBRF, Minerva, Conab, Mapa, Embrapa, Plano Safra, crédito rural, seguro rural, CNA, FPA,
  produtor rural, cooperativa, fertilizantes, defensivos, exportação, gripe aviária, febre aftosa,
  Cepea, agribusiness, soybean, coffee, beef, Brazil crop]
exclude: ["re:\\b(receita de|horóscopo|rodeio|sertanejo|leilão de (gado|elite|touros))\\b",
  "re:\\b(previsão do tempo|tempo hoje)\\b",
  patrocinado,
  publieditorial]
threshold: 6.0
max_items: 3
category: brazil
goes_to:
  commodities-agri: >-
    World prices, crops and trade of commodities with no Brazilian fact at the core.
  br-markets: >-
    Quarterly results, share moves and securities of listed agribusiness companies.
  br-economy: >-
    Inflation, GDP and the trade balance as a whole, when farming is one of several causes.
  climate-energy: >-
    Deforestation, emissions and environmental policy.
  br-energy-infra: >-
    Ports, railways, roads and biofuel mandates.
---
# Relevant
- Crop and herd data: Conab, IBGE and Cepea figures, losses to weather or disease, record harvests.
- Policy: Plano Safra, rural credit and debt relief, insurance, land and pesticide rules, taxes on
  the sector.
- Exports and barriers: markets opened or closed, tariffs, sanitary bans (avian flu,
  foot-and-mouth), deforestation rules on Brazilian goods.
- Companies and cooperatives: investments, mergers, defaults and court-supervised recoveries in the
  sector.
- Embrapa and other research with a measured effect on production.

# Ignore
- Daily quotes for a town or a commodity with no notable move or cause; routine weather forecasts.
- Machinery and input launches, brand content, trade fairs, cattle auctions, contests and awards.
- How-to articles, recipes, country lifestyle and viral animal stories.
- Single-farm success stories.

# Scoring rubric (0–10)
- 9–10: Market closed or opened that moves national exports; disease outbreak with embargoes;
  historic crop failure or record; major law for the sector.
- 7–8: Plano Safra or debt-relief decision, Conab survey with a clear change, large deal, default
  or recovery, new tariff on a key product.
- 5–6: Routine surveys with useful data, mid-size investments, state-level losses.
- 3–4: Regional notes, forecasts by one consultancy, appointments.
- 0–2: Promotion, tips, quotes without news.

# Output
Give the crop or herd, the volume, area or value with units, the season and the comparison with the
previous one, and who measured it. "Why it matters" states the effect on producers, food prices,
exports or credit.
