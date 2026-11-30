"""Storage manager: levels, safe cleanup, decision retention with archive, suspension flag."""
import gzip
import os
import time
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from gold_ai.domain import Side
from gold_ai.memory.store import MemoryStore
from gold_ai import storage_manager as sm


def test_levels():
    assert [sm.level_for(x) for x in (10, 70, 79.9, 80, 90, 95, 99)] == \
        ["ok", "warning", "warning", "cleanup", "critical", "suspend", "suspend"]


def _store(tmp_path):
    return MemoryStore(f"sqlite:///{tmp_path}/data/t.db")


def test_cleanup_removes_only_old_logs_temp_and_archives_old_decisions(tmp_path):
    store = _store(tmp_path)
    now = datetime.now(timezone.utc)
    logs = tmp_path / "logs"
    logs.mkdir()
    old, new = logs / "old.log", logs / "new.log"
    old.write_text("x" * 1000)
    new.write_text("y")
    past = time.time() - 10 * 86400
    os.utime(old, (past, past))
    tmpf = tmp_path / "data" / "a.csv.gz.tmp"
    tmpf.write_text("z")
    os.utime(tmpf, (past, past))
    keep = tmp_path / "data" / "keep.csv.gz"
    keep.write_text("k")
    os.utime(keep, (past, past))
    from gold_ai.memory.store import DecisionRow
    with store.Session.begin() as ses:
        for days in (20, 1):
            ses.add(DecisionRow(domain="virtual", time=now - timedelta(days=days), broker="equiti", side="WAIT",
                                confidence=0.4, explanation=f"d{days}", features={}, model_version="m",
                                risk_verdict={}))
    m = sm.StorageManager(store, f"sqlite:///{tmp_path}/data/t.db", tmp_path / "data", logs)
    rep = m.cleanup("test")
    assert not old.exists() and new.exists() and not tmpf.exists() and keep.exists()
    assert rep["removed"]["app_logs"]["files"] == 1 and rep["removed"]["decisions"]["archived"] == 1
    with store.engine.connect() as c:
        left = [r[0] for r in c.exec_driver_sql("SELECT explanation FROM decisions")]
    assert left == ["d1"]
    files = list((tmp_path / "data" / "archive" / "decisions").glob("*.jsonl.gz"))
    assert len(files) == 1 and b"d20" in gzip.open(files[0]).read()
    assert store.kv_get(sm.HISTORY_KEY)[-1]["reason"] == "test"


def test_check_alerts_once_per_level_and_sets_suspension(tmp_path, monkeypatch):
    store = _store(tmp_path)
    m = sm.StorageManager(store, f"sqlite:///{tmp_path}/data/t.db", tmp_path / "data", tmp_path / "logs")
    usage = {"used": 96}
    monkeypatch.setattr(sm.shutil, "disk_usage",
                        lambda p: SimpleNamespace(total=100, used=usage["used"], free=100 - usage["used"]))
    out = m.check()
    assert out["status"]["level"] == "suspend" and out["cleanup"] is not None
    assert sm.nonessential_suspended(store)
    m.check()
    assert len(store.kv_get(sm.ALERTS_KEY)) == 1                     # no repeat alert at the same level
    usage["used"] = 50
    m.check()
    assert not sm.nonessential_suspended(store)
    assert [a["level"] for a in store.kv_get(sm.ALERTS_KEY)] == ["suspend", "ok"]
    st = m.status()
    assert st["database"]["main"] > 0 and "free_pages_bytes" in st["database"]


def test_auto_cleanup_off_still_alerts_and_suspends(tmp_path, monkeypatch):
    store = _store(tmp_path)
    m = sm.StorageManager(store, f"sqlite:///{tmp_path}/data/t.db", tmp_path / "data", tmp_path / "logs",
                          auto_cleanup=False)
    monkeypatch.setattr(sm.shutil, "disk_usage", lambda p: SimpleNamespace(total=100, used=96, free=4))
    out = m.check()
    assert out["cleanup"] is None and sm.nonessential_suspended(store)
    assert store.kv_get(sm.HISTORY_KEY) is None
