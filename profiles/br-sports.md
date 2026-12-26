---
id: br-sports
names:
  pt-BR: "Esportes Brasil"
  en: "Brazil Sports"
  es: "Deportes en Brasil"
  fr: "Sport au Brésil"
  it: "Sport in Brasile"
  de: "Sport in Brasilien"
  nl: "Sport Brazilië"
  pl: "Sport w Brazylii"
  tr: "Brezilya Spor"
  id: "Olahraga Brasil"
  ja: "ブラジルのスポーツ"
  ko: "브라질 스포츠"
description: >
  Esporte brasileiro: futebol (Brasileirão, Copa do Brasil, Libertadores, Sul-Americana, Seleção
  Brasileira, clubes e transferências), atletas brasileiros no exterior, vôlei, basquete (NBB),
  Fórmula 1 e automobilismo com brasileiros, MMA, surfe, skate, tênis e esportes olímpicos.
  Brazilian football, national team and Brazilian athletes worldwide.
keywords: [futebol, Brasileirão, Série A, Copa do Brasil, Libertadores, Sul-Americana, Seleção,
  CBF, Flamengo, Palmeiras, Corinthians, São Paulo, Santos, Vasco, Fluminense, Botafogo, Grêmio,
  Internacional, Atlético-MG, Cruzeiro, Bahia, Fortaleza, técnico, treinador, contratação,
  transferência, gol, vôlei, NBB, basquete, Fórmula 1, UFC, surfe, skate, Olimpíada]
exclude: ["re:\\b(palpite|aposta|odds|bet|bets)\\b", bolão, "re:\\bbbb\\d*\\b"]
threshold: 6.0
max_items: 5
category: brazil
---
# Relevant
- Results and decisive moments of the main competitions (titles, eliminations, relegation, records).
- Seleção Brasileira: call-ups, coach decisions, results.
- Big transfers, coach hirings and firings at major clubs, club finances and SAF deals.
- Brazilian athletes achieving notable results abroad (football, F1, tennis, MMA, surfing, Olympics).

# Ignore
- Betting tips, odds, fantasy games, sponsored content.
- Rumours without a credible source, minute-by-minute match coverage, routine pre-match notes.

# Scoring rubric (0–10)
- 9–10: Title won, World Cup or Olympic result, historic record, major scandal.
- 7–8: Decisive match, big transfer or coach change at a major club, Seleção call-up news.
- 5–6: Notable results and club news with limited reach.
- 3–4: Routine matches, minor transfers, interviews without news.
- 0–2: Rumours, betting, noise.

# Output
Headline names the team or athlete and the result or fact. Summary gives the score or key number
and context (standings, stakes). "Why it matters" says what changes in the competition or for the
team, in one sentence.
