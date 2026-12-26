---
id: br-politics
names:
  pt-BR: "Política Brasil"
  en: "Brazil Politics"
  es: "Política brasileña"
  fr: "Politique brésilienne"
  it: "Politica brasiliana"
  de: "Brasilianische Politik"
  nl: "Braziliaanse politiek"
  pl: "Polityka w Brazylii"
  tr: "Brezilya Siyaseti"
  id: "Politik Brasil"
  ja: "ブラジル政治"
  ko: "브라질 정치"
description: >
  Política brasileira: Presidência, Congresso Nacional (Câmara e Senado), votações, medidas
  provisórias, PECs, STF e decisões judiciais com impacto institucional, eleições, partidos,
  governadores, relações entre Poderes e política externa do Brasil.
  Brazilian federal politics, Congress, Supreme Court, elections and institutions.
keywords: [Lula, Congresso, Câmara, Senado, Hugo Motta, Davi Alcolumbre, STF, ministro, PEC,
  medida provisória, MP, projeto de lei, votação, plenário, CPI, eleição, eleições 2026, TSE,
  partido, PL, PT, governador, Itamaraty, Planalto, emenda parlamentar]
exclude: ["re:\\b(horóscopo|novela|bbb\\d*|futebol)\\b", fofoca]
threshold: 6.5
max_items: 4
category: brazil
goes_to:
  br-justice: >-
    Rulings, trials and police operations that do not decide elections, mandates or the relations
    between the branches of government.
---
# Relevant
- Votes and decisions in Congress (approval, rejection, urgency) of bills, PECs and MPs with
  national effect.
- Supreme Court (STF) and TSE decisions with institutional, electoral or economic consequences.
- Executive actions: decrees, cabinet changes, vetoes, relations with Congress.
- Election developments based on facts (official candidacies, court rulings, registered polls from
  established institutes with methodology cited).
- Brazil's foreign policy decisions with economic or diplomatic weight.

# Ignore
- Opinion columns, partisan commentary, speculation about intentions, social media spats.
- Local politics without national effect; personal lives of politicians.
- Unregistered or unsourced polls.

# Scoring rubric (0–10)
- 9–10: Constitutional amendment or landmark law approved; STF ruling reshaping institutions or the
  economy; major cabinet change (e.g. Finance minister).
- 7–8: Relevant vote in one house, important MP or veto, significant court decision, formal
  election milestone.
- 5–6: Procedural steps on important bills (committee approval, rapporteur report).
- 3–4: Statements and negotiations without outcomes.
- 0–2: Noise, opinion.

# Output
State only verifiable facts: who decided what, vote counts when available, next procedural step.
When outlets across the spectrum frame the story differently, report the common facts and attribute
each claim to its author. No adjectives that judge, no predictions. "Why it matters" explains the
institutional, fiscal or regulatory consequence.
