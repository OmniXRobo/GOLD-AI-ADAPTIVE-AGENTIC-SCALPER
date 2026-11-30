"""Owner-approved virtual reset: archive first, verify, then delete only the chosen items."""
import gzip
import json
from datetime import datetime, timedelta, timezone

import pytest

from gold_ai.domain import ExitReason, MemoryDomain, Side, SimTrade, Tick
from gold_ai.memory import reset as rs
from gold_ai.memory.store import MemoryStore
from gold_ai.memory.tick_archive import TickArchive

NOW = datetime(2026, 11, 30, 2, 0, tzinfo=timezone.utc)


def _trade(i, pnl, style="scalp"):
    t0 = NOW - timedelta(days=3, minutes=i)
    return SimTrade(trade_id=f"t{i}", broker="equiti", account="virtual-1", symbol="XAUUSD.sd", side=Side.BUY,
                    lots=0.01, entry_time=t0, entry_price=100.0, stop_loss=99.0, take_profit=101.5,
                    strategy_version="s", model_version="m", exit_time=t0 + timedelta(minutes=5),
                    exit_price=100.0 + pnl, exit_reason=ExitReason.TAKE_PROFIT if pnl > 0 else ExitReason.STOP_LOSS,
                    gross_pnl=pnl, net_pnl=pnl, initial_risk_money=1.0, spread_cost=0.1,
                    context={"style": style, "exploration": True}, explanation="BUY: rejection near support")


@pytest.fixture
def store(tmp_path):
    s = MemoryStore(f"sqlite:///{tmp_path}/t.db")
    s.save_trades(MemoryDomain.VIRTUAL, [_trade(i, 1.5 if i % 3 == 0 else -1.0) for i in range(9)])
    real = _trade(99, 2.0)
    real.is_estimated_fill = False
    s.save_trade(MemoryDomain.REAL, real)
    s.kv_set("virtual:equiti:XAUUSD.sd:open", [{"trade": {"trade_id": "o1"}}])
    s.kv_set("virtual:equiti:XAUUSD.sd:equity", 9_000.0)
    s.kv_set("self_healing_history", [1, 2])
    s.kv_set("users", {"owner": "x"})
    s.kv_set("news_released_events", [])
    s.save_ticks("equiti", "XAUUSD.sd", [Tick(NOW - timedelta(minutes=1), 1.0, 1.1)], "mt5")
    s.save_ticks("equiti", "XAUUSD.pr", [Tick(NOW - timedelta(days=18), 1.0, 1.1)], "mt5")
    s.save_ticks("exness", "BTCUSD", [Tick(NOW - timedelta(days=24), 1.0, 1.1)], "mt5")
    s.audit("owner", "login_success", {})
    s.tick_archive = TickArchive(tmp_path / "arch")
    return s


def test_plan_counts_without_changing_anything(store):
    p = rs.plan(store, ["A1", "A2", "A6", "A7", "A8"], keep_brokers={"equiti"}, now=NOW)
    assert p.counts == {"A1": 9, "A2": 1, "A6": 2, "A7": 1, "A8": 1}
    assert p.stale_symbols == ["equiti:XAUUSD.pr"] and p.foreign_brokers == ["exness"]
    assert store.count_trades(MemoryDomain.VIRTUAL) == 9


def test_unknown_item_is_refused(store):
    with pytest.raises(ValueError):
        rs.plan(store, ["A9"], keep_brokers={"equiti"})


def test_execute_archives_then_deletes_only_chosen_items(store, tmp_path):
    p = rs.plan(store, ["A1", "A2", "A6", "A7", "A8"], keep_brokers={"equiti"}, now=NOW)
    rep = rs.execute(store, p, tmp_path / "b" / "pre.jsonl.gz", approved_by="owner in chat", tick_archive=store.tick_archive,
                     now=NOW)
    kinds = {}
    with gzip.open(tmp_path / "b" / "pre.jsonl.gz", "rt") as f:
        for line in f:
            k = json.loads(line)["kind"]
            kinds[k] = kinds.get(k, 0) + 1
    assert kinds["mem_c_virtual_trades"] == 9 and kinds["open_position"] == 1 and kinds["kv_state"] == 2
    assert store.count_trades(MemoryDomain.VIRTUAL) == 0
    assert store.count_trades(MemoryDomain.REAL) == 1                 # real trades are never touched
    assert store.kv_get("users") == {"owner": "x"} and store.kv_get("news_released_events") == []
    assert store.kv_get("virtual:equiti:XAUUSD.sd:open") is None
    assert store.kv_get("virtual:equiti:XAUUSD.sd:equity") is None    # engines restart from starting equity
    summ = store.kv_get(rs.SUMMARY_KEY)
    assert summ["trades"] == 9 and summ["by_exit"]["stop_loss"]["trades"] == 6
    assert [x for x in store.tick_pairs()] == [("equiti", "XAUUSD.sd")]
    assert store.tick_archive.days("equiti", "XAUUSD.pr") and store.tick_archive.days("exness", "BTCUSD")
    assert any(a["action"] == "virtual_reset" for a in store.audit_log())
    assert rep["deleted"]["mem_c_virtual_trades"] == 9


def test_items_not_chosen_stay(store, tmp_path):
    p = rs.plan(store, ["A6"], keep_brokers={"equiti"}, now=NOW)
    rs.execute(store, p, tmp_path / "pre.jsonl.gz", approved_by="t", now=NOW)
    assert store.count_trades(MemoryDomain.VIRTUAL) == 9
    assert store.kv_get("virtual:equiti:XAUUSD.sd:open") == [{"trade": {"trade_id": "o1"}}]
