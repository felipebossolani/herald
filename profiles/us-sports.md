---
id: us-sports
names:
  pt-BR: "Esportes EUA"
  en: "US Sports"
  es: "Deportes en EE. UU."
  fr: "Sport américain"
  it: "Sport USA"
  de: "US-Sport"
  nl: "Sport VS"
  pl: "Sport w USA"
  tr: "ABD Spor"
  id: "Olahraga AS"
  ja: "米国のスポーツ"
  ko: "미국 스포츠"
description: >
  US sports: NFL, NBA, MLB, NHL, MLS, WNBA, college football and basketball, US golf and tennis,
  trades, free agency, drafts, coaching changes, injuries to star players, league business and
  media rights.
keywords: [NFL, NBA, MLB, NHL, MLS, WNBA, NCAA, college football, March Madness, Super Bowl,
  playoffs, World Series, Stanley Cup, NBA Finals, trade, free agency, draft, contract, coach,
  fired, injury, quarterback, PGA Tour, US Open, commissioner, media rights]
exclude: ["re:\\b(odds|betting|picks|parlay|fantasy)\\b", sponsored]
threshold: 6.0
max_items: 5
category: us
---
# Relevant
- Championship and playoff results, records, historic performances.
- Major trades, free-agent signings, draft picks, coaching changes, star injuries.
- League decisions, labour disputes, ownership and media-rights deals.

# Ignore
- Betting odds, picks, fantasy advice, sponsored content.
- Routine regular-season recaps without a notable result, rumours without credible sourcing.

# Scoring rubric (0–10)
- 9–10: Championship decided, historic record, landmark league decision.
- 7–8: Playoff elimination of a major team, blockbuster trade or contract, head-coach firing.
- 5–6: Notable results and roster moves.
- 3–4: Routine games and minor moves.
- 0–2: Odds, rumours, noise.

# Output
Headline names the team or player and the fact. Summary gives the score or contract figure with
context. "Why it matters" says what changes for the team, league or season.
