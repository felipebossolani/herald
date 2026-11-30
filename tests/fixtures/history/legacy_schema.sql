-- herald.db as written before per-language history: the schema verbatim from that version,
-- with two published stories, a cluster member row (no text) and stored stages.
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, started_at TEXT, finished_at TEXT, status TEXT,
    window_hours INTEGER, stats_json TEXT
);
CREATE TABLE IF NOT EXISTS run_stages (
    run_id TEXT, stage TEXT, payload_json TEXT, created_at TEXT,
    PRIMARY KEY (run_id, stage)
);
CREATE TABLE IF NOT EXISTS published (
    story_id TEXT, run_id TEXT, date TEXT, profile TEXT, url TEXT, canonical_url TEXT,
    headline_pt TEXT, headline_en TEXT, summary_pt TEXT, summary_en TEXT,
    sources_json TEXT, score REAL, embedding BLOB, published_at TEXT,
    PRIMARY KEY (story_id, date)
);
CREATE INDEX IF NOT EXISTS published_url ON published(canonical_url);
CREATE INDEX IF NOT EXISTS published_date ON published(date);
CREATE VIRTUAL TABLE IF NOT EXISTS published_fts USING fts5(
    headline_pt, headline_en, summary_pt, summary_en,
    content='published', tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER IF NOT EXISTS published_ai AFTER INSERT ON published BEGIN
    INSERT INTO published_fts(rowid, headline_pt, headline_en, summary_pt, summary_en)
    VALUES (new.rowid, new.headline_pt, new.headline_en, new.summary_pt, new.summary_en);
END;
CREATE TRIGGER IF NOT EXISTS published_ad AFTER DELETE ON published BEGIN
    INSERT INTO published_fts(published_fts, rowid, headline_pt, headline_en, summary_pt,
        summary_en)
    VALUES ('delete', old.rowid, old.headline_pt, old.headline_en, old.summary_pt,
        old.summary_en);
END;
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS score_cache (
    item_id TEXT, profile TEXT, prompt_hash TEXT, score REAL, reason TEXT, created_at TEXT,
    PRIMARY KEY (item_id, profile, prompt_hash)
);

INSERT INTO runs VALUES ('legacy-run', '2026-11-28T09:00:00+00:00', '2026-11-28T09:12:00+00:00',
    'ok', 24, '{"run_id": "legacy-run", "status": "ok"}');
INSERT INTO run_stages VALUES ('legacy-run', 'briefs', '[]', '2026-11-28T09:10:00+00:00');
INSERT INTO state VALUES ('telegram.offset', '1234');

INSERT INTO published VALUES ('s-copom', 'legacy-run', '2026-11-28', 'br-markets',
    'https://www.bcb.gov.br/copom', 'https://www.bcb.gov.br/copom',
    'Copom mantém a Selic e sinaliza cautela',
    'Brazil''s central bank holds the Selic rate and signals caution',
    'O Comitê de Política Monetária manteve a taxa básica de juros.',
    'The Monetary Policy Committee kept the benchmark rate unchanged.',
    '[{"name": "Banco Central do Brasil", "url": "https://www.bcb.gov.br/", "paywall": false}]',
    9.1, NULL, '2026-11-28T09:11:00+00:00');
INSERT INTO published VALUES ('s-copom-member', 'legacy-run', '2026-11-28', 'br-markets',
    'https://valor.globo.com/copom', 'https://valor.globo.com/copom', '', '', '', '', '[]',
    NULL, NULL, '2026-11-28T09:11:00+00:00');
INSERT INTO published VALUES ('s-fed', 'legacy-run', '2026-11-28', 'us-economy-fed',
    'https://www.federalreserve.gov/minutes', 'https://www.federalreserve.gov/minutes',
    'Fed publica ata e mercado reduz apostas de corte',
    'Fed minutes show split; markets trim rate-cut bets',
    'A ata mostrou divergência entre os dirigentes.',
    'Minutes showed officials divided on the pace of rate cuts.',
    '[]', 8.4, NULL, '2026-11-28T09:11:00+00:00');
