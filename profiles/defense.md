---
id: defense
names:
  pt-BR: "Defesa"
  en: "Defense"
  es: "Defensa"
  fr: "Défense"
  it: "Difesa"
  de: "Verteidigung"
  nl: "Defensie"
  pl: "Obronność"
  tr: "Savunma"
  id: "Pertahanan"
  ja: "防衛"
  ko: "국방"
description: >
  Defesa e indústria militar no mundo e no Brasil: orçamentos militares, compras e contratos de
  armas, programas de caças, navios, submarinos, mísseis e drones, exportação de armamentos,
  prontidão e doutrina das Forças Armadas, alianças como a OTAN, Embraer Defesa, Gripen, Prosub.
  Military budgets, arms contracts and exports, weapons programmes, force posture, alliances and
  the defence industry.
keywords: [defesa, Forças Armadas, Exército, Marinha, Aeronáutica, FAB, Ministério da Defesa,
  orçamento militar, caça, Gripen, KC-390, Embraer Defesa, Prosub, submarino, fragata, míssil,
  blindado, defense, defence, Pentagon, military budget, procurement, contract, fighter jet, F-35,
  warship, submarine, missile, air defense, drone, munitions, hypersonic, nuclear weapons, NATO,
  arms sale, arms exports, army, navy, air force, Lockheed Martin, RTX, BAE Systems, Rheinmetall,
  Saab]
exclude: ["re:\\b(airsoft|video ?game|videojogo|concurso público)\\b",
  sponsored,
  patrocinado]
threshold: 6.0
max_items: 3
category: topics
goes_to:
  mea-geopolitics: >-
    The course of wars, ceasefires and diplomacy in the Middle East and Africa.
  eu-politics: >-
    The course of the war in Ukraine, sanctions and European leaders' political decisions on
    security.
  apac-politics: >-
    Diplomacy, border tension and summits in Asia-Pacific.
  us-politics: >-
    US foreign policy, elections and disputes in Congress whose core is not a military programme,
    budget or force.
  space: >-
    Civil and commercial launches, satellites and space agencies.
  cybersecurity: >-
    Hacking and digital espionage, including by military units.
---
# Relevant
- Defence budgets and spending targets approved or proposed by a government, with figures.
- Arms contracts, exports, cancellations and programme milestones or failures (delays, cost
  overruns, accidents, first flights, entry into service).
- Changes in force posture, deployments, conscription, doctrine, nuclear arsenals and arms-control
  treaties.
- Industry facts: production ramp-ups, mergers, shortages of munitions, export controls.
- Brazil's Armed Forces: programmes (Gripen, Prosub, KC-390, frigates), budget and exports of
  Brazilian defence companies.

# Ignore
- Daily battlefield reports and statements by the parties to a war, with no military programme or
  capability at the core.
- Photo galleries, routine exercises, ceremonies, unit news, military history, recruitment and
  lifestyle.
- Manufacturers' brochures and trade-fair concepts with no customer, contract or test.
- Small contracts and maintenance notices; claims about secret weapons without a credible source.

# Scoring rubric (0–10)
- 9–10: New arms-control treaty or its collapse; historic change in a major power's forces or
  spending; first combat use of a new class of weapon.
- 7–8: Large contract, approved defence budget, major programme started, cancelled or in crisis;
  significant deployment or alliance decision.
- 5–6: Mid-size contract, relevant test or delivery, useful data on forces or industry.
- 3–4: Routine exercises, incremental upgrades, opinion.
- 0–2: Promotion, curiosities, ceremonies.

# Output
Name the country, the force, the system, the quantity and the value with its currency. Attribute
capability claims to whoever made them. Neutral tone: no admiration for weapons. "Why it matters"
states the effect on the balance of forces, the budget or the industry.
