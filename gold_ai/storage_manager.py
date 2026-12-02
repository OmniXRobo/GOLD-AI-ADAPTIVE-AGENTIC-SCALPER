"""Automatic storage management for the VPS (docs/STORAGE.md).

Levels of disk usage on the drive that holds the database:
  < 70 %  ok
  >= 70 % warning   - administrator alert
  >= 80 % cleanup   - safe cleanup runs at once (old logs, temp files, analysis-record retention)
  >= 90 % critical  - critical administrator alert (plus the cleanup)
  >= 95 % suspend   - non-essential data-intensive work (research lanes' backtests, self-healing backtests,
                      trade-history replay) pauses; tick collection, open-position management and the risk
                      engine keep running.

"Safe cleanup" never touches trades, users, the audit log, configuration or the tick archive. It removes:
  - the app's own log files older than `log_retention_days` (files still being written are skipped),
  - temporary files (`*.tmp`) under the data directory older than `temp_retention_hours`,
  - decision/analysis records older than `analysis_retention_days`, after writing them to a monthly gzip file
    under <data_dir>/archive/decisions (written and read back before the rows are deleted),
  - files in owner-listed extra log folders (e.g. MT5 terminal logs) older than `log_retention_days`.
Every run is recorded (bytes recovered, what was removed) in kv_state["storage:history"].
"""
from __future__ import annotations

import gzip
import json
import logging
import os
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import text

log = logging.getLogger(__name__)

LEVELS = (("suspend", 95.0), ("critical", 90.0), ("cleanup", 80.0), ("warning", 70.0))
HISTORY_KEY = "storage:history"
ALERTS_KEY = "storage:alerts"
SUSPEND_KEY = "storage:suspend_nonessential"


@dataclass
class StoragePolicy:
    log_retention_days: int = 7
    temp_retention_hours: int = 24
    analysis_retention_days: int = 14
    extra_log_dirs: list[str] = field(default_factory=list)


def level_for(pct: float) -> str:
    for name, threshold in LEVELS:
        if pct >= threshold:
            return name
    return "ok"


def _db_path(url: str) -> Path | None:
    return Path(url.removeprefix("sqlite:///")) if url.startswith("sqlite:///") and ":memory:" not in url else None


def _size(p: Path) -> int:
    try:
        return p.stat().st_size
    except OSError:
        return 0


class StorageManager:
    def __init__(self, store, database_url: str, data_dir: str | Path, log_dir: str | Path = "logs",
                 policy: StoragePolicy | None = None, clock=None, auto_cleanup: bool = True):
        self.store = store
        self.db = _db_path(database_url)
        self.data_dir = Path(data_dir)
        self.log_dir = Path(log_dir)
        self.policy = policy or StoragePolicy()
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.auto_cleanup = auto_cleanup

    # -- measurement -------------------------------------------------------------
    def status(self) -> dict:
        target = self.db.parent if self.db else self.data_dir
        target = target if target.exists() else Path(".")
        du = shutil.disk_usage(target)
        pct = 100.0 * du.used / du.total if du.total else 0.0
        db = {}
        if self.db is not None:
            files = {"main": self.db, "wal": Path(f"{self.db}-wal"), "shm": Path(f"{self.db}-shm")}
            db = {k: _size(v) for k, v in files.items()}
            try:
                with self.store.engine.connect() as c:
                    ps = c.execute(text("PRAGMA page_size")).scalar() or 0
                    free = c.execute(text("PRAGMA freelist_count")).scalar() or 0
                db["free_pages_bytes"] = int(ps * free)
            except Exception:                         # not SQLite, or locked: leave it out
                pass
        hist = self.store.kv_get(HISTORY_KEY, []) or []
        last = hist[-1] if hist else None
        return {
            "time": self.clock().isoformat(), "disk_total": du.total, "disk_used": du.used, "disk_free": du.free,
            "used_pct": round(pct, 2), "level": level_for(pct), "database": db,
            "archive_bytes": sum(_size(p) for p in (self.data_dir / "tick_archive").rglob("*") if p.is_file())
            if (self.data_dir / "tick_archive").exists() else 0,
            "last_cleanup": last.get("time") if last else None,
            "last_recovered_bytes": last.get("recovered_bytes") if last else None,
            "suspended_nonessential": bool(self.store.kv_get(SUSPEND_KEY, False)),
            "alerts": (self.store.kv_get(ALERTS_KEY, []) or [])[-20:],
            "policy": self.policy.__dict__, "auto_cleanup": self.auto_cleanup,
        }

    # -- cleanup -----------------------------------------------------------------
    def _old_files(self, root: Path, pattern: str, older_than: datetime) -> list[Path]:
        if not root.exists():
            return []
        cutoff = older_than.timestamp()
        return [p for p in root.rglob(pattern) if p.is_file() and p.stat().st_mtime < cutoff]

    def _remove(self, paths: list[Path]) -> tuple[int, int, int]:
        n = freed = skipped = 0
        for p in paths:
            size = _size(p)
            try:
                p.unlink()
                n += 1
                freed += size
            except OSError:                           # still open (Windows) or permission: leave it
                skipped += 1
        return n, freed, skipped

    def archive_old_decisions(self, older_than: datetime) -> dict:
        """Writes decisions older than the cutoff to <data_dir>/archive/decisions/<YYYY-MM>.jsonl.gz, verifies the
        written count, then deletes exactly those rows."""
        with self.store.engine.connect() as c:
            res = c.execute(text("SELECT * FROM decisions WHERE time < :t ORDER BY id"), {"t": older_than.astimezone(timezone.utc).replace(tzinfo=None).isoformat(sep=" ")})
            cols = list(res.keys())
            rows = [dict(zip(cols, r)) for r in res]
        if not rows:
            return {"archived": 0}
        out_dir = self.data_dir / "archive" / "decisions"
        out_dir.mkdir(parents=True, exist_ok=True)
        by_month: dict[str, list[dict]] = {}
        for r in rows:
            by_month.setdefault(str(r["time"])[:7], []).append(r)
        for month, rs in by_month.items():
            p = out_dir / f"{month}.jsonl.gz"
            before = 0
            if p.exists():
                with gzip.open(p, "rt", encoding="utf-8") as f:
                    before = sum(1 for _ in f)
            with gzip.open(p, "at", encoding="utf-8") as f:
                for r in rs:
                    f.write(json.dumps(r, default=str) + "\n")
            with gzip.open(p, "rt", encoding="utf-8") as f:
                after = sum(1 for _ in f)
            if after != before + len(rs):
                raise OSError(f"decision archive verify failed for {p}; no rows deleted")
        ids = [r["id"] for r in rows]
        deleted = 0
        with self.store.engine.begin() as c:
            for i in range(0, len(ids), 500):
                chunk = ids[i:i + 500]
                q = text(f"DELETE FROM decisions WHERE id IN ({','.join(str(int(x)) for x in chunk)})")
                deleted += c.execute(q).rowcount
        return {"archived": deleted, "months": sorted(by_month)}

    def cleanup(self, reason: str = "scheduled") -> dict:
        now = self.clock()
        pol = self.policy
        before = shutil.disk_usage(self.data_dir if self.data_dir.exists() else Path(".")).free
        report: dict = {"time": now.isoformat(), "reason": reason, "removed": {}}
        logs = self._old_files(self.log_dir, "*.log", now - timedelta(days=pol.log_retention_days))
        n, freed, skipped = self._remove(logs)
        report["removed"]["app_logs"] = {"files": n, "bytes": freed, "skipped_in_use": skipped}
        tmps = self._old_files(self.data_dir, "*.tmp", now - timedelta(hours=pol.temp_retention_hours))
        n, freed, skipped = self._remove(tmps)
        report["removed"]["temp_files"] = {"files": n, "bytes": freed, "skipped_in_use": skipped}
        extra_n = extra_b = 0
        for d in pol.extra_log_dirs:
            n, freed, _ = self._remove(self._old_files(Path(os.path.expandvars(d)), "*",
                                                       now - timedelta(days=pol.log_retention_days)))
            extra_n, extra_b = extra_n + n, extra_b + freed
        report["removed"]["extra_logs"] = {"files": extra_n, "bytes": extra_b}
        if pol.analysis_retention_days:
            try:
                report["removed"]["decisions"] = self.archive_old_decisions(
                    now - timedelta(days=pol.analysis_retention_days))
            except Exception as e:
                report["removed"]["decisions"] = {"error": f"{type(e).__name__}: {e}"}
        after = shutil.disk_usage(self.data_dir if self.data_dir.exists() else Path(".")).free
        report["recovered_bytes"] = max(0, after - before)
        report["file_bytes_removed"] = sum(v.get("bytes", 0) for v in report["removed"].values()
                                           if isinstance(v, dict))
        hist = list(self.store.kv_get(HISTORY_KEY, []) or [])
        hist.append(report)
        self.store.kv_set(HISTORY_KEY, hist[-200:])
        self.store.audit("storage", "storage_cleanup", report)
        return report

    # -- the periodic check ----------------------------------------------------------
    def _alert(self, level: str, st: dict) -> None:
        alerts = list(self.store.kv_get(ALERTS_KEY, []) or [])
        if alerts and alerts[-1].get("level") == level:
            return                                    # one alert per level change, not one per check
        rec = {"time": st["time"], "level": level, "used_pct": st["used_pct"], "disk_free": st["disk_free"]}
        alerts.append(rec)
        self.store.kv_set(ALERTS_KEY, alerts[-200:])
        self.store.audit("storage", f"storage_{level}", rec)
        (log.warning if level != "ok" else log.info)("storage level %s: %.1f%% used", level, st["used_pct"])

    def check(self) -> dict:
        st = self.status()
        level = st["level"]
        self._alert(level, st)
        out = {"status": st, "cleanup": None}
        if self.auto_cleanup and level in ("cleanup", "critical", "suspend"):
            out["cleanup"] = self.cleanup(reason=f"disk {st['used_pct']}% ({level})")
            st = self.status()
            level = st["level"]
        suspend = level == "suspend"
        if bool(self.store.kv_get(SUSPEND_KEY, False)) != suspend:
            self.store.kv_set(SUSPEND_KEY, suspend)
            self.store.audit("storage", "nonessential_suspended" if suspend else "nonessential_resumed",
                             {"used_pct": st["used_pct"]})
        out["status"] = st
        return out


def nonessential_suspended(store) -> bool:
    """True while disk usage is at the 95 % level; research and replay workers skip their run."""
    try:
        return bool(store.kv_get(SUSPEND_KEY, False))
    except Exception:
        return False

