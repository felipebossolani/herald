"""History store: every output language is kept and searchable, old databases still open."""

import sqlite3
from pathlib import Path

from herald.pipeline.prompts import past_headline
from herald.store import Store

LEGACY = Path(__file__).parent / "fixtures" / "history" / "legacy_schema.sql"


def legacy_db(tmp_path: Path) -> Path:
    path = tmp_path / "herald.db"
    conn = sqlite3.connect(path)
    conn.executescript(LEGACY.read_text(encoding="utf-8"))
    conn.close()
    return path


def fts_ok(store: Store) -> bool:
    store.db.execute("INSERT INTO published_fts(published_fts) VALUES('integrity-check')")
    return True


def test_Should_KeepOldRowsSearchable_When_OpeningADatabaseWithLanguageColumns(tmp_path):
    store = Store(legacy_db(tmp_path))
    (copom,) = store.search_history("mantem Selic", days=3650)  # diacritics still folded
    assert copom["story_id"] == "s-copom" and copom["profile"] == "br-markets"
    assert copom["texts"] == {
        "pt-BR": {
            "headline": "Copom mantém a Selic e sinaliza cautela",
            "summary": "O Comitê de Política Monetária manteve a taxa básica de juros.",
        },
        "en": {
            "headline": "Brazil's central bank holds the Selic rate and signals caution",
            "summary": "The Monetary Policy Committee kept the benchmark rate unchanged.",
        },
    }
    assert [r["story_id"] for r in store.search_history("divided", days=3650)] == ["s-fed"]
    assert fts_ok(store)


def test_Should_KeepRunsStateAndSeenUrls_When_MigratingHistory(tmp_path):
    store = Store(legacy_db(tmp_path))
    columns = {r[1] for r in store.db.execute("PRAGMA table_info(published)")}
    assert "texts_json" in columns and not columns & {"headline_pt", "summary_en"}
    member = store.db.execute(
        "SELECT texts_json FROM published WHERE story_id='s-copom-member'"
    ).fetchone()
    assert member[0] == "{}"
    assert store.get_run("legacy-run") == {"run_id": "legacy-run", "status": "ok"}
    assert store.get_state("telegram.offset") == "1234"
    assert store.load_stage("legacy-run", "briefs") == []
    urls = {r[0] for r in store.db.execute("SELECT canonical_url FROM published")}
    assert "https://valor.globo.com/copom" in urls and len(urls) == 3  # members still count as seen


def test_Should_OpenAgain_When_TheDatabaseWasAlreadyMigrated(tmp_path):
    path = legacy_db(tmp_path)
    Store(path).close()
    store = Store(path)
    assert len(store.search_history("Selic", days=3650)) == 1 and fts_ok(store)


def test_Should_Open_When_AnotherProcessMigratedFirst(tmp_path, monkeypatch):
    path = legacy_db(tmp_path)
    Store(path).close()  # the other process (the bot, say) won the race
    answers = iter([True])  # this one still saw the old columns before taking the lock
    real = Store._legacy_history
    monkeypatch.setattr(Store, "_legacy_history", lambda self: next(answers, None) or real(self))
    store = Store(path)
    assert len(store.search_history("Selic", days=3650)) == 1 and fts_ok(store)


def test_Should_KeepIndexInSync_When_MigratedRowsArePruned(tmp_path):
    store = Store(legacy_db(tmp_path))
    store.prune(retention_days=0)
    assert store.search_history("Selic", days=3650) == [] and fts_ok(store)
    assert store.db.execute("SELECT count(*) FROM published_fts").fetchone()[0] == 0


def test_Should_SearchEveryLanguage_When_ARunWroteSeveral(tmp_path):
    store = Store(tmp_path / "herald.db")
    texts = {
        "es": {"headline": "La Fed mantiene las tasas", "summary": "Decisión unánime."},
        "fr": {"headline": "La Fed maintient ses taux", "summary": "Décision unanime."},
        "de": {"headline": "Fed lässt Zinsen unverändert", "summary": "Einstimmiger Beschluss."},
    }
    row = {"story_id": "s1", "profile": "p", "url": "u", "canonical_url": "u", "sources": []}
    store.record_published("r1", "2026-11-29", [{**row, "texts": texts}])
    for word in ("tasas", "unanime", "Zinsen"):
        (hit,) = store.search_history(word, days=3650)
        assert hit["texts"] == texts


def test_Should_PreferEnglishThenFirstLanguage_When_QuotingPastCoverage():
    assert past_headline({"pt-BR": {"headline": "a"}, "en": {"headline": "b"}}) == "b"
    assert past_headline({"de": {"headline": "c"}, "fr": {"headline": "d"}}) == "c"
