"""Compact the SQLite database without needing twice its size on disk.

`VACUUM` in WAL mode writes every page through the write-ahead log and a temp copy (about twice the data size).
`compact()` instead writes a compact copy with `VACUUM INTO`, checks it (`PRAGMA integrity_check` and row counts of
every table equal to the original), and only then replaces the original file. The service must be stopped.
"""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path


def _counts(conn) -> dict[str, int]:
    names = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]
    return {n: conn.execute(f'SELECT COUNT(*) FROM "{n}"').fetchone()[0] for n in names}


def compact(db_path: str | Path) -> dict:
    db = Path(db_path)
    tmp = db.with_name(db.stem + ".compact" + db.suffix)
    tmp.unlink(missing_ok=True)
    before = db.stat().st_size + sum(p.stat().st_size for p in (Path(f"{db}-wal"), Path(f"{db}-shm")) if p.exists())
    src = sqlite3.connect(str(db), timeout=60)
    try:
        src.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        counts = _counts(src)
        src.execute("VACUUM INTO ?", (str(tmp),))
    finally:
        src.close()
    new = sqlite3.connect(str(tmp))
    try:
        ok = new.execute("PRAGMA integrity_check").fetchone()[0]
        new_counts = _counts(new)
    finally:
        new.close()
    if ok != "ok" or new_counts != counts:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"compact copy failed verification (integrity={ok}); original left unchanged")
    for p in (Path(f"{db}-wal"), Path(f"{db}-shm")):
        p.unlink(missing_ok=True)
    os.replace(tmp, db)
    return {"before_bytes": before, "after_bytes": db.stat().st_size, "tables": counts, "integrity": ok}
