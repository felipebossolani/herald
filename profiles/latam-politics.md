---
id: latam-politics
names:
  pt-BR: "Política América Latina"
  en: "Latin America Politics"
  es: "Política latinoamericana"
  fr: "Politique en Amérique latine"
  it: "Politica latinoamericana"
  de: "Politik in Lateinamerika"
description: >
  Política na América Latina: Argentina, México, Chile, Colômbia, Peru e Uruguai. Eleições,
  governos, Congresso, crises institucionais, segurança, migração e relações com o Brasil,
  Mercosul, EUA e China. Latin American politics: elections, presidents and cabinets, congress,
  courts, protests, security, migration, regional diplomacy and relations with Brazil.
keywords: [elecciones, elección, presidente, presidenta, gobierno, Congreso, Senado, Cámara de
  Diputados, ministro, gabinete, Corte Suprema, juicio político, balotaje, segunda vuelta,
  oposición, protestas, Milei, Sheinbaum, Kast, Boric, Petro, Orsi, Mercosur, Mercosul,
  Itamaraty, Lula, OEA, CELAC, Venezuela, Maduro, narcotráfico, migración, eleição, election,
  Latin America]
keyword_languages: [es, pt, en]
exclude: ["re:\\b(horóscopo|lotería|quiniela|farándula|telenovela)\\b", patrocinado]
threshold: 6.0
max_items: 4
category: latam
---
# Relevant
- Presidential, legislative and regional elections, runoffs and referendums; government
  formation, cabinet changes, impeachments and resignations in Argentina, Mexico, Chile, Colombia,
  Peru and Uruguay (and other Latin American countries when the story is regional).
- Congress votes on major reforms (pensions, labor, judiciary, constitution, security).
- Institutional crises: court rulings against governments, states of emergency, mass protests.
- Diplomacy that touches Brazil: Mercosur, the Mercosur–EU agreement, border and energy deals,
  Venezuela, relations with the US and China, OAS and CELAC summits.
- Security and organized crime with national impact (cartels, drug trafficking, migration flows).

# Ignore
- Polls without a trend change, local politics without national impact, personal scandals
  without political consequence.
- Opinion columns without new facts; crime stories without a policy angle.
- Economic data and central bank decisions (they go to latam-economy).

# Scoring rubric (0–10)
- 9–10: Presidential election result or runoff, government collapse or impeachment, constitutional
  crisis, breakdown or breakthrough in relations with Brazil or in Mercosur.
- 7–8: Major reform passed or defeated, cabinet reshuffle in a key ministry, big protest wave,
  national election campaign milestone, summit decision involving Brazil.
- 5–6: Notable but contained developments; congressional fights with a clear stake.
- 3–4: Routine statements, minor disputes, local races.
- 0–2: Noise.
Score higher when the story affects Brazil directly (trade, Mercosur, borders, energy,
migration) or shifts the region's political balance.

# Output
Name the country in the headline or first sentence. Report facts common to the coverage and
attribute claims to who made them. "Why it matters" states the political consequence, and the
link to Brazil when the coverage supports one.
