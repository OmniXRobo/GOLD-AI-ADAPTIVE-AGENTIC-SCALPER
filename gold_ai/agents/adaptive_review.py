"""Adaptive AI review, every 48 hours (docs/ADAPTIVE_REVIEW.md).

Each cycle reads the closed virtual trades (Memory C) and:
  1. measures net P/L after costs, win rate, profit factor, expectancy (R, with a 90 % bootstrap interval),
     drawdown, average win/loss, consecutive losses — overall and per strategy version, instrument, style,
     market session, regime at entry and exit reason;
  2. gives every strategy version a verdict:
       insufficient_data - fewer trades than `min_trades` since the last reset: keep collecting, change nothing
       healthy           - not clearly losing
       underperforming   - enough trades and the whole 90 % interval of the expectancy is below zero, or PF < 0.8
       critical          - a hard limit is breached (consecutive losses, drawdown in R): the strategy is locked
                           at once through the safety-lock register (no signals, no demo orders) until the owner
                           lifts it
  3. finds recurring failure patterns (groups of >= 10 trades losing more than 0.3 R on average);
  4. for underperforming strategies asks the self-healing agent for a cycle (bounded candidates, backtest on
     recent history, walk-forward, registered as "validated" only if they beat the incumbent); nothing is promoted
     automatically;
  5. reads the champion–challenger scoreboard (strategy_selector): challengers are the research lanes; a
     champion whose results turn clearly negative is demoted automatically (rollback to "no champion").

The review never optimises on the last 48 hours alone: verdicts use every trade since the last reset (the 48 h
window is reported separately), candidates are validated by walk-forward on held-out data, and a strategy is not
changed at all while the evidence is insufficient. Each cycle is appended to kv_state["adaptive_review:history"]
and the audit log.
"""
from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable

from ..domain import MemoryDomain, SimTrade
from ..research.stats import r_summary
from ..strategies import investigation

HISTORY_KEY = "adaptive_review:history"
PAUSED_KEY = "adaptive_review:paused"
SINCE_KEY = "adaptive_review:since"          # results are counted from here (set by the virtual reset)


@dataclass
class ReviewConfig:
    interval_hours: float = 48.0
    min_trades: int = 30                       # per strategy, before any verdict other than insufficient_data
    underperform_pf: float = 0.8
    critical_consecutive_losses: int = 8
    critical_drawdown_r: float = 15.0
    pattern_min_trades: int = 10
    pattern_max_avg_r: float = -0.3


def _r(t: SimTrade) -> float | None:
    return t.net_pnl / t.initial_risk_money if t.initial_risk_money else None


def session_of(t: SimTrade) -> str:
    """UTC-hour sessions (approximate; DST shifts London/New York by an hour)."""
    h = t.entry_time.astimezone(timezone.utc).hour
    if 12 <= h < 16:
        return "london_newyork_overlap"
    if 7 <= h < 12:
        return "london"
    if 16 <= h < 21:
        return "newyork"
    return "asia_offhours"


def _style(t: SimTrade) -> str:
    return (t.context or {}).get("style", "research" if t.account.startswith("research") else "scalp")


def stats(ts: list[SimTrade]) -> dict:
    ts = sorted(ts, key=lambda t: t.exit_time or t.entry_time)
    rs = [x for x in (_r(t) for t in ts) if x is not None]
    s = r_summary(rs)
    wins = [t.net_pnl for t in ts if t.net_pnl > 0]
    losses = [t.net_pnl for t in ts if t.net_pnl <= 0]
    streak = worst = 0
    for t in ts:
        streak = streak + 1 if t.net_pnl <= 0 else 0
        worst = max(worst, streak)
    trailing = 0
    for t in reversed(ts):
        if t.net_pnl > 0:
            break
        trailing += 1
    costs = sum(t.spread_cost + t.slippage_cost + t.commission - min(t.swap, 0.0) for t in ts)
    return {**s, "net_pnl": round(sum(t.net_pnl for t in ts), 2), "avg_win": (sum(wins) / len(wins)) if wins else None,
            "avg_loss": (sum(losses) / len(losses)) if losses else None, "max_consecutive_losses": worst,
            "current_losing_streak": trailing, "costs": round(costs, 2)}


def _groups(ts: list[SimTrade], key: Callable[[SimTrade], str]) -> dict[str, dict]:
    g: dict[str, list[SimTrade]] = {}
    for t in ts:
        g.setdefault(str(key(t)), []).append(t)
    return {k: stats(v) for k, v in sorted(g.items(), key=lambda kv: -len(kv[1]))}


def verdict(s: dict, cfg: ReviewConfig) -> tuple[str, list[str]]:
    n = s["trades"]
    if n and (s["current_losing_streak"] >= cfg.critical_consecutive_losses):
        return "critical", [f"{s['current_losing_streak']} losses in a row (limit {cfg.critical_consecutive_losses})"]
    if n and s["max_drawdown_r"] >= cfg.critical_drawdown_r:
        return "critical", [f"drawdown {s['max_drawdown_r']:.1f}R (limit {cfg.critical_drawdown_r}R)"]
    if n < cfg.min_trades:
        return "insufficient_data", [f"{n} closed trades, {cfg.min_trades} needed before judging"]
    ci = s.get("ci90")
    reasons = []
    if ci and ci[1] < 0:
        reasons.append(f"expectancy {s['expectancy_r']:+.2f}R, whole 90% interval below zero")
    pf = s.get("profit_factor")
    if pf is not None and pf < cfg.underperform_pf:
        reasons.append(f"profit factor {pf:.2f} < {cfg.underperform_pf}")
    if reasons:
        return "underperforming", reasons
    return "healthy", [f"expectancy {s['expectancy_r']:+.2f}R over {n} trades"]


def failure_patterns(ts: list[SimTrade], cfg: ReviewConfig) -> list[dict]:
    from ..research.trade_audit import entry_rule

    def cost_bucket(t):
        if not t.initial_risk_money:
            return "unknown"
        c = (t.spread_cost + t.slippage_cost + t.commission) / t.initial_risk_money
        return ">=0.30R" if c >= 0.30 else ("0.15-0.30R" if c >= 0.15 else "<0.15R")

    dims = {"symbol": lambda t: t.symbol, "session": session_of, "regime": lambda t: (t.context or {}).get("regime"),
            "entry_rule": entry_rule, "cost_bucket": cost_bucket, "side": lambda t: t.side.value,
            "style": _style}
    out = []
    for dim, key in dims.items():
        for k, s in _groups(ts, key).items():
            if s["trades"] >= cfg.pattern_min_trades and s["expectancy_r"] <= cfg.pattern_max_avg_r:
                out.append({"dimension": dim, "value": k, "trades": s["trades"],
                            "expectancy_r": round(s["expectancy_r"], 3), "win_rate": s["win_rate"]})
    return sorted(out, key=lambda p: p["expectancy_r"])


class AdaptiveReview:
    def __init__(self, store, cfg: ReviewConfig | None = None, *,
                 request_healing: Callable[[str], dict | None] | None = None,
                 scoreboard: Callable[[], list[dict]] | None = None,
                 check_demotions: Callable[[], list[dict]] | None = None,
                 clock: Callable[[], datetime] | None = None):
        self.store = store
        self.cfg = cfg or ReviewConfig()
        self.request_healing = request_healing          # strategy_version -> self-healing cycle summary
        self.scoreboard = scoreboard
        self.check_demotions = check_demotions
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # -- state -----------------------------------------------------------------------
    def history(self) -> list[dict]:
        return list(self.store.kv_get(HISTORY_KEY, []) or [])

    def paused(self) -> bool:
        return bool(self.store.kv_get(PAUSED_KEY, False))

    def set_paused(self, paused: bool, actor: str) -> None:
        self.store.kv_set(PAUSED_KEY, paused)
        self.store.audit(actor, "adaptive_review_paused" if paused else "adaptive_review_resumed", {})

    def since(self) -> datetime | None:
        v = self.store.kv_get(SINCE_KEY)
        return datetime.fromisoformat(v) if v else None

    def last_run(self) -> datetime | None:
        h = self.history()
        return datetime.fromisoformat(h[-1]["time"]) if h else None

    def next_due(self) -> datetime:
        last = self.last_run()
        return (last + timedelta(hours=self.cfg.interval_hours)) if last else self.clock()

    def due(self) -> bool:
        return not self.paused() and self.clock() >= self.next_due()

    def status(self) -> dict:
        h = self.history()
        last = h[-1] if h else None
        return {"paused": self.paused(), "interval_hours": self.cfg.interval_hours,
                "last_cycle": last.get("time") if last else None, "next_cycle": self.next_due().isoformat(),
                "cycles_completed": len(h), "counting_since": (s.isoformat() if (s := self.since()) else None),
                "latest": last, "history": [{k: c.get(k) for k in ("id", "time", "actor", "summary")} for c in h[-50:]],
                "config": asdict(self.cfg)}

    # -- the cycle -----------------------------------------------------------------------
    def run(self, actor: str = "scheduler") -> dict:
        now = self.clock()
        since = self.since()
        all_ts = [t for t in self.store.load_trades(MemoryDomain.VIRTUAL) if t.exit_time is not None]
        ts = [t for t in all_ts if since is None or t.entry_time >= since]
        window = [t for t in ts if t.exit_time >= now - timedelta(hours=self.cfg.interval_hours)]
        per_strategy = {}
        actions = []
        by_version: dict[str, list[SimTrade]] = {}
        for t in ts:
            by_version.setdefault(t.strategy_version, []).append(t)
        for version, vts in sorted(by_version.items(), key=lambda kv: -len(kv[1])):
            s = stats(vts)
            v, why = verdict(s, self.cfg)
            per_strategy[version] = {"verdict": v, "reasons": why, "symbols": sorted({t.symbol for t in vts}),
                                     "styles": sorted({_style(t) for t in vts}), **s}
            if v == "critical" and investigation.blocking(self.store, version) is None:
                investigation.open_investigation(self.store, version, "adaptive review: " + "; ".join(why),
                                                 actor="adaptive_review")
                actions.append({"action": "suspended", "strategy_version": version, "reasons": why})
            elif v == "underperforming" and self.request_healing is not None:
                try:
                    res = self.request_healing(version)
                except Exception as e:                       # a failed repair attempt is reported, not fatal
                    res = {"error": f"{type(e).__name__}: {e}"}
                actions.append({"action": "self_healing_requested", "strategy_version": version, "result": res})
        demotions = []
        if self.check_demotions is not None:
            try:
                demotions = [d for d in (self.check_demotions() or []) if d]
            except Exception as e:
                demotions = [{"error": f"{type(e).__name__}: {e}"}]
        for d in demotions:
            actions.append({"action": "champion_demoted", **d})
        board = []
        if self.scoreboard is not None:
            try:
                board = self.scoreboard()
            except Exception as e:
                board = [{"error": f"{type(e).__name__}: {e}"}]
        overall = stats(ts)
        verdicts = [p["verdict"] for p in per_strategy.values()]
        if not ts:
            headline = "no closed virtual trades since the last reset: collecting data, nothing changed"
        elif all(v == "insufficient_data" for v in verdicts):
            headline = (f"insufficient evidence ({overall['trades']} trades): collecting data, no strategy changed")
        else:
            headline = ", ".join(f"{verdicts.count(k)} {k}" for k in
                                 ("critical", "underperforming", "healthy", "insufficient_data") if verdicts.count(k))
        cycle = {
            "id": uuid.uuid4().hex[:12], "time": now.isoformat(), "actor": actor,
            "counting_since": since.isoformat() if since else None,
            "summary": {"headline": headline, "trades": overall["trades"], "window_trades": len(window),
                        "net_pnl": overall["net_pnl"], "expectancy_r": overall["expectancy_r"],
                        "actions": len(actions)},
            "overall": overall, "window_48h": stats(window),
            "by_strategy": per_strategy,
            "by_symbol": _groups(ts, lambda t: t.symbol), "by_style": _groups(ts, _style),
            "by_session": _groups(ts, session_of),
            "by_regime": _groups(ts, lambda t: (t.context or {}).get("regime")),
            "by_exit": _groups(ts, lambda t: t.exit_reason.value if t.exit_reason else "open"),
            "failure_patterns": failure_patterns(ts, self.cfg),
            "challengers": board, "actions": actions,
        }
        hist = self.history()
        hist.append(cycle)
        self.store.kv_set(HISTORY_KEY, hist[-100:])
        self.store.audit(actor, "adaptive_review", {"id": cycle["id"], **cycle["summary"]})
        return cycle
