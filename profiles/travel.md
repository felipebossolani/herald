---
id: travel
names:
  pt-BR: "Viagens e Turismo"
  en: "Travel & Tourism"
  es: "Viajes y turismo"
  fr: "Voyages et tourisme"
  it: "Viaggi e turismo"
  de: "Reisen und Tourismus"
  nl: "Reizen en toerisme"
  pl: "Podróże i turystyka"
  tr: "Seyahat ve Turizm"
  id: "Wisata & Perjalanan"
  ja: "旅行・観光"
  ko: "여행·관광"
description: >
  Viagens, aviação comercial e turismo no Brasil e no mundo: companhias aéreas, rotas, aeroportos,
  greves e cancelamentos, acidentes aéreos, vistos e regras de entrada, direitos do passageiro,
  hotéis e aluguel por temporada, excesso de turistas, dados de turismo. Airlines, airports,
  routes, strikes, air safety, visas and entry rules, passenger rights, hotels, short-term rentals,
  overtourism and tourism figures.
keywords: [viagem, turismo, companhia aérea, voo, voos, aeroporto, passageiros, Latam, Gol, Azul,
  Anac, Embratur, visto, passaporte, hotel, Airbnb, cruzeiro, turistas, travel, tourism, airline,
  flight, flights, airport, passengers, Boeing, Airbus, FAA, IATA, route, visa, entry requirements,
  ETIAS, border, hotel chain, short-term rentals, cruise, overtourism, tourist tax, strike, delays]
exclude: ["re:\\b(cupom|promoção|passagens? (baratas?|a partir)|deals?|discount|sweepstakes)\\b",
  "re:\\b(credit cards?|cartão de crédito|bonus points|pontos bônus|milhas com)\\b",
  "re:\\b(\\d+ (best|melhores)|best (hotels|beaches|places)|roteiro|itinerary|bucket list|review):?\\b",
  sponsored,
  patrocinado]
threshold: 6.0
max_items: 2
category: topics
goes_to:
  autos-mobility: >-
    Cars, ride-hailing and urban transport.
  br-energy-infra: >-
    Brazilian airport concessions, auctions and works.
  defense: >-
    Military aircraft and air forces.
  br-markets: >-
    Share prices, debt and quarterly results of listed Brazilian airlines and travel companies.
---
# Relevant
- Disruption that affects many travellers: strikes, airspace closures, storms, system failures,
  airline collapses.
- Air safety: accidents, groundings, investigations with findings, orders of regulators (Anac, FAA,
  EASA).
- Rules that change a trip: visas, border systems, tourist taxes, baggage and passenger-rights law,
  limits on short-term rentals.
- The industry: airline and hotel mergers, bankruptcies, large aircraft orders, important new or
  cut routes, above all to and from Brazil.
- Tourism data with a source: arrivals, spending, records, overtourism measures.

# Ignore
- Destination guides, itineraries, "best places" lists, hotel, lounge and flight reviews.
- Fare deals, miles and credit-card offers, loyalty tips, packing advice.
- Agency and hotel promotions, trade-fair notes, appointments, awards.
- Passenger anecdotes and viral incidents with no wider consequence.

# Scoring rubric (0–10)
- 9–10: Major air disaster, grounding of a common aircraft type, closure of large airspace,
  collapse of a leading airline.
- 7–8: Nationwide strike, new visa or border rule affecting many travellers, airline merger or
  bankruptcy filing, investigation findings.
- 5–6: New routes of weight, tourism data, local rules on rentals or tourist taxes.
- 3–4: Minor routes, forecasts, executive changes.
- 0–2: Guides, deals, reviews, promotion.

# Output
Say who is affected, where, from when and what a traveller can do or claim when the source says it.
For accidents, only confirmed facts and official investigators' findings. "Why it matters" states
the effect on passengers, prices or the destination.
