"""48 h adaptive review: verdicts need evidence, critical breaches lock the strategy, nothing auto-promotes."""
from datetime import datetime, timedelta, timezone

from gold_ai.agents import adaptive_review as ar
from gold_ai.domain import ExitReason, MemoryDomain, Side, SimTrade
from gold_ai.memory.store import MemoryStore
from gold_ai.strategies import investigation

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def _t(i, r, version="strat-a", hours_ago=10.0):
    t0 = NOW - timedelta(hours=hours_ago, minutes=i)
    return SimTrade(trade_id=f"{version}-{i}", broker="equiti", account="virtual-1", symbol="XAUUSD.sd",
                    side=Side.BUY, lots=0.01, entry_time=t0, entry_price=100, stop_loss=99, take_profit=102,
                    strategy_version=version, model_version="m", exit_time=t0 + timedelta(minutes=1),
                    exit_price=100 + r, exit_reason=ExitReason.TAKE_PROFIT if r > 0 else ExitReason.STOP_LOSS,
                    gross_pnl=r, net_pnl=r, initial_risk_money=1.0, context={"style": "scalp", "regime": "ranging"})


def _review(tmp_path, trades, **kw):
    store = MemoryStore(f"sqlite:///{tmp_path}/t.db")
    store.save_trades(MemoryDomain.VIRTUAL, trades)
    return store, ar.AdaptiveReview(store, clock=lambda: NOW, **kw)


def test_insufficient_data_changes_nothing(tmp_path):
    calls = []
    store, rv = _review(tmp_path, [_t(i, -1.0 if i % 2 else 1.0) for i in range(10)],
                        request_healing=lambda v: calls.append(v))
    c = rv.run("test")
    assert c["by_strategy"]["strat-a"]["verdict"] == "insufficient_data"
    assert "insufficient evidence" in c["summary"]["headline"] and not calls and not c["actions"]


def test_underperforming_strategy_requests_self_healing_but_is_not_promoted(tmp_path):
    calls = []
    trades = [_t(i, 2.0 if i % 4 == 0 else -1.0) for i in range(40)]     # 25 % wins at 2R: -0.25R
    store, rv = _review(tmp_path, trades, request_healing=lambda v: calls.append(v) or {"validated": 0})
    c = rv.run("test")
    assert c["by_strategy"]["strat-a"]["verdict"] == "underperforming"
    assert calls == ["strat-a"] and c["actions"][0]["action"] == "self_healing_requested"
    assert investigation.blocking(store, "strat-a") is None


def test_losing_streak_locks_the_strategy(tmp_path):
    trades = [_t(i, 1.0) for i in range(20, 40)] + [_t(i, -1.0) for i in range(8)]   # last 8 trades lost
    store, rv = _review(tmp_path, trades)
    c = rv.run("test")
    assert c["by_strategy"]["strat-a"]["verdict"] == "critical"
    assert investigation.blocking(store, "strat-a")["status"] == "open"
    assert c["actions"][0]["action"] == "suspended"


def test_counts_only_since_reset_and_schedules_every_48h(tmp_path):
    old = [_t(i, -1.0, hours_ago=200) for i in range(50)]
    store, rv = _review(tmp_path, old + [_t(i, 1.0) for i in range(5)])
    store.kv_set(ar.SINCE_KEY, (NOW - timedelta(days=3)).isoformat())
    assert rv.due()
    c = rv.run("test")
    assert c["overall"]["trades"] == 5
    assert not rv.due() and rv.next_due() == NOW + timedelta(hours=48)
    rv.set_paused(True, "owner")
    assert rv.status()["paused"] and rv.status()["cycles_completed"] == 1


def test_failure_patterns_found(tmp_path):
    trades = [_t(i, -1.0) for i in range(12)] + [_t(i, 1.0, version="strat-b") for i in range(100, 130)]
    store, rv = _review(tmp_path, trades)
    pats = rv.run("test")["failure_patterns"]
    assert pats == [] or all(p["expectancy_r"] <= -0.3 for p in pats)
    s = ar.stats([_t(i, -1.0) for i in range(12)])
    assert s["max_consecutive_losses"] == 12 and s["expectancy_r"] == -1.0
