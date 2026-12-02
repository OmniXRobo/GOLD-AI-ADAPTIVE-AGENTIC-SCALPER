"""Audit of the 86 virtual trades after the 2026-11-30 reset: a losing strategy must stop exploring, two engines
must not hold the same direction on one symbol, and demo order comments must pass MT5's argument check."""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from gold_ai.agents.decision import StrategyParams, TradingDecisionAgent
from gold_ai.agents.performance_guard import GuardConfig, PerformanceGuard
from gold_ai.domain import Side, TradeProposal
from gold_ai.engines.loop import TradingLoop
from gold_ai.execution import order_comment
from gold_ai.risk.engine import SymbolGuard

T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)


class FakeStore:
    def __init__(self, rs, version="strat-x", since=None):
        self.trades = [SimpleNamespace(strategy_version=version, exit_time=T0 + timedelta(minutes=i),
                                       entry_time=T0 + timedelta(minutes=i), initial_risk_money=10.0,
                                       net_pnl=r * 10.0) for i, r in enumerate(rs)]
        self.kv = {"adaptive_review:since": since}
        self.audits = []

    def load_trades(self, domain):
        return self.trades

    def kv_get(self, k, default=None):
        return self.kv.get(k) or default

    def audit(self, actor, action, detail=None):
        self.audits.append((actor, action, detail))


def _losing(n=40):
    return [(-1.05 if i % 3 else 1.2) for i in range(n)]   # ~33 % win, about -0.3R


def test_guard_benches_a_clearly_losing_strategy():
    store = FakeStore(_losing())
    g = PerformanceGuard(store)
    reason = g.benched("strat-x")
    assert reason and "benched" in reason
    assert store.audits and store.audits[0][1] == "benched"


def test_guard_waits_for_enough_trades():
    assert PerformanceGuard(FakeStore(_losing(20))).benched("strat-x") is None


def test_guard_leaves_a_positive_strategy_alone():
    rs = [(1.5 if i % 2 else -1.0) for i in range(60)]
    assert PerformanceGuard(FakeStore(rs)).benched("strat-x") is None


def test_guard_counts_only_trades_since_the_reset():
    store = FakeStore(_losing(), since=(T0 + timedelta(days=1)).isoformat())
    assert PerformanceGuard(store).benched("strat-x") is None


def test_guard_caches_and_invalidates():
    store = FakeStore([1.0] * 40)
    now = [0.0]
    g = PerformanceGuard(store, GuardConfig(refresh_seconds=300), clock=lambda: now[0])
    assert g.benched("strat-x") is None
    store.trades = FakeStore(_losing()).trades
    assert g.benched("strat-x") is None          # cached
    g.invalidate("strat-x")
    assert g.benched("strat-x")


def _proposal(side=Side.BUY, version="strat-x", explore=True):
    return TradeProposal(side=side, entry=2000.2, stop_loss=1995.0, take_profit=2010.0, lots=0.01, confidence=0.4,
                         valid_until=T0 + timedelta(seconds=60), strategy_version=version, model_version="m",
                         explanation="BUY" + (" [EXPLORATION]" if explore else ""))


def _loop(settings, spec, guard=None, tag="scalp engine"):
    loop = TradingLoop(settings, spec, TradingDecisionAgent(StrategyParams()), broker=spec.broker, account="v")
    loop.performance_guard = guard
    loop.risk.shared, loop.risk.owner_tag = guard if isinstance(guard, SymbolGuard) else None, tag
    return loop


def test_benched_strategy_takes_no_exploration_entry_but_model_approved_passes(settings, spec):
    loop = _loop(settings, spec, PerformanceGuard(FakeStore(_losing())))
    assert "exploration entries stopped" in loop._entry_block(_proposal())
    assert loop._entry_block(_proposal(explore=False)) is None


def test_no_doubled_same_direction_exposure_across_engines(settings, spec):
    g = SymbolGuard()
    a, b = _loop(settings, spec), _loop(settings, spec, tag="research failed_breakout rr2")
    a.risk.shared = b.risk.shared = g
    assert a._entry_block(_proposal()) is None                       # lane A claims BUY
    assert "already open" in b._entry_block(_proposal())             # lane B, same bar, same idea: refused
    assert b._entry_block(_proposal(Side.SELL)) is None              # the other direction is a different idea
    a._sync_exposure()                                               # A flat again (order expired / closed)
    b.pending = None
    b._sync_exposure()
    assert b._entry_block(_proposal()) is None


def test_order_comment_is_short_and_plain():
    assert order_comment("rule-failed_breakout-ff8da1ca") == "goldai r-ff8da1ca"
    assert order_comment("strat-56b6c2896e") == "goldai strat-56b6c2896e"
    for v in ("rule-news_reaction-0123456789abcdef", "heal-xyz_123/abc", ""):
        c = order_comment(v)
        assert len(c) <= 24 and all(ch.isalnum() or ch in " -" for ch in c)
