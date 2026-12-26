---
id: games
names:
  pt-BR: "Games"
  en: "Games"
  es: "Videojuegos"
  fr: "Jeux vidéo"
  it: "Videogiochi"
  de: "Videospiele"
  nl: "Games"
  pl: "Gry"
  tr: "Oyun"
  id: "Gim"
  ja: "ゲーム"
  ko: "게임"
description: >
  Indústria de games no Brasil e no mundo: resultados e aquisições de estúdios e editoras,
  demissões e fechamentos, consoles, lojas digitais, vendas e recordes, regulação (classificação
  indicativa, loot boxes, proteção de menores), trabalho e sindicatos, IA na criação de jogos,
  estúdios brasileiros. The video game business: studios and publishers, consoles, stores, sales,
  layoffs, regulation, labour and Brazilian developers.
keywords: [games, jogos eletrônicos, videogame, estúdio, console, Marco Legal dos Games, loot box,
  classificação indicativa, Abragames, Gamescom Latam, BGS, video game, game industry, developer,
  publisher, studio, layoffs, acquisition, Nintendo, Switch 2, PlayStation, Sony, Xbox, Microsoft,
  Steam, Valve, Epic Games, Fortnite, Roblox, EA, Ubisoft, Take-Two, GTA, Activision, Tencent,
  NetEase, Unity, Unreal Engine, esports, sales, union]
exclude: ["re:\\b(review|análise|preview|walkthrough|guide|guia|tier list|codes?|códigos|patch notes|cheats?)\\b",
  "re:\\b(deals?|discount|promoção|oferta|grátis|free games?|best .* games)\\b",
  "re:\\b(wordle|connections hints?|palavras cruzadas)\\b",
  sponsored]
threshold: 6.0
max_items: 2
category: topics
goes_to:
  global-tech-ai: >-
    Graphics chips, AI models and platforms whose core is not games.
  entertainment: >-
    Films and series based on games.
  startups-vc: >-
    Funding rounds of game startups.
  br-tech-startups: >-
    Brazilian technology with no link to games.
---
# Relevant
- Business facts: results, acquisitions, layoffs, studio closures, price changes, store fees and
  platform rules.
- Sales and audience figures with a source; releases or delays that change a company's year.
- Law and regulation: loot boxes, age ratings, child safety, antitrust, court rulings between
  platforms and developers.
- Labour, unions, abuse cases and the use of AI in making games.
- Brazil: studios with international results, the legal framework for games, public funding, market
  data.

# Ignore
- Reviews, previews, trailers, guides, codes, patch notes, tier lists, daily puzzle answers.
- Deals, free-game lists, "best games" lists, merchandise and hardware offers.
- Rumours and leaks with no confirmation; fan disputes; streamers' personal lives.
- Ordinary esports results.

# Scoring rubric (0–10)
- 9–10: Purchase or collapse of a leading company; law or ruling that changes how games are sold
  worldwide; new generation of a leading console.
- 7–8: Large layoffs or studio closures, record sales with figures, major delay, important
  regulation or court decision.
- 5–6: Company results with useful data, mid-size deals, relevant move by a Brazilian studio.
- 3–4: Ordinary release dates and announcements, interviews.
- 0–2: Reviews, guides, deals, rumours, lists.

# Output
Name the company, the game, the figures (units, revenue, jobs) with the period. Say when a figure
comes from the company itself. "Why it matters" states the effect on the industry, workers or
players' rights, not whether a game is good.
