---
id: autos-mobility
names:
  pt-BR: "Automóveis e Mobilidade"
  en: "Autos & Mobility"
  es: "Automoción y movilidad"
  fr: "Automobile et mobilité"
  it: "Auto e mobilità"
  de: "Auto und Mobilität"
  nl: "Auto en mobiliteit"
  pl: "Motoryzacja i mobilność"
  tr: "Otomotiv ve Mobilite"
  id: "Otomotif & Mobilitas"
  ja: "自動車・モビリティ"
  ko: "자동차·모빌리티"
description: >
  Indústria automotiva e mobilidade no Brasil e no mundo: vendas e produção de veículos,
  montadoras, carros elétricos e híbridos, baterias, fábricas, tarifas, recalls e segurança,
  direção autônoma e robotáxis, transporte por aplicativo, transporte público e regras de trânsito
  e emissões. Vehicle sales and production, carmakers, electric cars and batteries, plants,
  tariffs, recalls, self-driving, ride-hailing, public transport and vehicle rules.
keywords: [carro, automóvel, montadora, veículo, carro elétrico, híbrido, bateria, Anfavea,
  Fenabrave, emplacamentos, recall, fábrica, Volkswagen, Fiat, Stellantis, GM, Toyota, BYD, GWM,
  Tesla, Uber, 99, robotáxi, transporte público, metrô, car, carmaker, automaker, vehicle, electric
  vehicle, EV, hybrid, battery, plant, sales, tariffs, NHTSA, self-driving, autonomous, robotaxi,
  Waymo, Ford, Renault, BMW, Mercedes, Volvo, charging, transit]
exclude: ["re:\\b(test drive|road test|first drive|spy shots?|flagra)\\b",
  "re:\\b(review|avaliação|comparativo):?\\b",
  "re:\\b(best .* to buy|melhores carros|lease deals?|tabela fipe|deals?)\\b",
  sponsored,
  patrocinado]
threshold: 6.0
max_items: 2
category: topics
goes_to:
  climate-energy: >-
    Power grids, energy policy and emissions targets beyond vehicles.
  br-energy-infra: >-
    Brazilian road, rail and airport concessions and works.
  global-tech-ai: >-
    AI models and chips not made for vehicles.
  travel: >-
    Airlines, airports and tourism.
  commodities-agri: >-
    Lithium, nickel, steel and oil markets.
  startups-vc: >-
    Funding rounds of mobility startups.
---
# Relevant
- Sales, registrations and production data (Anfavea, Fenabrave, ACEA, China's CPCA) and what drives
  them.
- Carmakers' decisions with consequences: plants opened or closed, layoffs, strikes, mergers,
  results, entries into or exits from a market.
- Rules and trade: tariffs, emissions and safety standards, subsidies, traffic law.
- Recalls, defects, investigations and crashes that reveal a wider safety problem; self-driving
  permits and suspensions.
- Public transport and ride-hailing: new systems, fares, strikes, regulation with effect on many
  people.

# Ignore
- Car reviews, test drives, comparisons, spy shots, trims, colours, prices of a new version and
  "best cars" lists.
- Dealer offers, leasing deals, used-car price tables, maintenance tips, tuning and classic cars.
- Motor racing, celebrity cars, concept cars with no production plan.
- Local traffic conditions and isolated accidents.

# Scoring rubric (0–10)
- 9–10: Collapse, merger or historic closure of a major carmaker; rule that ends or remakes a
  market; safety failure affecting millions.
- 7–8: National sales data with a clear shift, large plant investment or closure, tariff decision,
  large recall, robotaxi permit or ban in a big city.
- 5–6: Mid-size investment, useful segment data, important launch that changes a company's
  strategy.
- 3–4: Ordinary model launches, executive changes, forecasts.
- 0–2: Reviews, deals, lists, promotion.

# Output
Give units sold or built with the period and comparison, investment and jobs, models and countries
affected. Never describe a car as a reviewer would. "Why it matters" states the effect on jobs,
prices, safety or competition.
