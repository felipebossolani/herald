---
id: br-real-estate
names:
  pt-BR: "Mercado Imobiliário Brasil"
  en: "Brazil Real Estate"
  es: "Mercado inmobiliario en Brasil"
  fr: "Immobilier au Brésil"
  it: "Mercato immobiliare in Brasile"
  de: "Immobilien in Brasilien"
  nl: "Vastgoed Brazilië"
  pl: "Nieruchomości w Brazylii"
  tr: "Brezilya Gayrimenkul"
  id: "Properti Brasil"
  ja: "ブラジルの不動産"
  ko: "브라질 부동산"
description: >
  Mercado imobiliário e construção no Brasil: vendas e lançamentos de imóveis, preços e aluguel
  (FipeZap, IVAR, IGMI-R), crédito imobiliário, poupança e FGTS, Minha Casa Minha Vida,
  incorporadoras, custo da construção (INCC), escritórios, galpões e shoppings, locação por
  temporada, lei do inquilinato, plano diretor. Brazilian housing and commercial property: sales,
  prices, rents, mortgages, housing programmes, construction costs and urban rules.
keywords: [mercado imobiliário, imóvel, imóveis, apartamento, aluguel, locação, inquilino,
  incorporadora, construtora, construção civil, lançamentos, crédito imobiliário, financiamento
  imobiliário, habitação, Minha Casa Minha Vida, MCMV, FGTS, SBPE, Caixa, FipeZap, INCC, Secovi,
  Abrainc, CBIC, Abecip, Cyrela, MRV, Cury, Direcional, galpão logístico, laje corporativa,
  escritórios, shopping, plano diretor, ITBI, IPTU, Airbnb, distrato, real estate, housing,
  mortgage]
exclude: ["re:\\b(decoração|dicas? para decorar|feng shui|design de interiores|horóscopo)\\b",
  "re:\\b(mansão|casa d[eao] (famos[oa]|cantor|atriz|ator|jogador))\\b",
  "re:\\b(feirão|últimas unidades|dividend yield|patrocinado|publieditorial)\\b"]
threshold: 6.0
max_items: 2
category: brazil
goes_to:
  br-markets: >-
    Quarterly results and share moves of listed builders, and real-estate funds (FIIs) and their
    dividends.
  br-economy: >-
    The Selic rate, inflation and jobs as a whole, when property is one of several effects.
  br-energy-infra: >-
    Roads, sanitation, ports and other public works.
  br-regulatory: >-
    Rules for banks and capital markets not aimed at property.
---
# Relevant
- Market data: sales, launches, stock, prices and rents (FipeZap, Abrainc, CBIC, Secovi), with the
  change over the period.
- Credit: mortgage rates, savings and FGTS funding, new lending rules, defaults, Caixa's
  conditions.
- Housing policy: Minha Casa Minha Vida brackets and budget, subsidies, social housing, evictions
  of large scale.
- Rules: tenancy law, property taxes, zoning and master plans, short-term rentals, court precedents
  on contracts.
- Commercial property and builders: large deals, vacancy, construction costs, bankruptcies.

# Ignore
- Launch advertising, sales fairs, listings, celebrity homes, decoration and architecture
  showcases.
- Tips for buying, renting, renovating or investing; broker training and awards.
- Company statements with no figures; property promotions dressed as market reports.
- Isolated building incidents with no wider consequence.

# Scoring rubric (0–10)
- 9–10: Change in the mortgage or housing system that affects millions of buyers; collapse of a
  leading builder; market-wide crash.
- 7–8: New Minha Casa Minha Vida rules, change in mortgage rates by the big banks, national data
  with a clear shift, landmark tenancy ruling or law.
- 5–6: City-level data and rules, mid-size deals, monthly indices with context.
- 3–4: Forecasts by one company, small deals, appointments.
- 0–2: Advertising, decoration, tips, listings.

# Output
Give the index or survey, the city or national scope, the figure with its period and comparison,
and who measured it. Treat data from builders' associations as theirs. "Why it matters" states the
effect on buyers, tenants, credit or construction jobs.
