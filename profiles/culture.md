---
id: culture
names:
  pt-BR: "Cultura"
  en: "Culture"
  es: "Cultura"
  fr: "Culture"
  it: "Cultura"
  de: "Kultur"
  nl: "Cultuur"
  pl: "Kultura"
  tr: "Kültür"
  id: "Budaya"
  ja: "文化"
  ko: "문화"
description: >
  Cultura no Brasil e no mundo: cinema, séries e streaming, música, literatura e mercado editorial,
  artes visuais, teatro, prêmios (Oscar, Grammy, Jabuti, Cannes), festivais, bilheteria, política
  cultural (Ministério da Cultura, Lei Rouanet, Ancine) e a economia da cultura e do entretenimento.
  Film, TV and streaming, music, books, visual arts, awards, festivals, cultural policy and the
  business of culture and entertainment.
keywords: [cultura, cinema, filme, série, streaming, Netflix, Globoplay, bilheteria, Ancine, Lei
  Rouanet, Ministério da Cultura, música, álbum, show, turnê, festival, Rock in Rio, literatura,
  livro, editora, Flip, Jabuti, Academia Brasileira de Letras, exposição, museu, Bienal, teatro,
  Oscar, Grammy, Emmy, Cannes, Globo de Ouro, film, movie, box office, TV series, music, album,
  book, publishing, museum, exhibition, awards, festival]
exclude: ["re:\\b(BBB\\d*|reality show|fofoca|horóscopo|signos)\\b",
  "re:\\b(gossip|red carpet looks|horoscope)\\b", "re:\\b(review|crítica):"]
threshold: 6.0
max_items: 3
category: topics
goes_to:
  entertainment: >-
    Film, television, streaming and music, their awards, business and regulation. Books, visual
    arts, museums, theatre, dance, heritage and public cultural policy (Lei Rouanet, the Culture
    Ministry's budget) stay here.
---
# Relevant
- Major awards, festivals and their results (Oscar, Cannes, Grammy, Jabuti, Emmy), and Brazilian
  works or artists recognized abroad.
- Cultural policy and funding: Ministério da Cultura, Lei Rouanet, Ancine, streaming regulation,
  copyright and AI in the creative industries.
- Business of culture: box office records, streaming deals and subscriber numbers, music-industry
  and publishing-market data, mergers and closures.
- Deaths and milestones of major cultural figures; landmark exhibitions, releases and events.

# Ignore
- Celebrity gossip, reality shows, horoscopes, fashion on red carpets.
- Reviews and recommendation lists without news; trailers and teasers alone.
- Promotional pieces for releases and events.

# Scoring rubric (0–10)
- 9–10: Historic award or recognition; death of a towering cultural figure; cultural-policy or
  industry change with national or global reach.
- 7–8: Major award results, significant streaming or industry deal, box-office record, important
  policy decision.
- 5–6: Notable releases, festival line-ups, useful industry data.
- 3–4: Minor releases, interviews, opinion.
- 0–2: Gossip, reviews without news, promotion.

# Output
Be concrete: work, artist, award, figures (box office, audience, amounts) with period. Neutral
tone, no judgment of artistic quality. "Why it matters" states the cultural or business
consequence.
