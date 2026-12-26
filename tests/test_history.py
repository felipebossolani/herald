"""History store: every output language is kept and searchable, old databases still open."""

import sqlite3
from pathlib import Path

from herald.pipeline.prompts import past_headline
from herald.store import Store
from herald.text.search import match_query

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


ROW = {"profile": "p", "url": "u", "canonical_url": "u", "sources": []}


def stored(store: Store, **headlines: str) -> None:
    rows = [
        {**ROW, "story_id": sid, "texts": {"x": {"headline": text, "summary": ""}}}
        for sid, text in headlines.items()
    ]
    store.record_published("r1", "2026-11-29", rows)


def found(store: Store, query: str) -> list[str]:
    return [r["story_id"] for r in store.search_history(query, days=3650)]


def test_Should_FindAWordInsideARun_When_SearchingJapaneseAndKorean():
    store = Store(":memory:")
    stored(
        store,
        boj="日銀が金利を引き上げ、トヨタ自動車は値上げへ",
        tokyo="東京都の新予算",
        kyoto="京都で会議、ＡＩ規制を協議",
        bok="한국은행이 기준금리를 동결했다",
    )
    assert found(store, "金利") == ["boj"]
    assert found(store, "引き上げ") == ["boj"]
    assert found(store, "トヨタ") == ["boj"]
    assert found(store, "日銀の利上げで金利はどうなる")[0] == "boj"  # a whole headline
    assert found(store, "東京") == ["tokyo"]
    assert found(store, "AI規制") == ["kyoto"]  # full-width letters in the text
    assert found(store, "금리") == ["bok"]
    assert found(store, "기준금리가") == ["bok"]  # another particle than the text's
    assert found(store, "株価") == [] and found(store, "_ ?!") == []


def test_Should_IgnoreDottedAndStrokedLetters_When_SearchingTurkishAndPolish():
    store = Store(":memory:")
    stored(store, tr="İstanbul'da yatırım arttı", pl="Złoty umacnia się w Łodzi")
    for query in ("YATIRIM", "yatırım", "yatirim", "istanbul", "İSTANBUL"):
        assert found(store, query) == ["tr"], query
    for query in ("zloty", "ZŁOTY", "lodzi"):
        assert found(store, query) == ["pl"], query


def test_Should_FollowTheNewText_When_AStoryIsRecordedAgain():
    store = Store(":memory:")
    stored(store, a="日銀が利上げ", b="米国の雇用統計")
    stored(store, a="日銀が据え置き")
    assert found(store, "利上げ") == []
    assert found(store, "据え置き") == ["a"] and found(store, "雇用") == ["b"]


OLD_TRIGGER = """
DROP TABLE published_fts;
CREATE VIRTUAL TABLE published_fts USING fts5(
    headlines, summaries, tokenize='unicode61 remove_diacritics 2'
);
CREATE TRIGGER published_ai AFTER INSERT ON published BEGIN
    INSERT INTO published_fts(rowid, headlines, summaries)
    SELECT new.rowid, group_concat(json_extract(value, '$.headline'), ' '),
        group_concat(json_extract(value, '$.summary'), ' ')
    FROM json_each(coalesce(new.texts_json, '{}'));
END;
INSERT INTO published (story_id, date, profile, url, texts_json) VALUES
    ('old', '2026-11-28', 'p', 'u', '{"ja": {"headline": "日銀が金利を据え置き", "summary": ""}}'),
    ('extra-link', '2026-11-28', 'p', 'u', '{}');
"""


def test_Should_ReindexOldRows_When_OpeningADatabaseOfAnEarlierVersion(tmp_path):
    path = tmp_path / "herald.db"
    Store(path).close()
    conn = sqlite3.connect(path)
    conn.executescript(OLD_TRIGGER)
    before = conn.execute("SELECT count(*) FROM published_fts WHERE published_fts MATCH '金利'")
    assert before.fetchone()[0] == 0
    conn.close()
    for _ in range(2):  # the second opening finds nothing left to do
        store = Store(path)
        assert found(store, "金利") == ["old"]
        store.close()


def test_Should_QuoteEveryTerm_When_BuildingTheQuery():
    assert match_query('Fed "OR" NEAR(') == '"Fed" OR "OR" OR "NEAR"'
    assert match_query("  ") == ""
