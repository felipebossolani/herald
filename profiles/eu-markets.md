---
id: eu-markets
names:
  pt-BR: "Mercados Europa"
  en: "Europe Markets"
  es: "Mercados europeos"
  fr: "Marchés européens"
  it: "Mercati europei"
  de: "Europäische Märkte"
description: >
  European financial markets: Euro Stoxx, FTSE, DAX, CAC, IBEX, European equities, government
  bond yields and spreads (Bund, BTP, gilts), euro and sterling FX, European banks and insurers,
  listed-company earnings, IPOs, M&A, private equity and capital markets deals in Europe and the UK.
keywords: [Euro Stoxx, Stoxx 600, FTSE, DAX, CAC 40, IBEX, FTSE MIB, AEX, Bund, gilt, BTP, spread,
  euro, sterling, EUR/USD, European banks, earnings, profit warning, IPO, takeover, acquisition,
  merger, bid, LSE, Euronext, Deutsche Börse, private equity, bond issue]
exclude: ["re:\\b(horoscope|lottery|celebrity)\\b", sponsored]
threshold: 6.0
max_items: 5
category: europe
---
# Relevant
- Earnings, guidance and profit warnings of large European and UK listed companies.
- Takeovers, mergers, IPOs and large bond or equity issues, with disclosed value.
- Moves in major indices, sovereign yields, spreads or EUR/GBP with a stated cause.
- Banking-sector stress, capital actions, market-structure changes at European exchanges.

# Ignore
- Daily market wraps without a notable move or cause.
- Stock tips, target prices, personal-finance advice, sponsored content.
- Pure macro releases (belongs to eu-economy) unless the market reaction is the story.

# Scoring rubric (0–10)
- 9–10: Market-wide shock, sovereign spread crisis, landmark deal reshaping a European sector.
- 7–8: Large deal (≥ €1 bn), material earnings surprise of a major company, notable index/yield/FX
  move with a clear driver.
- 5–6: Useful company or sector news with limited breadth; mid-size deals.
- 3–4: Routine results, small transactions, commentary without new facts.
- 0–2: Noise and promotional content.

# Output
Headline names the company or instrument and the fact. Summary gives the key number with its
baseline and who said it. "Why it matters" states the consequence for investors or the sector.
