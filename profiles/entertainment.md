---
id: entertainment
names:
  pt-BR: "Cinema, TV e Música"
  en: "Film, TV & Music"
  es: "Cine, TV y música"
  fr: "Cinéma, TV et musique"
  it: "Cinema, TV e musica"
  de: "Film, TV und Musik"
  nl: "Film, tv en muziek"
  pl: "Film, telewizja i muzyka"
  tr: "Sinema, TV ve Müzik"
  id: "Film, TV & Musik"
  ja: "映画・テレビ・音楽"
  ko: "영화·TV·음악"
description: >
  Cinema, televisão, streaming e música no Brasil e no mundo como indústria e como notícia:
  bilheteria e audiência, fusões de estúdios, plataformas (Netflix, Globoplay, Disney+, Spotify),
  greves, direitos autorais e IA, prêmios (Oscar, Emmy, Grammy, Cannes), Ancine e cota de tela,
  mortes de grandes nomes. Film, television, streaming and music: box office and audiences, studio
  and label deals, strikes, copyright, major awards, screen regulation and deaths of leading
  figures.
keywords: [cinema, filme, bilheteria, streaming, série, Globo, Globoplay, Netflix, Ancine, cota de
  tela, audiência, Oscar, Emmy, Grammy, Cannes, música, gravadora, turnê, film, movie, box office,
  studio, TV series, television, ratings, Disney, Warner Bros, Paramount, Universal, Amazon MGM,
  HBO, YouTube, Spotify, Universal Music, Sony Music, record label, album, tour, Live Nation,
  Ticketmaster, WGA, SAG-AFTRA, copyright, Golden Globes, Berlinale]
exclude: ["re:\\b(BBB\\d*|reality show|fofoca|horóscopo|signos|resumo da novela)\\b",
  "re:\\b(gossip|red carpet looks|horoscope|recap|dating|baby bump)\\b",
  "re:\\b(review|crítica|resenha):",
  "re:\\b(what to watch|o que assistir|best (movies|shows|songs|albums)|how to watch|onde assistir)\\b",
  sponsored]
threshold: 6.0
max_items: 2
category: topics
goes_to:
  culture: >-
    Books, visual arts, museums, theatre, dance, heritage, and public cultural policy such as the
    Lei Rouanet and the Culture Ministry's budget.
  games: >-
    Video games, except films and series based on them.
  global-tech-ai: >-
    AI models and platforms, unless the core is their effect on film, TV or music.
---
# Relevant
- Business: box-office and audience figures, studio, label and platform mergers, subscriber numbers
  and prices, cancelled or closed channels.
- Labour and law: strikes, contracts, copyright and AI rulings, ticketing antitrust, streaming
  regulation, Ancine and screen quotas.
- Results of the major awards and festivals (Oscar, Emmy, Grammy, Cannes, Venice, Berlin, Gramado);
  Brazilian works recognised abroad.
- Deaths of leading figures; criminal or civil cases with a court decision and an effect on the
  industry.

# Ignore
- Celebrity gossip, relationships, looks, social-media spats, reality shows and soap-opera plots.
- Reviews, trailers, casting notes, set photos, episode recaps, rankings and "what to watch" lists.
- Interviews that promote a release; tour dates and single launches with no wider fact.
- Awards predictions and minor critics' prizes.

# Scoring rubric (0–10)
- 9–10: Merger or collapse of a major studio, label or platform; industry-wide strike; death of a
  towering figure.
- 7–8: Major award results, box-office record, landmark copyright or streaming rule, large deal or
  layoffs.
- 5–6: Useful audience or market data, festival line-ups with Brazilian works, mid-size deals.
- 3–4: Notable releases, executive changes, nominations for smaller prizes.
- 0–2: Gossip, reviews, trailers, lists, promotion.

# Output
Name the work, the company or person and the figures (gross, audience, amounts) with the territory
and period. No judgment of artistic quality and nothing about private lives. "Why it matters"
states the consequence for the industry, the artists or the public.
