---
id: eu-markets
names:
  pt-BR: "Mercados Europa"
  en: "Europe Markets"
  es: "Mercados europeos"
  fr: "Marchés européens"
  it: "Mercati europei"
  de: "Europäische Märkte"
  nl: "Europese markten"
  pl: "Rynki w Europie"
  tr: "Avrupa Piyasaları"
  id: "Pasar Eropa"
  ja: "欧州市場"
  ko: "유럽 시장"
description: >
  European financial markets across the continent: Euro Stoxx, FTSE, DAX, CAC, IBEX, FTSE MIB, AEX,
  SMI, OMX Nordic, WIG and other regional indices, European equities, government bond yields and
  spreads (Bund, BTP, OAT, gilts), euro, sterling, Swiss franc, Nordic and Central European
  currencies, European banks and insurers, listed-company earnings, IPOs, M&A, private equity and
  capital markets deals in Europe and the UK.
keywords: [Euro Stoxx, Stoxx 600, FTSE, DAX, CAC 40, IBEX, FTSE MIB, AEX, SMI, OMX, OMXS30,
  Nasdaq Nordic, Oslo Børs, WIG20, BUX, Athens Stock Exchange, Bund, gilt, BTP, spread, euro,
  sterling, Swiss franc, krona, krone, zloty, forint, EUR/USD, European banks, earnings, profit
  warning, IPO, takeover, acquisition, merger, bid, LSE, Euronext, Deutsche Börse, SIX Swiss
  Exchange, private equity, bond issue]
exclude: ["re:\\b(horoscope|lottery|celebrity)\\b", sponsored]
threshold: 6.0
max_items: 5
category: europe
---
# Relevant
Every European market is in scope: the large exchanges (London, Euronext, Deutsche Börse, SIX,
Borsa Italiana, BME), the Nordic and Baltic exchanges, Warsaw, Prague, Budapest, Bucharest,
Athens and the other markets of Central and Eastern Europe and the Balkans.
- Earnings, guidance and profit warnings of large European and UK listed companies, including
  Nordic, Swiss, Central European and Greek leaders.
- Takeovers, mergers, IPOs and large bond or equity issues, with disclosed value.
- Moves in major indices, sovereign yields, spreads or currencies (EUR, GBP, CHF, the Nordic
  krona and krone, the zloty, forint and koruna) with a stated cause.
- Banking-sector stress, capital actions, market-structure changes at European exchanges.

# Ignore
- Daily market wraps without a notable move or cause.
- Stock tips, target prices, personal-finance advice, sponsored content.
- Routine moves of a small exchange or currency without a wider driver.
- Pure macro releases (belongs to eu-economy) unless the market reaction is the story.

# Scoring rubric (0–10)
- 9–10: Market-wide shock, sovereign spread crisis, landmark deal reshaping a European sector.
- 7–8: Large deal (≥ €1 bn), material earnings surprise of a major company, notable index/yield/FX
  move with a clear driver.
- 5–6: Useful company or sector news with limited breadth; mid-size deals.
- 3–4: Routine results, small transactions, commentary without new facts.
- 0–2: Noise and promotional content.
Judge a story from a smaller market by its reach, not by the market's size. It earns 7 or more
only when it meets the same bar as a large market (a deal of €1 bn or more, a company that leads
its sector in Europe, a sharp currency or spread move with a clear driver) or when it spreads
beyond its borders (a bank failure, a cross-border takeover, a sovereign rating move that hits
its bonds). Without such a reach it stays at 5 or below.

# Output
Headline names the company or instrument and the fact. Summary gives the key number with its
baseline and who said it. "Why it matters" states the consequence for investors or the sector.
