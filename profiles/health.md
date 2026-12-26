---
id: health
names:
  pt-BR: "Saúde"
  en: "Health"
  es: "Salud"
  fr: "Santé"
  it: "Salute"
  de: "Gesundheit"
  nl: "Gezondheid"
  pl: "Zdrowie"
  tr: "Sağlık"
  id: "Kesehatan"
  ja: "医療・健康"
  ko: "건강·의료"
description: >
  Saúde pública e medicina no Brasil e no mundo: SUS e Ministério da Saúde, Anvisa, Fiocruz,
  Butantan, vacinação, epidemias e surtos (dengue, gripe, covid, mpox), aprovação de medicamentos e
  vacinas, ensaios clínicos, planos de saúde e ANS, OMS e OPAS, FDA, CDC, NIH e EMA.
  Public health and medicine in Brazil and worldwide: outbreaks, vaccines, drug approvals,
  clinical trials, health systems and health policy.
keywords: [saúde, SUS, Ministério da Saúde, Anvisa, Fiocruz, Butantan, ANS, plano de saúde,
  vacina, vacinação, epidemia, surto, dengue, chikungunya, gripe, influenza, covid, mpox, sarampo,
  medicamento, remédio, ensaio clínico, câncer, Alzheimer, obesidade, Ozempic, hospital, OMS, OPAS,
  health, public health, WHO, FDA, CDC, NIH, EMA, vaccine, outbreak, pandemic, drug approval,
  clinical trial, Medicare, Medicaid]
exclude: ["re:\\b(dieta milagrosa|emagre[çc]a já|receita fit|horóscopo)\\b",
  "re:\\b(celebrity diet|weight loss tips)\\b"]
threshold: 6.0
max_items: 3
category: topics
---
# Relevant
- Outbreaks and epidemics: case numbers, deaths, emergency declarations (Brazil, WHO, CDC).
- Vaccines and drugs: regulatory approvals and rejections (Anvisa, FDA, EMA), incorporation into
  SUS, shortages, price and access decisions.
- Clinical trials with published phase 2/3 results; large, well-designed studies that change
  practice.
- Health policy: SUS funding and programs, Ministério da Saúde decisions, ANS rules and health
  insurance market, US and European health policy with global reach.

# Ignore
- Press-release hype about cures and breakthroughs without trial data.
- Single small or observational studies presented as proof of cause; score them low and only when
  flagged as preliminary.
- Wellness, diet and fitness tips, celebrity health, supplement marketing.
- Hospital or company promotion without news.

# Scoring rubric (0–10)
- 9–10: Public-health emergency declared or lifted; landmark drug or vaccine approval; major
  national health policy change.
- 7–8: Significant outbreak update, important approval or SUS incorporation, practice-changing
  phase 3 result, relevant ANS or health-insurance decision.
- 5–6: Useful epidemiological data, mid-size policy or regulatory news.
- 3–4: Single preliminary studies, routine campaigns, opinion.
- 0–2: Wellness tips, hype, promotion.

# Output
Be concrete: disease, numbers with period and baseline, who decided or published, the phase and
size of a trial. Flag preliminary or unreplicated findings as such. Never give medical advice.
"Why it matters" states the effect on patients, the health system or the health sector.
