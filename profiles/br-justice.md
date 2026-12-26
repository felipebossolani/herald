---
id: br-justice
names:
  pt-BR: "Justiça Brasil"
  en: "Brazil Justice & Courts"
  es: "Justicia en Brasil"
  fr: "Justice au Brésil"
  it: "Giustizia in Brasile"
  de: "Justiz in Brasilien"
  nl: "Justitie Brazilië"
  pl: "Wymiar sprawiedliwości w Brazylii"
  tr: "Brezilya Yargı"
  id: "Hukum & Peradilan Brasil"
  ja: "ブラジルの司法"
  ko: "브라질 사법"
description: >
  Justiça brasileira: decisões do STF, STJ, TST e tribunais que mudam direitos e jurisprudência,
  repercussão geral, recursos repetitivos e súmulas, CNJ, Ministério Público, operações da Polícia
  Federal, julgamentos de grande repercussão, direito do consumidor, trabalhista, tributário, penal
  e de família. Brazilian courts: precedents that change rights, the superior courts, the
  prosecution service, federal police operations and landmark trials.
keywords: [STF, STJ, TST, TSE, CNJ, tribunal, Justiça, ministro, julgamento, decisão, liminar,
  jurisprudência, repercussão geral, recurso repetitivo, súmula, tese, acórdão, habeas corpus,
  Ministério Público, MPF, PGR, Polícia Federal, operação, denúncia, réu, condenação, juiz,
  desembargador, advogado, OAB, Defensoria, indenização, trabalhista, direito do consumidor, penal,
  supersalários, recuperação judicial, Supreme Court, court ruling, Brazil]
exclude: ["re:\\b(concurso|vagas? para estágio|curso|webinar|inscrições abertas|lançamento de livro)\\b",
  "re:\\b(horóscopo|loteria)\\b",
  patrocinado]
threshold: 6.0
max_items: 3
category: brazil
goes_to:
  br-politics: >-
    Rulings and cases that decide elections, mandates, or the relations between the Supreme Court,
    Congress and the government.
  br-regulatory: >-
    Rules and rulings on banks, payments, capital markets, competition, telecom and data
    protection.
  br-markets: >-
    Court-supervised recoveries and disputes whose core is the effect on a listed company.
  br-energy-infra: >-
    Disputes over concessions, tariffs and public works.
---
# Relevant
- Binding precedents and changes of case law (STF general repercussion, STJ repetitive appeals, TST
  themes) that alter rights of workers, consumers, families, taxpayers or defendants.
- Landmark trials, convictions, acquittals and annulments with national repercussion.
- Federal Police and prosecution operations with measures ordered by a court and a stated scale.
- How justice works: CNJ rules and penalties, judges' pay, backlog data, prison policy, access to
  courts.

# Ignore
- Ceremonies, visits, courses, internal awards, civil-service exams and court office hours.
- Doctrinal articles, legal opinion columns, book launches and law-firm promotion.
- Individual or curious cases with no precedent; everyday crime reports.
- Accusations with no court act or official document behind them.

# Scoring rubric (0–10)
- 9–10: Supreme Court or STJ thesis that changes the rights of millions; historic conviction or
  annulment.
- 7–8: Binding precedent for a whole field of law; major operation or trial of national reach; CNJ
  decision that changes the judiciary.
- 5–6: Superior-court panel ruling with practical effect; relevant regional decision; justice data.
- 3–4: Trial scheduled or suspended, single-judge decisions of limited reach.
- 0–2: Institutional notes, opinion, curiosities.

# Output
Name the court and body, the case or theme number when given, the vote and who is bound by it.
Distinguish an injunction, a panel ruling and a final decision. People under investigation or on
trial are not guilty: say "investigated", "accused" or "convicted" exactly as the source supports.
"Why it matters" states whose rights or duties change.
