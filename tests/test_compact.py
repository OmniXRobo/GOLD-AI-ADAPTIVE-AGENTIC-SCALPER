import sqlite3

from gold_ai.memory.compact import compact


def test_compact_shrinks_and_keeps_rows(tmp_path):
    db = tmp_path / "t.db"
    c = sqlite3.connect(db)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE a (x TEXT)")
    c.executemany("INSERT INTO a VALUES (?)", [("x" * 500,)] * 5000)
    c.commit()
    c.execute("DELETE FROM a WHERE rowid > 100")
    c.commit()
    c.close()
    rep = compact(db)
    assert rep["integrity"] == "ok" and rep["tables"] == {"a": 100}
    assert rep["after_bytes"] < rep["before_bytes"] / 5
    assert sqlite3.connect(db).execute("SELECT COUNT(*) FROM a").fetchone()[0] == 100
