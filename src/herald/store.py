"""SQLite store: run history, stage snapshots, published stories, caches."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np

from .text.search import index_text, match_query

SUBSCRIBERS_SCHEMA = """
CREATE TABLE IF NOT EXISTS subscribers (
    email TEXT PRIMARY KEY, status TEXT NOT NULL, language TEXT, created_at TEXT,
    consent_at TEXT, consent_source TEXT, token TEXT NOT NULL, unsubscribed_at TEXT,
    bounced_at TEXT
);
CREATE TABLE IF NOT EXISTS chat_subscribers (
    channel TEXT NOT NULL, chat_id TEXT NOT NULL, status TEXT NOT NULL, language TEXT,
    categories TEXT NOT NULL DEFAULT '[]', created_at TEXT, consent_at TEXT,
    consent_source TEXT, unsubscribed_at TEXT,
    PRIMARY KEY (channel, chat_id)
);
"""

SCHEMA = """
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
    sources_json TEXT, score REAL, embedding BLOB, published_at TEXT, texts_json TEXT,
    PRIMARY KEY (story_id, date)
);
CREATE INDEX IF NOT EXISTS published_url ON published(canonical_url);
CREATE INDEX IF NOT EXISTS published_date ON published(date);
CREATE TABLE IF NOT EXISTS state (key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS score_cache (
    item_id TEXT, profile TEXT, prompt_hash TEXT, score REAL, reason TEXT, created_at TEXT,
    PRIMARY KEY (item_id, profile, prompt_hash)
);
CREATE TABLE IF NOT EXISTS embedding_cache (
    key BLOB PRIMARY KEY, used_at INTEGER NOT NULL, vector BLOB NOT NULL
) WITHOUT ROWID;
"""

# Full-text index over the headlines and summaries of every language in `texts_json`
# ({lang: {"headline", "summary"}}); one index row per published row, same rowid. The rows are
# written by `Store._index` (the text goes through `text.search.index_text`), and deleted here.
HISTORY_INDEX = (
    """CREATE VIRTUAL TABLE IF NOT EXISTS published_fts USING fts5(
    headlines, summaries, tokenize='unicode61 remove_diacritics 2'
)""",
    """CREATE TRIGGER IF NOT EXISTS published_ad AFTER DELETE ON published BEGIN
    DELETE FROM published_fts WHERE rowid = old.rowid;
END""",
)

# Databases written before per-language history had four fixed columns: headline_pt/summary_pt
# (pt-BR, or the first output language) and headline_en/summary_en (en, or the first one). Their
# text moves into `texts_json` under `pt-BR` and `en`, in one transaction; without its table the
# index is then rebuilt.
MIGRATE_LANGUAGE_COLUMNS = """
BEGIN;
DROP TRIGGER IF EXISTS published_ai;
DROP TRIGGER IF EXISTS published_ad;
DROP TABLE IF EXISTS published_fts;
ALTER TABLE published ADD COLUMN texts_json TEXT;
UPDATE published SET texts_json = CASE
    WHEN coalesce(headline_pt, '') || coalesce(summary_pt, '') || coalesce(headline_en, '')
        || coalesce(summary_en, '') = '' THEN '{}'
    ELSE json_object(
        'pt-BR', json_object('headline', coalesce(headline_pt, ''),
            'summary', coalesce(summary_pt, '')),
        'en', json_object('headline', coalesce(headline_en, ''),
            'summary', coalesce(summary_en, '')))
    END;
ALTER TABLE published DROP COLUMN headline_pt;
ALTER TABLE published DROP COLUMN headline_en;
ALTER TABLE published DROP COLUMN summary_pt;
ALTER TABLE published DROP COLUMN summary_en;
COMMIT;
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _connect(path: str | Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=15)
    if str(path) != ":memory:":
        conn.execute("PRAGMA journal_mode=WAL")  # readers do not block the writer
    return conn


CHAT_PENDING_HOURS = 24  # how long a /start waits for its confirmation


class Store:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if str(path) != ":memory:":
            self.path.parent.mkdir(parents=True, exist_ok=True)
        # the bot process and the daily run share these files: wait on locks instead of failing
        self.db = _connect(path)
        self.db.row_factory = sqlite3.Row
        # REPLACE must fire the FTS delete trigger, or the index keeps stale rows
        self.db.execute("PRAGMA recursive_triggers=ON")
        if self._legacy_history():
            try:
                self.db.executescript(MIGRATE_LANGUAGE_COLUMNS)
            except sqlite3.Error:
                if self.db.in_transaction:
                    self.db.rollback()
                if self._legacy_history():  # not just another process migrating first
                    raise
        self.db.executescript(SCHEMA)
        if self._stale_index():
            self._rebuild_index()
        # personal data lives in its own file so it can be kept out of caches/backups
        subs_path = ":memory:" if str(path) == ":memory:" else self.path.with_name("subscribers.db")
        self.subs = _connect(subs_path)
        self.subs.row_factory = sqlite3.Row
        self.subs.executescript(SUBSCRIBERS_SCHEMA)
        columns = {r[1] for r in self.subs.execute("PRAGMA table_info(subscribers)")}
        if "bounced_at" not in columns:  # databases created before bounce handling
            self.subs.execute("ALTER TABLE subscribers ADD COLUMN bounced_at TEXT")
            self.subs.commit()

    def _legacy_history(self) -> bool:
        return "headline_pt" in {r[1] for r in self.db.execute("PRAGMA table_info(published)")}

    def _stale_index(self) -> bool:
        """No index yet, or one filled by the insert trigger of 0.4 and before, which kept
        Japanese and Korean text in one piece (that Herald, run again, puts the trigger back)."""
        names = {r[0] for r in self.db.execute("SELECT name FROM sqlite_master")}
        return "published_ai" in names or not {"published_fts", "published_ad"} <= names

    def _rebuild_index(self) -> None:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            if not self._stale_index():  # another process did it while this one waited
                return
            self.db.execute("DROP TRIGGER IF EXISTS published_ai")
            self.db.execute("DROP TABLE IF EXISTS published_fts")
            for statement in HISTORY_INDEX:
                self.db.execute(statement)
            for row in self.db.execute("SELECT rowid, texts_json FROM published").fetchall():
                self._index(row[0], json.loads(row[1] or "{}"))

    def _index(self, rowid: int, texts: dict[str, dict[str, str]]) -> None:
        if not texts:  # an extra link of a story, or a story without text
            return
        columns = [
            index_text(" ".join(t.get(field) or "" for t in texts.values()))
            for field in ("headline", "summary")
        ]
        self.db.execute(
            "INSERT INTO published_fts(rowid, headlines, summaries) VALUES (?,?,?)",
            (rowid, *columns),
        )

    def close(self) -> None:
        self.db.close()
        self.subs.close()

    # runs -----------------------------------------------------------------
    def save_run(self, run_id: str, stats: dict[str, Any]) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO runs VALUES (?,?,?,?,?,?)",
            (
                run_id,
                stats.get("started_at"),
                stats.get("finished_at"),
                stats.get("status"),
                stats.get("window_hours"),
                json.dumps(stats, default=str),
            ),
        )
        self.db.commit()

    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT id, started_at, finished_at, status, window_hours, "
            "json_extract(stats_json, '$.dry_run') AS dry_run, "
            "json_extract(stats_json, '$.profiles') AS profiles, "
            "json_extract(stats_json, '$.edition') AS edition, "
            "json_extract(stats_json, '$.day') AS day FROM runs "
            "ORDER BY started_at DESC LIMIT ?",
            (limit,),
        )
        # profiles: the categories the run covered, [] for every enabled one
        return [{**dict(r), "profiles": json.loads(r["profiles"] or "[]")} for r in rows]

    def recent_run_stats(self, limit: int) -> list[dict[str, Any]]:
        """Stored stats of the latest `limit` runs that did fetch (not skipped days)."""
        rows = self.db.execute(
            "SELECT stats_json FROM runs WHERE status IN ('ok','partial','error') "
            "ORDER BY started_at DESC LIMIT ?",
            (limit,),
        )
        return [json.loads(r[0]) for r in rows]

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        row = self.db.execute("SELECT stats_json FROM runs WHERE id=?", (run_id,)).fetchone()
        return json.loads(row[0]) if row else None

    def save_stage(self, run_id: str, stage: str, payload: Any) -> None:
        self.db.execute(
            "INSERT OR REPLACE INTO run_stages VALUES (?,?,?,?)",
            (run_id, stage, json.dumps(payload, default=str), _now()),
        )
        self.db.commit()

    def load_stage(self, run_id: str, stage: str) -> Any | None:
        row = self.db.execute(
            "SELECT payload_json FROM run_stages WHERE run_id=? AND stage=?", (run_id, stage)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def stages(self, run_id: str) -> list[str]:
        rows = self.db.execute("SELECT stage FROM run_stages WHERE run_id=?", (run_id,))
        return [r[0] for r in rows]

    # history --------------------------------------------------------------
    def record_published(self, run_id: str, day: str, rows: list[dict[str, Any]]) -> None:
        """Rows carry `texts`: {lang: {"headline", "summary"}} for each output language."""
        for r in rows:
            emb = r.get("embedding")
            texts = r.get("texts", {})
            cur = self.db.execute(
                "INSERT OR REPLACE INTO published (story_id, run_id, date, profile, url, "
                "canonical_url, texts_json, sources_json, score, embedding, published_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    r["story_id"],
                    run_id,
                    day,
                    r["profile"],
                    r["url"],
                    r["canonical_url"],
                    json.dumps(texts, ensure_ascii=False),
                    json.dumps(r.get("sources", [])),
                    r.get("score"),
                    np.asarray(emb, dtype=np.float32).tobytes() if emb is not None else None,
                    _now(),
                ),
            )
            self._index(cur.lastrowid, texts)
        self.db.commit()

    def recent_urls(self, days: int) -> set[str]:
        # rows are keyed by local (São Paulo) day; one extra day covers the UTC offset
        since = (datetime.now(UTC) - timedelta(days=days + 1)).date().isoformat()
        rows = self.db.execute("SELECT canonical_url FROM published WHERE date >= ?", (since,))
        return {r[0] for r in rows}

    def recent_embeddings(self, days: int) -> np.ndarray | None:
        since = (datetime.now(UTC) - timedelta(days=days + 1)).date().isoformat()
        rows = self.db.execute(
            "SELECT embedding FROM published WHERE date >= ? AND embedding IS NOT NULL",
            (since,),
        ).fetchall()
        if not rows:
            return None
        return np.vstack([np.frombuffer(r[0], dtype=np.float32) for r in rows])

    def search_history(
        self, query: str, days: int = 30, profile: str | None = None, limit: int = 10
    ) -> list[dict[str, Any]]:
        since = (datetime.now(UTC) - timedelta(days=days)).date().isoformat()
        fts_query = match_query(query)
        if not fts_query:
            return []
        sql = (
            "SELECT p.story_id, p.date, p.profile, p.url, p.texts_json, p.score "
            "FROM published_fts f "
            "JOIN published p ON p.rowid = f.rowid "
            "WHERE published_fts MATCH ? AND p.date >= ?"
        )
        args: list[Any] = [fts_query, since]
        if profile:
            sql += " AND p.profile = ?"
            args.append(profile)
        sql += " ORDER BY bm25(published_fts) LIMIT ?"
        args.append(limit)
        rows = [dict(r) for r in self.db.execute(sql, args)]
        for r in rows:  # {lang: {"headline", "summary"}}, every language the run wrote
            r["texts"] = json.loads(r.pop("texts_json") or "{}")
        return rows

    # score cache ----------------------------------------------------------
    def cached_scores(
        self, keys: list[tuple[str, str, str]]
    ) -> dict[tuple[str, str], tuple[float | None, str]]:
        out: dict[tuple[str, str], tuple[float | None, str]] = {}
        for item_id, profile, phash in keys:
            row = self.db.execute(
                "SELECT score, reason FROM score_cache WHERE item_id=? AND profile=? "
                "AND prompt_hash=?",
                (item_id, profile, phash),
            ).fetchone()
            if row:
                out[(item_id, profile)] = (row[0], row[1])
        return out

    def cache_scores(self, rows: list[tuple[str, str, str, float | None, str]]) -> None:
        self.db.executemany(
            "INSERT OR REPLACE INTO score_cache VALUES (?,?,?,?,?,?)",
            [(*r, _now()) for r in rows],
        )
        self.db.commit()

    # embedding cache ------------------------------------------------------
    def cached_embeddings(self, keys: list[bytes]) -> dict[bytes, bytes]:
        out = {}
        for key in keys:
            row = self.db.execute(
                "SELECT vector FROM embedding_cache WHERE key=?", (key,)
            ).fetchone()
            if row:
                out[key] = row[0]
        return out

    def cache_embeddings(
        self, hits: list[bytes], new: dict[bytes, bytes], now: datetime, ttl: timedelta
    ) -> None:
        """Add `new` vectors, mark `hits` as used and drop those unused for `ttl`. Dropping comes
        before adding, so the new rows reuse the freed pages and the file stops growing."""
        used_at = int(now.timestamp())
        with self.db:
            self.db.executemany(
                "UPDATE embedding_cache SET used_at=? WHERE key=?", [(used_at, k) for k in hits]
            )
            self.db.execute(
                "DELETE FROM embedding_cache WHERE used_at < ?", (int((now - ttl).timestamp()),)
            )
            self.db.executemany(
                "INSERT OR REPLACE INTO embedding_cache VALUES (?,?,?)",
                [(k, used_at, v) for k, v in new.items()],
            )

    # subscribers (LGPD: explicit opt-in, unsubscribe, export, erasure) ------
    def add_subscriber(
        self, email: str, language: str, source: str, confirmed: bool = False
    ) -> str:
        """Add or update a subscriber. An active subscriber only has its language updated
        (consent is kept). A new or unsubscribed address gets a fresh token, so links in
        old emails cannot confirm a new subscription."""
        import secrets

        email = email.strip().lower()
        row = self.subs.execute(
            "SELECT status, token FROM subscribers WHERE email=?", (email,)
        ).fetchone()
        if row and row["status"] == "active":
            self.subs.execute("UPDATE subscribers SET language=? WHERE email=?", (language, email))
            self.subs.commit()
            return row["token"]
        token = row["token"] if row and row["status"] == "pending" else secrets.token_urlsafe(24)
        self.subs.execute(
            "INSERT OR REPLACE INTO subscribers (email, status, language, created_at, consent_at, "
            "consent_source, token, unsubscribed_at) VALUES (?,?,?,?,?,?,?,NULL)",
            (
                email,
                "active" if confirmed else "pending",
                language,
                _now(),
                _now() if confirmed else None,
                source,
                token,
            ),
        )
        self.subs.commit()
        return token

    def confirm_subscriber(self, token: str) -> bool:
        cur = self.subs.execute(
            "UPDATE subscribers SET status='active', consent_at=? WHERE token=? AND status='pending'",
            (_now(), token),
        )
        self.subs.commit()
        return cur.rowcount > 0

    def unsubscribe(self, email_or_token: str) -> bool:
        key = email_or_token.strip()
        cur = self.subs.execute(
            "UPDATE subscribers SET status='unsubscribed', unsubscribed_at=? "
            "WHERE (email=? OR token=?) AND status!='unsubscribed'",
            (_now(), key.lower(), key),
        )
        self.subs.commit()
        return cur.rowcount > 0

    def mark_bounced(self, email: str) -> bool:
        """A permanent delivery failure: stop mailing the address (status 'bounced')."""
        cur = self.subs.execute(
            "UPDATE subscribers SET status='bounced', bounced_at=? WHERE email=? AND status='active'",
            (_now(), email.strip().lower()),
        )
        self.subs.commit()
        return cur.rowcount > 0

    def active_subscribers(self, language: str) -> list[tuple[str, str]]:
        rows = self.subs.execute(
            "SELECT email, token FROM subscribers WHERE status='active' AND language=?",
            (language,),
        )
        return [(r[0], r[1]) for r in rows]

    def subscribers(self) -> list[dict[str, Any]]:
        return [
            dict(r)
            for r in self.subs.execute(
                "SELECT email, status, language, consent_at, consent_source, unsubscribed_at, "
                "bounced_at FROM subscribers ORDER BY email"
            )
        ]

    def export_subscriber(self, email: str) -> dict[str, Any] | None:
        row = self.subs.execute(
            "SELECT * FROM subscribers WHERE email=?", (email.strip().lower(),)
        ).fetchone()
        return dict(row) if row else None

    def delete_subscriber(self, email: str) -> bool:
        cur = self.subs.execute("DELETE FROM subscribers WHERE email=?", (email.strip().lower(),))
        self.subs.commit()
        return cur.rowcount > 0

    def prune_subscribers(self, pending_days: int = 7, unsubscribed_days: int = 30) -> int:
        """Delete unconfirmed sign-ups and unsubscribed or bounced records past their retention."""
        now = datetime.now(UTC)
        unsub_before = (now - timedelta(days=unsubscribed_days)).isoformat()
        n = self.subs.execute(
            "DELETE FROM subscribers WHERE (status='pending' AND created_at < ?) "
            "OR (status='unsubscribed' AND unsubscribed_at < ?) "
            "OR (status='bounced' AND bounced_at < ?)",
            ((now - timedelta(days=pending_days)).isoformat(), unsub_before, unsub_before),
        ).rowcount
        n += self.subs.execute(
            "DELETE FROM chat_subscribers WHERE (status='unsubscribed' AND unsubscribed_at < ?) "
            "OR (status='pending' AND created_at < ?)",
            (unsub_before, (now - timedelta(hours=CHAT_PENDING_HOURS)).isoformat()),
        ).rowcount
        self.subs.commit()
        return n

    # chat subscribers (bots): one row per (channel, chat_id), consent given in the chat ----
    def chat_subscriber(self, channel: str, chat_id: str) -> dict[str, Any] | None:
        row = self.subs.execute(
            "SELECT * FROM chat_subscribers WHERE channel=? AND chat_id=?", (channel, chat_id)
        ).fetchone()
        if row is None:
            return None
        out = dict(row)
        out["categories"] = json.loads(out["categories"])
        return out

    def request_chat(self, channel: str, chat_id: str, language: str) -> None:
        """`/start`: the consent text was shown. Keeps a short-lived pending record that the
        confirmation needs; an active subscription is left as is."""
        row = self.chat_subscriber(channel, chat_id)
        if row and row["status"] == "active":
            return
        self.subs.execute(
            "INSERT OR REPLACE INTO chat_subscribers (channel, chat_id, status, language, "
            "categories, created_at, consent_at, consent_source, unsubscribed_at) "
            "VALUES (?,?,'pending',?,'[]',?,NULL,NULL,NULL)",
            (channel, chat_id, language, _now()),
        )
        self.subs.commit()

    def subscribe_chat(self, channel: str, chat_id: str, source: str) -> bool:
        """Record consent for a chat that saw the consent text (pending, not expired)."""
        since = (datetime.now(UTC) - timedelta(hours=CHAT_PENDING_HOURS)).isoformat()
        cur = self.subs.execute(
            "UPDATE chat_subscribers SET status='active', consent_at=?, consent_source=? "
            "WHERE channel=? AND chat_id=? AND status='pending' AND created_at >= ?",
            (_now(), source, channel, chat_id, since),
        )
        self.subs.commit()
        return cur.rowcount > 0

    def update_chat(
        self,
        channel: str,
        chat_id: str,
        language: str | None = None,
        categories: list[str] | None = None,
    ) -> None:
        if language is not None:
            self.subs.execute(
                "UPDATE chat_subscribers SET language=? WHERE channel=? AND chat_id=?",
                (language, channel, chat_id),
            )
        if categories is not None:
            self.subs.execute(
                "UPDATE chat_subscribers SET categories=? WHERE channel=? AND chat_id=?",
                (json.dumps(categories), channel, chat_id),
            )
        self.subs.commit()

    def unsubscribe_chat(self, channel: str, chat_id: str) -> bool:
        cur = self.subs.execute(
            "UPDATE chat_subscribers SET status='unsubscribed', unsubscribed_at=? "
            "WHERE channel=? AND chat_id=? AND status='active'",
            (_now(), channel, chat_id),
        )
        self.subs.commit()
        return cur.rowcount > 0

    def delete_chat_subscriber(self, channel: str, chat_id: str) -> bool:
        cur = self.subs.execute(
            "DELETE FROM chat_subscribers WHERE channel=? AND chat_id=?", (channel, chat_id)
        )
        self.subs.commit()
        return cur.rowcount > 0

    def active_chat_subscribers(self, channel: str, language: str) -> list[dict[str, Any]]:
        rows = self.subs.execute(
            "SELECT chat_id, language, categories FROM chat_subscribers "
            "WHERE channel=? AND status='active' AND language=? ORDER BY chat_id",
            (channel, language),
        )
        return [{"chat_id": r[0], "language": r[1], "categories": json.loads(r[2])} for r in rows]

    def chat_subscribers(self) -> list[dict[str, Any]]:
        rows = self.subs.execute(
            "SELECT channel, chat_id, status, language, categories, consent_at, consent_source, "
            "unsubscribed_at FROM chat_subscribers ORDER BY channel, chat_id"
        )
        return [{**dict(r), "categories": json.loads(r["categories"])} for r in rows]

    # small key/value state (bot update offsets; no personal data) ------------------------
    def get_state(self, key: str) -> str | None:
        row = self.db.execute("SELECT value FROM state WHERE key=?", (key,)).fetchone()
        return row[0] if row else None

    def set_state(self, key: str, value: str) -> None:
        self.db.execute("INSERT OR REPLACE INTO state VALUES (?,?)", (key, value))
        self.db.commit()

    # retention ------------------------------------------------------------
    def prune(self, retention_days: int) -> None:
        now = datetime.now(UTC)
        self.db.execute(
            "DELETE FROM published WHERE date < ?",
            ((now - timedelta(days=retention_days)).date().isoformat(),),
        )
        self.db.execute(
            "DELETE FROM run_stages WHERE created_at < ?", ((now - timedelta(days=7)).isoformat(),)
        )
        self.db.execute(
            "DELETE FROM score_cache WHERE created_at < ?",
            ((now - timedelta(days=3)).isoformat(),),
        )
        self.db.commit()
