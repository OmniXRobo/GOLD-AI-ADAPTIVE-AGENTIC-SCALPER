"""Owner-approved fresh start of the virtual trading environment (docs/audit/STORAGE_AUDIT_2026-11-30.md).

Every item is opt-in by its inventory id (A1..A8). Before anything is deleted, all affected rows are written to
one gzip JSON-lines archive and read back; the counts must match or nothing is deleted. Rows that are never
touched: users and logins, the audit log, forward (Memory B) and real (Memory D) trades, news history, collector
cursors, symbol specs.

A compact summary of the archived virtual history (per symbol, style, entry rule, exit, cost bucket) is kept in
`kv_state["learning:prior_history_summary"]` so the new adaptive cycle can see which patterns lost, without
training on the old trades.

The service must be stopped while this runs: the live engines keep their state in memory and would write it back.
"""
from __future__ import annotations

import gzip
import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import text

from ..domain import MemoryDomain

ITEMS = {
    "A1": "virtual trade history (mem_c_virtual_trades)",
    "A2": "open virtual and research-lane positions (kv '*:open'), archived and cleared",
    "A3": "decision/signal records (decisions)",
    "A4": "historical optimisation/self-healing trades and runs (mem_a_historical_trades, runs)",
    "A5": "obsolete strategy/model versions (model_registry)",
    "A6": "learning state: virtual/research equity, models, params, self-healing, trade-learner and review history",
    "A7": "ticks of symbols no longer collected (archived to gzip first)",
    "A8": "ticks of a broker that is not configured (e.g. a one-hour Exness test)",
}

# kv keys removed by A6 (prefixes) and kept no matter what
# strategy_investigations (owner safety-lock decisions) is kept: deleting it would re-open locks the owner closed.
_A6_PREFIXES = ("virtual:", "research:", "self_healing", "trade_learner", "adaptive_review:history")
_KV_KEEP_EXACT = {"users", "news_released_events", "incidents"}
SUMMARY_KEY = "learning:prior_history_summary"


@dataclass
class ResetPlan:
    items: list[str]
    counts: dict[str, int] = field(default_factory=dict)
    stale_symbols: list[str] = field(default_factory=list)
    foreign_brokers: list[str] = field(default_factory=list)


def _kv_keys(store) -> list[str]:
    with store.engine.connect() as c:
        return [r[0] for r in c.execute(text("SELECT key FROM kv_state"))]


def _a6_keys(store) -> list[str]:
    return [k for k in _kv_keys(store) if k.startswith(_A6_PREFIXES) and k not in _KV_KEEP_EXACT
            and not k.endswith(":open")]            # ':open' keys belong to A2


def _open_keys(store) -> list[str]:
    return [k for k in _kv_keys(store) if k.startswith(("virtual:", "research:")) and k.endswith(":open")]


def stale_tick_pairs(store, now: datetime, stale_after: timedelta = timedelta(days=7),
                     keep_brokers: set[str] | None = None) -> tuple[list[tuple[str, str]], list[tuple[str, str]]]:
    """(stale, foreign): pairs whose newest stored tick is older than `stale_after`, and pairs of brokers that
    are not in `keep_brokers`."""
    stale, foreign = [], []
    with store.engine.connect() as c:
        rows = c.execute(text("SELECT broker, symbol, MAX(time) FROM ticks GROUP BY broker, symbol")).all()
    for broker, symbol, last in rows:
        if keep_brokers is not None and broker not in keep_brokers:
            foreign.append((broker, symbol))
            continue
        last = datetime.fromisoformat(str(last)) if not isinstance(last, datetime) else last
        last = last if last.tzinfo else last.replace(tzinfo=timezone.utc)
        if now - last > stale_after:
            stale.append((broker, symbol))
    return stale, foreign


def _count(store, sql: str, **kw) -> int:
    with store.engine.connect() as c:
        return int(c.execute(text(sql), kw).scalar() or 0)


def plan(store, items: list[str], keep_brokers: set[str], now: datetime | None = None) -> ResetPlan:
    now = now or datetime.now(timezone.utc)
    unknown = [i for i in items if i not in ITEMS]
    if unknown:
        raise ValueError(f"unknown item(s) {unknown}; valid: {sorted(ITEMS)}")
    p = ResetPlan(items=sorted(set(items)))
    stale, foreign = stale_tick_pairs(store, now, keep_brokers=keep_brokers)
    p.stale_symbols = [f"{b}:{s}" for b, s in stale]
    p.foreign_brokers = sorted({b for b, _ in foreign})
    if "A1" in items:
        p.counts["A1"] = _count(store, "SELECT COUNT(*) FROM mem_c_virtual_trades")
    if "A2" in items:
        p.counts["A2"] = sum(len(store.kv_get(k, []) or []) for k in _open_keys(store))
    if "A3" in items:
        p.counts["A3"] = _count(store, "SELECT COUNT(*) FROM decisions")
    if "A4" in items:
        p.counts["A4"] = (_count(store, "SELECT COUNT(*) FROM mem_a_historical_trades")
                          + _count(store, "SELECT COUNT(*) FROM runs"))
    if "A5" in items:
        p.counts["A5"] = _count(store, "SELECT COUNT(*) FROM model_registry")
    if "A6" in items:
        p.counts["A6"] = len(_a6_keys(store))
    if "A7" in items:
        p.counts["A7"] = sum(_count(store, "SELECT COUNT(*) FROM ticks WHERE broker=:b AND symbol=:s", b=b, s=s)
                             for b, s in stale)
    if "A8" in items:
        p.counts["A8"] = sum(_count(store, "SELECT COUNT(*) FROM ticks WHERE broker=:b AND symbol=:s", b=b, s=s)
                             for b, s in foreign)
    return p


def _rows(store, table: str) -> list[dict]:
    with store.engine.connect() as c:
        res = c.execute(text(f"SELECT * FROM {table}"))       # table names are internal constants
        cols = list(res.keys())
        return [dict(zip(cols, r)) for r in res]


def history_summary(trades) -> dict:
    """Compact, non-trainable digest of old virtual trades: which groups lost and by how much (in R)."""
    from ..research.trade_audit import entry_rule

    def r_of(t):
        risk = getattr(t, "initial_risk_money", 0) or 0
        return t.net_pnl / risk if risk else None

    def grp(key):
        g: dict[str, list] = {}
        for t in trades:
            g.setdefault(str(key(t)), []).append(t)
        out = {}
        for k, ts in g.items():
            rs = [x for x in (r_of(t) for t in ts) if x is not None]
            out[k] = {"trades": len(ts), "win_rate": round(sum(t.net_pnl > 0 for t in ts) / len(ts), 4),
                      "avg_r": round(sum(rs) / len(rs), 4) if rs else None,
                      "net": round(sum(t.net_pnl for t in ts), 2)}
        return dict(sorted(out.items(), key=lambda kv: -kv[1]["trades"]))

    def cost_bucket(t):
        risk = getattr(t, "initial_risk_money", 0) or 0
        if not risk:
            return "unknown"
        c = (t.spread_cost + t.slippage_cost + t.commission) / risk
        return ">=0.30R" if c >= 0.30 else ("0.15-0.30R" if c >= 0.15 else "<0.15R")

    return {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "note": "digest of the virtual history archived at the reset; results only, never used as training data",
        "trades": len(trades),
        "by_symbol": grp(lambda t: t.symbol),
        "by_style": grp(lambda t: (t.context or {}).get("style", "scalp")),
        "by_entry_rule": grp(entry_rule),
        "by_exit": grp(lambda t: t.exit_reason.value if t.exit_reason else "open"),
        "by_cost_bucket": grp(cost_bucket),
        "by_exploration": grp(lambda t: bool((t.context or {}).get("exploration")
                                             or "[EXPLORATION]" in (t.explanation or ""))),
    }


def execute(store, p: ResetPlan, archive_path: str | Path, *, approved_by: str, tick_archive=None,
            now: datetime | None = None) -> dict:
    """Archive, verify, then delete the planned items. Returns a report; raises before deleting on any mismatch."""
    now = now or datetime.now(timezone.utc)
    archive_path = Path(archive_path)
    archive_path.parent.mkdir(parents=True, exist_ok=True)
    tables = {"A1": ["mem_c_virtual_trades"], "A3": ["decisions"], "A4": ["mem_a_historical_trades", "runs"],
              "A5": ["model_registry"]}
    written: dict[str, int] = {}
    with gzip.open(archive_path, "wt", encoding="utf-8") as f:
        def put(kind: str, row) -> None:
            f.write(json.dumps({"kind": kind, "row": row}, default=str) + "\n")
            written[kind] = written.get(kind, 0) + 1
        f.write(json.dumps({"kind": "_meta", "row": {"created_at": now.isoformat(), "items": p.items,
                                                     "approved_by": approved_by, "counts": p.counts}}) + "\n")
        for item, names in tables.items():
            if item in p.items:
                for name in names:
                    for r in _rows(store, name):
                        put(name, r)
        if "A2" in p.items:
            for k in _open_keys(store):
                for pos in store.kv_get(k, []) or []:
                    put("open_position", {"key": k, "position": pos, "closed_as": "reset (not counted)"})
        if "A6" in p.items:
            for k in _a6_keys(store):
                put("kv_state", {"key": k, "value": store.kv_get(k)})
    # read back and verify before deleting anything
    seen: dict[str, int] = {}
    with gzip.open(archive_path, "rt", encoding="utf-8") as f:
        for line in f:
            kind = json.loads(line)["kind"]
            if kind != "_meta":
                seen[kind] = seen.get(kind, 0) + 1
    if seen != written:
        raise OSError(f"archive verify failed: wrote {written}, read back {seen}; nothing deleted")

    report: dict = {"archive": str(archive_path), "archived": written, "deleted": {}, "items": p.items}
    if "A1" in p.items:
        summary = history_summary(store.load_trades(MemoryDomain.VIRTUAL))
        store.kv_set(SUMMARY_KEY, summary)
        report["summary_key"] = SUMMARY_KEY
    with store.engine.begin() as c:
        for item, names in tables.items():
            if item in p.items:
                for name in names:
                    report["deleted"][name] = c.execute(text(f"DELETE FROM {name}")).rowcount
        if "A2" in p.items:
            ks = _open_keys(store)
            for k in ks:
                c.execute(text("DELETE FROM kv_state WHERE key=:k"), {"k": k})
            report["deleted"]["open_position_keys"] = len(ks)
        if "A6" in p.items:
            ks = _a6_keys(store)
            for k in ks:
                c.execute(text("DELETE FROM kv_state WHERE key=:k"), {"k": k})
            report["deleted"]["kv_keys"] = len(ks)
    if ("A7" in p.items or "A8" in p.items) and tick_archive is None:
        raise ValueError("A7/A8 need a tick archive so the ticks are kept as gzip files")
    pairs = set()
    if "A7" in p.items:
        pairs |= {tuple(x.split(":", 1)) for x in p.stale_symbols}
    if "A8" in p.items:
        pairs |= {(b, s) for b, s in store.tick_pairs() if b in p.foreign_brokers}
    if pairs:
        from .tick_archive import archive_old_ticks
        report["deleted"]["ticks_archived"] = archive_old_ticks(store, tick_archive, now + timedelta(days=1),
                                                                pairs=pairs)
    store.kv_set("adaptive_review:since", now.isoformat())     # new results are counted from the reset
    store.audit("owner", "virtual_reset", {"approved_by": approved_by, **report})
    return report
