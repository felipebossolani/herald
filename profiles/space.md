---
id: space
names:
  pt-BR: "Espaço"
  en: "Space"
  es: "Espacio"
  fr: "Espace"
  it: "Spazio"
  de: "Raumfahrt"
  nl: "Ruimtevaart"
  pl: "Kosmos"
  tr: "Uzay"
  id: "Antariksa"
  ja: "宇宙"
  ko: "우주"
description: >
  Exploração e indústria espacial no mundo e no Brasil: lançamentos, foguetes, missões tripuladas e
  robóticas, Lua e Marte, estações espaciais, satélites e constelações, NASA, ESA, SpaceX, Blue
  Origin, China, Índia, política e orçamento espacial, Alcântara, AEB e Inpe. Launches, rockets,
  crewed and robotic missions, satellites, space agencies and companies, space policy and budgets.
keywords: [espaço, espacial, foguete, lançamento, satélite, astronauta, estação espacial, Lua,
  Marte, sonda, AEB, Inpe, Alcântara, NASA, ESA, SpaceX, Starship, Falcon 9, Starlink, Blue Origin,
  New Glenn, Artemis, ISS, rocket, launch, launcher, satellite, orbit, spacecraft, astronaut, crew,
  lunar lander, Mars, space station, Ariane 6, ULA, Vulcan, Rocket Lab, ISRO, Chang'e,
  constellation, space debris]
exclude: ["re:\\b(horóscopo|horoscope|astrologia|astrology|ovni|ufo|alien[ií]genas?)\\b",
  "re:\\b(best telescopes?|telescope deals?|lego)\\b",
  sponsored]
threshold: 6.0
max_items: 2
category: topics
goes_to:
  science: >-
    Astronomy, cosmology and planetary-science discoveries, where the finding and not the mission
    is the news.
  defense: >-
    Missiles, military space forces and spy satellites whose core is a military programme.
  startups-vc: >-
    Funding rounds of space startups.
---
# Relevant
- Launches and missions that achieve or fail something new: first flights, landings, crew flights,
  losses, anomalies and their investigations.
- Decisions of space agencies and governments: budgets, cancelled or approved missions, treaties,
  licences.
- The space industry: launch contracts, constellations, spectrum and orbit rules, major company
  results.
- Space debris, re-entries and solar storms with a concrete effect on Earth or in orbit.
- Brazil: the Alcântara launch centre, AEB, Inpe satellites and international agreements.

# Ignore
- Routine launches of an operational rocket, such as one more batch of Starlink satellites, with
  nothing unusual.
- Skywatching tips, "what to see tonight", photos of the day, telescope reviews and deals, science
  fiction.
- UFO claims, asteroid scares with no real risk, distant plans with no money or contract behind
  them.

# Scoring rubric (0–10)
- 9–10: Historic first (crewed landing, new crewed vehicle), loss of a crew or a flagship mission.
- 7–8: Important mission success or failure, major programme or budget decision, first flight of a
  new rocket, large contract.
- 5–6: Notable but expected milestone, mid-size contract, relevant regulatory step.
- 3–4: Routine launches, tests with no result, interviews.
- 0–2: Skywatching, curiosities, reviews, promotion.

# Output
Name the mission, the vehicle, the operator, the date and what was achieved or lost. Separate what
has happened from what is planned. "Why it matters" states the effect on the programme, the
industry or services on Earth.
