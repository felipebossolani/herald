---
id: cybersecurity
names:
  pt-BR: "Cibersegurança"
  en: "Cybersecurity"
  es: "Ciberseguridad"
  fr: "Cybersécurité"
  it: "Cybersicurezza"
  de: "Cybersicherheit"
  nl: "Cyberbeveiliging"
  pl: "Cyberbezpieczeństwo"
  tr: "Siber Güvenlik"
  id: "Keamanan Siber"
  ja: "サイバーセキュリティ"
  ko: "사이버 보안"
description: >
  Segurança digital no Brasil e no mundo: ataques e ransomware, vazamentos de dados, falhas
  exploradas em softwares muito usados, espionagem e grupos ligados a Estados, prisões e operações
  policiais contra o cibercrime, fraudes digitais em larga escala, normas e multas de segurança.
  Cyberattacks, ransomware, data breaches, exploited vulnerabilities, state-backed hacking,
  cybercrime takedowns, large-scale digital fraud and security rules, in Brazil and worldwide.
keywords: [cibersegurança, segurança cibernética, ciberataque, ataque hacker, hacker, ransomware,
  malware, vazamento de dados, dados vazados, phishing, vulnerabilidade, falha de segurança, golpe
  digital, cibercrime, CERT.br, cybersecurity, cyberattack, hackers, data breach, breach,
  vulnerability, zero-day, exploit, CVE, patch, botnet, spyware, espionage, DDoS, supply chain
  attack, CISA, NCSC, threat actor, extortion]
exclude: ["re:\\b(webinar|whitepaper|ebook|buyer's guide|cupom|desconto)\\b",
  "re:\\b(best|melhores) (vpn|antiv[ií]rus|password managers?)\\b",
  sponsored,
  patrocinado]
threshold: 6.0
max_items: 3
category: topics
goes_to:
  global-tech-ai: >-
    AI models, chips, cloud and developer tools whose core is not an attack, a flaw or a security
    rule.
  defense: >-
    Weapons and military operations with no hacking or digital espionage at their core.
  br-fintech: >-
    Pix and banking fraud-prevention rules and products, unless the core is an attack or a leak.
---
# Relevant
- Attacks with real-world effect: ransomware or outages at companies, hospitals, governments, banks
  and infrastructure; who was hit, how many people and what stopped working.
- Data breaches with a confirmed scale or a sensitive kind of data, above all those that affect
  people or institutions in Brazil.
- Vulnerabilities being exploited, or critical ones in software many organisations run, and
  emergency patch orders.
- State-backed hacking and spyware attributed by a government or a named research team.
- Arrests, takedowns, sentences and sanctions against cybercrime; fines and binding security rules.

# Ignore
- Vendor product launches, partnerships, awards, sponsored reports and surveys made to sell a tool.
- Routine patch notes, long CVE lists and proof-of-concept write-ups with no sign of exploitation
  or broad reach.
- Generic safety tips, "how to protect yourself" lists, VPN and antivirus reviews and deals.
- Breach claims made only by the attackers: score them low unless the victim or a credible outlet
  confirms.

# Scoring rubric (0–10)
- 9–10: Attack that disrupts a country's essential services or a flaw exploited worldwide; breach
  of a large part of a population.
- 7–8: Confirmed breach or ransomware at a major company or public body; critical flaw under active
  exploitation; large takedown; landmark fine or rule.
- 5–6: Confirmed incident of limited reach; notable new campaign documented by credible
  researchers.
- 3–4: Routine patches, unconfirmed claims, research with no wider effect.
- 0–2: Product promotion, tips, reviews, event announcements.

# Output
Name the victim, the attacker only when attributed (and by whom), the product and version affected,
the number of people or systems and whether a fix exists. Never describe how to carry out an
attack. "Why it matters" states who is exposed and what changes for them.
