"""Exploration guard (root-cause audit 2026-11-30): no exploration once the model can judge, none at high cost."""
from datetime import datetime, timezone
from types import SimpleNamespace

from gold_ai.agents.decision import ModelState, StrategyParams, TradingDecisionAgent
from gold_ai.domain import Side, Tick

F = {"atr_m5": 1.0, "dist_sup_atr": 0.2, "wick_bias_m1": 0.5, "dist_res_atr": 5.0, "mom_m5_3": 0.0,
     "mom_m1_5": 0.0, "tick_velocity": 0.0}
STATE = SimpleNamespace(features=F, ready=True, last_tick=Tick(datetime(2026, 11, 30, tzinfo=timezone.utc), 100.0, 100.1),
                        regime="ranging")


def _decide(params, model=None, cost=0.05):
    agent = TradingDecisionAgent(params, model or ModelState(), seed=1)
    return agent.decide(STATE, 10_000, lambda e, sl: 0.1, lambda lots: cost, simulation=True,
                        risk_money=lambda e, sl, lots: 1.0)


def test_immature_model_explores_when_costs_are_low():
    d = _decide(StrategyParams(exploration_rate=1.0, min_samples=10**9, use_momentum=False))
    assert d.side == Side.BUY and "[EXPLORATION]" in d.explanation


def test_no_exploration_when_costs_eat_the_risk():
    d = _decide(StrategyParams(exploration_rate=1.0, min_samples=10**9, use_momentum=False), cost=0.3)
    assert d.side == Side.WAIT and "NO TRADE" in d.explanation


def test_mature_model_rejection_is_final():
    m = ModelState()
    m.buy.n_updates = m.sell.n_updates = 1000            # mature, but untrained weights -> low confidence
    d = _decide(StrategyParams(exploration_rate=1.0, min_samples=50, min_confidence=0.9, use_momentum=False), m)
    assert d.side == Side.WAIT and "below" in d.explanation


def test_old_behaviour_available_explicitly():
    m = ModelState()
    m.buy.n_updates = m.sell.n_updates = 1000
    d = _decide(StrategyParams(exploration_rate=1.0, min_samples=50, min_confidence=0.9, use_momentum=False,
                               explore_when_mature=True), m)
    assert d.side == Side.BUY


def test_strategy_version_unchanged_at_defaults():
    assert StrategyParams().version() == StrategyParams(explore_when_mature=False,
                                                        max_exploration_cost_r=0.15).version()


def test_symbol_guard_spaces_entries_across_engines(settings, spec):
    from datetime import timedelta
    from gold_ai.domain import TradeProposal
    from gold_ai.risk.engine import RiskEngine, SymbolGuard
    g = SymbolGuard()
    a = RiskEngine.create(settings.risk, spec, 10_000)
    b = RiskEngine.create(settings.risk, spec, 10_000)
    a.shared, a.owner_tag, b.shared, b.owner_tag = g, "scalp engine", g, "swing engine"
    now = datetime(2026, 11, 30, 10, tzinfo=timezone.utc)
    tick = Tick(now, 2000.0, 2000.2)
    p = TradeProposal(side=Side.BUY, entry=2000.2, stop_loss=1995.0, take_profit=2010.0, lots=0.01, confidence=0.9,
                      valid_until=now + timedelta(seconds=60), strategy_version="s", model_version="m",
                      explanation="BUY [EXPLORATION]")
    a.on_trade_opened(now, p)
    v = b.evaluate(p, tick, 10_000, 0, now)
    assert any("entered by scalp engine" in x for x in v.reasons)
    a.on_trade_closed(-5.0, now + timedelta(minutes=30))
    later = now + timedelta(minutes=31)
    v = b.evaluate(p, Tick(later, 2000.0, 2000.2), 10_000, 0, later)
    assert any("lost on scalp engine" in x for x in v.reasons)
    assert not any("scalp engine" in x for x in a.evaluate(p, Tick(later, 2000.0, 2000.2), 10_000, 0, later).reasons)
