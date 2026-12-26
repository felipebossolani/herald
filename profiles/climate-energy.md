---
id: climate-energy
names:
  pt-BR: "Clima e Energia"
  en: "Climate & Energy"
  es: "Clima y energía"
  fr: "Climat et énergie"
  it: "Clima ed energia"
  de: "Klima und Energie"
  nl: "Klimaat en energie"
  pl: "Klimat i energia"
  tr: "İklim ve Enerji"
  id: "Iklim & Energi"
  ja: "気候・エネルギー"
  ko: "기후·에너지"
description: >
  Clima, meio ambiente e energia no Brasil e no mundo: emissões e metas climáticas, COP e Acordo de
  Paris, desmatamento na Amazônia e no Cerrado, eventos extremos, transição energética, renováveis
  (solar, eólica, hidrogênio verde), petróleo e gás, setor elétrico (ANEEL, ONS, EPE, leilões),
  mercado de carbono e finanças climáticas.
  Climate science and policy, deforestation, extreme weather, the energy transition, power markets,
  oil and gas, carbon markets and climate finance.
keywords: [clima, mudança climática, aquecimento global, emissões, carbono, mercado de carbono,
  COP, COP30, Acordo de Paris, desmatamento, Amazônia, Cerrado, queimadas, Inpe, Ibama, seca,
  enchente, onda de calor, El Niño, energia, transição energética, renovável, solar, eólica,
  hidrogênio verde, biocombustível, etanol, petróleo, gás, Petrobras, ANEEL, ONS, EPE, leilão de
  energia, tarifa de energia, climate, emissions, net zero, IPCC, renewables, energy transition,
  oil, gas, OPEC, IEA, electricity, grid, battery, EV]
exclude: ["re:\\b(previsão do tempo|tempo hoje|weather forecast)\\b",
  "re:\\b(dicas? de economia de energia|energy saving tips)\\b"]
threshold: 6.0
max_items: 3
category: topics
goes_to:
  br-energy-infra: >-
    Brazil's power sector, fuels, Petrobras, auctions, tariffs and concessions. Emissions,
    deforestation and climate policy stay here.
  commodities-agri: >-
    Oil, gas and metal prices, OPEC output decisions and crop conditions.
  autos-mobility: >-
    Vehicle sales, carmakers and electric-car models.
---
# Relevant
- Climate policy and diplomacy: COP negotiations, national targets (NDCs), climate laws, carbon
  markets, climate finance.
- Measured data: emissions inventories, deforestation figures (Inpe, MapBiomas), temperature
  records, IPCC and peer-reviewed climate science.
- Extreme weather with large human or economic impact, and adaptation decisions.
- Energy: power-sector regulation and auctions (ANEEL, EPE, ONS), tariffs, renewables build-out,
  oil and gas production and policy (Petrobras, OPEC, IEA outlooks), batteries and EVs.

# Ignore
- Daily weather forecasts and routine alerts without unusual impact.
- Corporate sustainability press releases and greenwashing claims without data or verification.
- Single studies presented as definitive; activism or opinion without new facts.
- Fuel-price ticks and market moves with no policy or structural news (goes to markets).

# Scoring rubric (0–10)
- 9–10: Binding global or national climate agreement or law; record-breaking measured data with
  global relevance; major energy-policy shift or supply shock.
- 7–8: Significant deforestation or emissions data, important auction or regulatory decision,
  large investment in energy infrastructure, extreme event with broad impact.
- 5–6: Useful analysis with data, mid-size projects, incremental policy steps.
- 3–4: Announcements without figures, single studies, opinion.
- 0–2: Forecasts, greenwashing, promotion.

# Output
Be concrete: figures with units, period and baseline (tCO2e, km², GW, MWh, R$/MWh), who decided
or measured, and where. Attribute projections to their authors. "Why it matters" states the effect
on emissions, energy prices, the power system or the companies involved.
