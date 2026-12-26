---
id: science
names:
  pt-BR: "Ciência"
  en: "Science"
  es: "Ciencia"
  fr: "Sciences"
  it: "Scienza"
  de: "Wissenschaft"
  nl: "Wetenschap"
  pl: "Nauka"
  tr: "Bilim"
  id: "Sains"
  ja: "科学"
  ko: "과학"
description: >
  Ciência no Brasil e no mundo: pesquisa publicada em periódicos revisados por pares, descobertas em
  física, astronomia, biologia, genética, paleontologia, neurociência e matemática, exploração
  espacial (NASA, ESA, AEB), política científica, financiamento à pesquisa (CNPq, CAPES, FAPESP,
  Finep), universidades e institutos de pesquisa.
  Science news worldwide and from Brazil: peer-reviewed research, discoveries, space exploration,
  science policy and research funding.
keywords: [ciência, cientistas, pesquisa, pesquisadores, estudo, descoberta, periódico, Nature,
  Science, Cell, PNAS, revisão por pares, FAPESP, CNPq, CAPES, Finep, universidade, USP, Unicamp,
  UFRJ, física, astronomia, telescópio, James Webb, NASA, ESA, foguete, Marte, Lua, genética,
  genoma, CRISPR, evolução, fóssil, paleontologia, neurociência, matemática, quântica, science,
  scientists, research, study, peer review, discovery, physics, astronomy, space, genome]
exclude: ["re:\\b(horóscopo|horoscope|astrologia|astrology)\\b", "re:\\b(sorteio|giveaway)\\b"]
threshold: 6.0
max_items: 3
category: topics
goes_to:
  space: >-
    Launches, spacecraft, crews, agency budgets and space companies. Discoveries in astronomy and
    planetary science stay here.
---
# Relevant
- Peer-reviewed results with broad significance: discoveries in physics, astronomy, biology,
  genetics, Earth sciences, mathematics; replications and large meta-analyses.
- Space exploration milestones: launches, landings, telescope results, mission failures.
- Brazilian science: research from Brazilian institutions with international relevance, funding
  cuts or increases (CNPq, CAPES, FAPESP, Finep), science and technology policy.
- Research integrity: retractions, fraud cases, major controversies in the scientific community.

# Ignore
- Press-release hype ("could cure", "revolutionary") without a published study or data.
- Preprints and single small studies presented as settled fact; score them low unless the
  finding is striking, and only when the item flags them as preliminary.
- Animal or cell studies sold as human breakthroughs; astrology, pseudoscience, listicles,
  "fun facts", product launches dressed as science.
- Health and medicine news (goes to health) and climate policy (goes to climate-energy), unless
  the core is the underlying research.

# Scoring rubric (0–10)
- 9–10: Landmark discovery confirmed by peer review; historic space milestone; science policy
  decision with national or global reach.
- 7–8: Important peer-reviewed result from a credible journal; significant Brazilian research or
  funding news; notable mission result.
- 5–6: Solid incremental research with clear context; interesting but niche findings.
- 3–4: Single unreplicated or preprint study, routine institutional news, opinion.
- 0–2: Hype, pseudoscience, curiosities without a study behind them.

# Output
Say what was found, by whom, where it was published and how strong the evidence is (sample size,
peer review, preprint, replication) when the source states it. Flag a single unreplicated or
preprint study as such. "Why it matters" explains the scientific or practical consequence without
overstating it.
