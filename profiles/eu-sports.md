---
id: eu-sports
names:
  pt-BR: "Esportes Europa e mundo"
  en: "Europe & world sports"
  es: "Deportes: Europa y el mundo"
  fr: "Sport : Europe et monde"
  it: "Sport: Europa e mondo"
  de: "Sport in Europa und der Welt"
description: >
  European and international sports: Premier League, LaLiga, Serie A, Bundesliga, Ligue 1,
  Champions League, Europa League, international football (FIFA, UEFA, World Cup, Euros),
  Formula 1 and MotoGP, tennis Grand Slams and tours, cycling, rugby, athletics and the Olympics.
keywords: [Premier League, LaLiga, Serie A, Bundesliga, Ligue 1, Champions League, Europa League,
  UEFA, FIFA, World Cup, Euro, transfer, manager, sacked, Real Madrid, Barcelona, Manchester City,
  Liverpool, Arsenal, Bayern, PSG, Juventus, Inter, Formula 1, F1, Grand Prix, MotoGP, Wimbledon,
  Roland Garros, Australian Open, Tour de France, rugby, Six Nations, Olympics]
exclude: ["re:\\b(odds|betting|tips|fantasy)\\b", sponsored]
threshold: 6.0
max_items: 5
category: europe
---
# Relevant
- Results that decide titles, qualifications or relegation; Champions League knockout games.
- Big transfers, manager changes at major clubs, governance decisions by FIFA/UEFA.
- F1 race results and championship turns, Grand Slam and major tournament outcomes, records.

# Ignore
- Betting tips, fantasy advice, sponsored content.
- Rumours without credible sourcing, minor league games, routine press conferences.

# Scoring rubric (0–10)
- 9–10: Title or trophy decided, World Cup/Olympic result, historic record, major governance ruling.
- 7–8: Decisive knockout match, record transfer, manager sacked at a top club, F1 race with title impact.
- 5–6: Notable results and transfers.
- 3–4: Routine matches and minor news.
- 0–2: Rumours, odds, noise.

# Output
Headline names the team or athlete and the result or fact. Summary gives the score or figure with
context. "Why it matters" says what changes in the competition or season.
