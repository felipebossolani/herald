---
id: br-economy
names:
  pt-BR: "Economia Brasil"
  en: "Brazil Economy"
  es: "Economía brasileña"
  fr: "Économie brésilienne"
  it: "Economia brasiliana"
  de: "Brasilianische Wirtschaft"
  nl: "Braziliaanse economie"
  pl: "Gospodarka Brazylii"
  tr: "Brezilya Ekonomisi"
  id: "Ekonomi Brasil"
  ja: "ブラジル経済"
  ko: "브라질 경제"
description: >
  Macroeconomia brasileira: Selic e Copom, inflação (IPCA, IGP-M), Boletim Focus, PIB, emprego
  (PNAD, Caged), atividade (IBC-Br, indústria, varejo, serviços), contas públicas, arcabouço fiscal,
  dívida pública, reforma tributária, Orçamento, Tesouro, Banco Central e Ministério da Fazenda.
  Brazilian monetary policy, inflation, growth, labor market and public finances.
keywords: [Selic, Copom, IPCA, IPCA-15, IGP-M, inflação, Focus, PIB, Caged, PNAD, desemprego,
  IBC-Br, produção industrial, varejo, serviços, arcabouço fiscal, meta fiscal, resultado primário,
  dívida pública, Tesouro Nacional, Orçamento, LDO, reforma tributária, IVA, IBS, CBS, Galípolo,
  Haddad, Banco Central, Fazenda]
exclude: ["re:\\b(horóscopo|loteria|mega-sena)\\b"]
threshold: 6.0
max_items: 5
category: brazil
goes_to:
  br-agro: >-
    Crops, farm credit, the Plano Safra and farm exports, unless the core is GDP, inflation or the
    trade balance.
  br-energy-infra: >-
    Energy tariffs, fuel prices, concessions and public works, unless the core is their effect on
    inflation or the budget.
  br-real-estate: >-
    Housing sales, rents, mortgages and housing programmes.
---
# Relevant
- Copom decisions, minutes, BCB communication and changes in market expectations (Focus).
- Official data: IPCA/IPCA-15, IGP-M, PIB, PNAD/Caged, IBC-Br, industry, retail and services.
- Fiscal policy: primary result, fiscal framework compliance, budget, spending cuts, tax changes,
  public debt, Treasury auctions with relevant demand or rates.
- Tax reform implementation and major government economic measures.

# Ignore
- Political horse-trading without a concrete fiscal or economic consequence (goes to br-politics).
- Regional or sector-specific statistics with no national relevance.
- Forecasts by a single institution unless they move consensus or come from the BCB/Treasury.

# Scoring rubric (0–10)
- 9–10: Copom decision or surprise in IPCA/PIB; change of fiscal target; major tax law approved.
- 7–8: Copom minutes, Focus shift on inflation or Selic, monthly data with a clear surprise, relevant
  fiscal announcement or budget measure with defined size.
- 5–6: Data in line with expectations but useful context; secondary indicators.
- 3–4: Commentary without new data; minor administrative measures.
- 0–2: Noise.

# Output
Lead with the decision or the number and its comparison (prior month, 12 months, consensus when
given). Attribute projections to their source (Focus, BCB, Treasury, banks). "Why it matters" links
the fact to rates, inflation, growth or the fiscal outlook.
