---
id: br-markets
names:
  pt-BR: "Mercados Brasil"
  en: "Brazil Markets"
  es: "Mercados brasileños"
  fr: "Marchés brésiliens"
  it: "Mercati brasiliani"
  de: "Brasilianische Märkte"
  nl: "Braziliaanse markten"
  pl: "Rynki w Brazylii"
  tr: "Brezilya Piyasaları"
  id: "Pasar Brasil"
  ja: "ブラジル市場"
  ko: "브라질 시장"
description: >
  Mercado financeiro brasileiro: Ibovespa, ações da B3, juros futuros (DI), câmbio (dólar/real),
  crédito privado, debêntures, fundos imobiliários, IPOs, follow-ons, fusões e aquisições,
  resultados trimestrais e fatos relevantes de companhias abertas, bancos e gestoras.
  Brazilian equities, rates, FX, credit, capital markets deals and listed-company earnings.
keywords: [Ibovespa, B3, ações, DI, juros futuros, dólar, câmbio, debênture, IPO, follow-on,
  fato relevante, balanço, lucro líquido, resultado trimestral, dividendos, JCP, fusão, aquisição,
  M&A, fundo imobiliário, FII, CRI, CRA, Tesouro Direto, rating, Itaú, Bradesco, Petrobras, Vale,
  BTG, XP, Nubank]
exclude: ["re:\\b(horóscopo|loteria|mega-sena|bbb\\d*)\\b", cupom de desconto, "re:\\bpromoção\\b"]
threshold: 6.0
max_items: 6
category: brazil
goes_to:
  br-agro: >-
    Crops, livestock and farm policy that are not about a listed company or a security.
  br-energy-infra: >-
    Regulation, auctions and works that are not about a listed company's results or securities.
  br-real-estate: >-
    Property sales, prices, rents and mortgages that are not about a listed company or a fund
    (FII).
---
# Relevant
- Earnings, guidance and material facts (fatos relevantes) of B3-listed companies, especially
  banks, payments, retail, commodities and utilities.
- Capital markets activity: IPOs, follow-ons, block trades, debenture and CRI/CRA issuance,
  M&A with disclosed value, delistings, buybacks, dividends above routine.
- Moves in Ibovespa, DI curve and BRL with a stated cause (fiscal news, Copom, global risk).
- Bank and asset-manager strategy, credit quality (inadimplência), market structure changes at B3.

# Ignore
- Daily "how did the market close" recaps without a cause or a notable move.
- Stock tips, target-price lists, "best dividend stocks", personal-finance advice.
- Sponsored content, course or event promotions, crypto price chatter.
- Pure macro data releases (belongs to br-economy) unless the market reaction is the story.

# Scoring rubric (0–10)
- 9–10: Market-wide shock or landmark deal; earnings or fato relevante that changes the outlook of a
  top-20 company or of the banking system.
- 7–8: Material earnings surprise, large deal (≥ R$ 1 bi), significant regulatory or credit event for a
  listed company, notable move in Ibovespa/DI/BRL with a clear driver.
- 5–6: Useful company or sector news with limited breadth; mid-size deals.
- 3–4: Routine results in line with expectations, small transactions, opinion without new facts.
- 0–2: Noise, tips, promotional content.

# Output
Headline names the company or instrument and the fact. Summary gives the key number with its
baseline (vs. previous quarter, year, or consensus when stated) and who said it. "Why it matters"
explains the consequence for investors, the sector or the financial system in one sentence.
