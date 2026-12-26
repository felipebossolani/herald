---
id: commodities-agri
names:
  pt-BR: "Commodities e Agricultura"
  en: "Commodities & Agriculture"
  es: "Materias primas y agricultura"
  fr: "Matières premières et agriculture"
  it: "Materie prime e agricoltura"
  de: "Rohstoffe und Landwirtschaft"
  nl: "Grondstoffen en landbouw"
  pl: "Surowce i rolnictwo"
  tr: "Emtia ve Tarım"
  id: "Komoditas & Pertanian"
  ja: "商品市況・農業"
  ko: "원자재·농업"
description: >
  Commodities e agricultura no mundo: petróleo, gás, minério de ferro, cobre, lítio, ouro, soja,
  milho, trigo, café, açúcar, cacau, algodão, carnes e fertilizantes; safras, estoques, relatórios
  do USDA, decisões da OPEP, clima nas lavouras, frete marítimo, tarifas e barreiras ao comércio de
  alimentos. Global commodity supply, demand and prices: oil, metals, grains, soft commodities,
  livestock and fertilisers; crops, stocks, export bans and trade.
keywords: [commodities, petróleo, minério de ferro, cobre, ouro, soja, milho, trigo, café, açúcar,
  cacau, algodão, fertilizantes, safra mundial, estoques, OPEP, USDA, frete, commodity, crude,
  Brent, oil price, OPEC, natural gas, LNG, iron ore, copper, lithium, nickel, gold, rare earths,
  soybeans, corn, wheat, grain, coffee, sugar, cocoa, cotton, cattle, fertilizer, potash, harvest,
  crop, stocks, WASDE, export ban, FAO, drought]
exclude: ["re:\\b(recipe|receita de|gardening|jardinagem)\\b",
  "re:\\b(stocks? to buy|price prediction|technical analysis)\\b",
  sponsored,
  patrocinado]
threshold: 6.0
max_items: 3
category: topics
goes_to:
  br-agro: >-
    Brazilian crops, farm policy, agribusiness companies and exports.
  br-energy-infra: >-
    Brazilian oil, gas, mining logistics and power projects.
  climate-energy: >-
    Climate policy, emissions, renewables and power systems.
  global-macro: >-
    Inflation, interest rates, currencies and trade policy, when a commodity is only one of the
    causes.
  latam-economy: >-
    A Latin American country's accounts, currency or state companies, when the commodity is the
    background.
  mea-economy: >-
    Budgets, sovereign funds and companies of Gulf and African economies, when the commodity is the
    background.
---
# Relevant
- Supply shocks and decisions that change a market: OPEC+ output, mine or refinery stoppages,
  export bans, sanctions, blocked shipping routes.
- Official and reference data: USDA reports (WASDE, plantings, stocks), FAO food prices, EIA and
  IEA balances, exchange stocks.
- Price moves that are large or break a record, with a stated cause.
- Crops in the big producers: planting, harvest, weather and disease (avian flu, swine fever) with
  an effect on supply.
- Trade in food, metals and fertilisers: tariffs, quotas, sanitary bans, large purchases; big
  mining and trading-house deals.

# Ignore
- Daily price tickers and "futures close higher" notes with no cause or notable size.
- Trading tips, technical analysis, price predictions, junior-miner drilling results and share
  promotions.
- Farm-machinery launches, farming how-to, local farm-community news and awards.
- Company sustainability pledges with no figures.

# Scoring rubric (0–10)
- 9–10: Shock that moves a key commodity sharply worldwide: supply cut, war or embargo on a major
  exporter, historic crop failure.
- 7–8: OPEC+ decision, USDA report with a clear surprise, export ban by a large producer, record
  price with a cause, major mine closure or merger.
- 5–6: Data in line with expectations but useful, mid-size supply changes, relevant crop
  conditions.
- 3–4: Routine daily moves with some cause, single-bank forecasts.
- 0–2: Tips, promotion, local notes.

# Output
Give the commodity, the price or volume with its unit, the exchange or source and the comparison
(day, year, expectation when stated). Attribute forecasts. "Why it matters" states who pays or
gains: producers, importers, food or fuel prices, and Brazil's exports when the coverage supports
it.
