---
id: br-energy-infra
names:
  pt-BR: "Energia e Infraestrutura Brasil"
  en: "Brazil Energy & Infrastructure"
  es: "Energía e infraestructura en Brasil"
  fr: "Énergie et infrastructures au Brésil"
  it: "Energia e infrastrutture in Brasile"
  de: "Energie und Infrastruktur in Brasilien"
  nl: "Energie en infrastructuur Brazilië"
  pl: "Energetyka i infrastruktura w Brazylii"
  tr: "Brezilya Enerji ve Altyapı"
  id: "Energi & Infrastruktur Brasil"
  ja: "ブラジルのエネルギー・インフラ"
  ko: "브라질 에너지·인프라"
description: >
  Energia e infraestrutura no Brasil: setor elétrico (ANEEL, ONS, EPE, CCEE), leilões, tarifas,
  bandeira tarifária, apagões, petróleo e gás (Petrobras, ANP, pré-sal), combustíveis, mineração e
  logística, concessões e PPPs de rodovias, ferrovias, portos, aeroportos e saneamento, ANTT,
  Antaq, Anac, PAC e BNDES. Brazilian power, oil and gas, fuels, and concessions of roads,
  railways, ports, airports and sanitation.
keywords: [energia elétrica, setor elétrico, ANEEL, ONS, EPE, CCEE, leilão, transmissão,
  distribuidora, tarifa, bandeira tarifária, apagão, curtailment, usina, hidrelétrica, Itaipu,
  Eletrobras, Axia, Enel, Petrobras, pré-sal, ANP, refinaria, gás natural, combustível, diesel,
  gasolina, etanol, biodiesel, infraestrutura, concessão, PPP, rodovia, pedágio, ferrovia,
  Ferrogrão, porto, aeroporto, saneamento, Sabesp, ANTT, Antaq, PAC, BNDES, TCU]
exclude: ["re:\\b(dicas? (de|para) economi[az]|horóscopo|loteria|vagas? de emprego|concurso público)\\b",
  "re:\\b(trânsito agora|interdição parcial|previsão do tempo)\\b",
  patrocinado,
  publieditorial]
threshold: 6.0
max_items: 3
category: brazil
goes_to:
  climate-energy: >-
    Emissions, deforestation, climate negotiations and energy news from outside Brazil.
  commodities-agri: >-
    World oil, gas and ore prices and OPEC decisions.
  br-markets: >-
    Quarterly results, dividends and share moves of listed energy and infrastructure companies.
  br-regulatory: >-
    Telecom, competition, data-protection and financial rules.
  br-real-estate: >-
    Housing and commercial property.
  autos-mobility: >-
    Vehicle makers, vehicle sales and ride-hailing.
---
# Relevant
- Decisions of ANEEL, ANP, ANTT, Antaq, Anac, EPE and the ministries: tariffs, rules, licences,
  renewals or loss of a concession.
- Auctions and contracts: winners, discounts, committed investment; failed or postponed auctions;
  TCU rulings on them.
- Supply and system security: blackouts, reservoir levels with consequences, curtailment, fuel
  shortages.
- Fuel prices at refineries, Petrobras's plans, new fields, refineries and pipelines, environmental
  licences for large projects.
- Large works and sanitation: start, delay, cost overrun, accident, delivery; financing by BNDES or
  the PAC.

# Ignore
- Company press releases on sponsorship, awards, social projects and technology trials without
  scale.
- Local road closures, power cuts in one district, traffic bulletins, tips to save energy.
- Trade events, courses, appointments, solar-panel sales content.
- Announcements repeated with no new date, amount or decision.

# Scoring rubric (0–10)
- 9–10: National blackout or supply crisis; law that remakes the power, oil or sanitation sector;
  loss or privatisation of a giant concession.
- 7–8: Major auction result, national tariff or fuel-price decision, approval of a large project,
  serious accident on key infrastructure.
- 5–6: Regional tariff reviews, mid-size auctions and financing, public consultations with a clear
  effect.
- 3–4: Procedural steps, monthly data without change, small works.
- 0–2: Promotion, events, local notices.

# Output
Name the agency or company, the asset, the state, the amount in R$ and the term. Say what is
decided and what still depends on a next step. "Why it matters" states the effect on bills, fuel,
freight, investment or supply.
