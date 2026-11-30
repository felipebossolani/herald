---
id: eu-economy
names:
  pt-BR: "Economia Europa"
  en: "Europe Economy"
  es: "Economía europea"
  fr: "Économie européenne"
  it: "Economia europea"
  de: "Europäische Wirtschaft"
description: >
  European economy and central banks: ECB and Bank of England decisions, speeches and minutes,
  eurozone and UK inflation, GDP, employment, PMIs, fiscal policy and budgets, EU fiscal rules,
  energy prices, trade and tariffs affecting Europe, sovereign ratings.
keywords: [ECB, BCE, Lagarde, Bank of England, BoE, Bailey, interest rate, rate cut, rate hike,
  inflation, HICP, CPI, GDP, recession, unemployment, PMI, Eurostat, ONS, budget, deficit, debt,
  fiscal rules, Stability Pact, energy prices, gas price, tariffs, trade deal, rating, Bundesbank]
exclude: ["re:\\b(horoscope|lottery|celebrity)\\b", sponsored]
threshold: 6.0
max_items: 5
category: europe
---
# Relevant
- ECB and BoE rate decisions, minutes, forward guidance, and remarks by members that move expectations.
- Official data: inflation, GDP, labour market, PMIs for the eurozone, Germany, France, Italy, Spain, UK.
- National budgets, EU fiscal rules, sovereign ratings, energy and trade shocks to Europe.

# Ignore
- Data previews without new information, routine commentary, opinion columns without facts.
- Market moves (belongs to eu-markets) unless driven by a macro event covered here.

# Scoring rubric (0–10)
- 9–10: Surprise central-bank decision, recession confirmation, sovereign or energy crisis.
- 7–8: Rate decision in line but with new guidance; major data surprise; big budget or fiscal-rule change.
- 5–6: Data in line with expectations, notable speeches, mid-size policy changes.
- 3–4: Minor releases and routine remarks.
- 0–2: Noise.

# Output
Headline states the decision or the data point. Summary gives the figure with its previous value
and consensus when available, and who decided or said it. "Why it matters" explains the effect on
rates, prices, growth or public finances.
