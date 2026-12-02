"""Performance guard: benches a strategy whose own closed virtual trades show it is losing.

Why (audit of the 86 virtual trades closed 2026-11-30 10:27 -> 2026-12-02 01:17 UTC, after the reset):
the scalping engine's support/resistance rejection rule (strat-56b6c2896e) lost on 43 trades, 35 % won,
-0.40 R per trade, profit factor 0.48, while swing (+0.09 R) and the research setups (+0.39 R) were positive.
Every one of those scalps was an exploration trade: the model was still immature, so the engine kept taking a
rule that its own results already showed was losing, and the 48 h adaptive review only reports that afterwards.

Rule: once a strategy version has at least `min_trades` closed virtual trades since the last reset and either
the whole 90 % bootstrap interval of its expectancy is below zero or its profit factor is below `max_pf`, its
exploration entries stop ("benched"). Trades the model itself approves (mature, confident, positive expected value
after costs) are still allowed, so a strategy that becomes good again by learning can still trade. The verdict
is recomputed from stored trades (cached for `refresh_seconds`), never from a single trade, and it lifts by itself
when the evidence no longer shows a loss (for example after a reset or an owner-promoted change of strategy).
"""
from __future__ import annotations

import logging
import threading
import time
from dataclasses import dataclass
from datetime import datetime

from ..domain import MemoryDomain
from ..research.stats import r_summary

log = logging.getLogger(__name__)

SINCE_KEY = "adaptive_review:since"   # set by the virtual reset; results are counted from here


@dataclass
class GuardConfig:
    min_trades: int = 30
    max_pf: float = 0.8
    refresh_seconds: float = 300.0


class PerformanceGuard:
    def __init__(self, store, cfg: GuardConfig | None = None, clock=time.monotonic):
        self.store, self.cfg, self.clock = store, cfg or GuardConfig(), clock
        self._cache: dict[str, tuple[float, dict]] = {}
        self._lock = threading.Lock()

    def _since(self) -> datetime | None:
        v = self.store.kv_get(SINCE_KEY)
        try:
            return datetime.fromisoformat(v) if v else None
        except (TypeError, ValueError):
            return None

    def _measure(self, strategy_version: str) -> dict:
        since = self._since()
        rs = []
        for t in self.store.load_trades(MemoryDomain.VIRTUAL):
            if t.strategy_version != strategy_version or t.exit_time is None or t.initial_risk_money <= 0:
                continue
            if since is not None and t.entry_time < since:
                continue
            rs.append(t.net_pnl / t.initial_risk_money)
        s = r_summary(rs)
        ci = s["ci90"]
        pf = s["profit_factor"]
        n = s["trades"]
        losing = n >= self.cfg.min_trades and (
            (ci is not None and ci[1] < 0) or (pf is not None and pf < self.cfg.max_pf))
        reason = None
        if losing:
            reason = (f"benched: {n} closed trades, {s['expectancy_r']:+.2f}R per trade "
                      f"(90% CI {ci[0]:+.2f}..{ci[1]:+.2f}), PF {pf if pf is None else round(pf, 2)}")
        return {"strategy_version": strategy_version, "trades": n, "expectancy_r": s["expectancy_r"],
                "ci90": ci, "profit_factor": pf, "win_rate": s["win_rate"], "benched": losing, "reason": reason}

    def verdict(self, strategy_version: str) -> dict:
        now = self.clock()
        with self._lock:
            hit = self._cache.get(strategy_version)
            if hit and now - hit[0] < self.cfg.refresh_seconds:
                return hit[1]
        try:
            v = self._measure(strategy_version)
        except Exception as e:   # a guard that cannot read the journal must not stop the engine
            log.warning("performance guard could not measure %s: %s", strategy_version, e)
            v = {"strategy_version": strategy_version, "benched": False, "reason": None, "error": str(e)}
        with self._lock:
            prev = self._cache.get(strategy_version)
            self._cache[strategy_version] = (now, v)
        if v.get("benched") and not (prev and prev[1].get("benched")):
            log.warning("performance guard: %s %s", strategy_version, v["reason"])
            try:
                self.store.audit("performance_guard", "benched", v)
            except Exception:
                pass
        return v

    def invalidate(self, strategy_version: str | None = None) -> None:
        with self._lock:
            if strategy_version is None:
                self._cache.clear()
            else:
                self._cache.pop(strategy_version, None)

    def benched(self, strategy_version: str) -> str | None:
        v = self.verdict(strategy_version)
        return v["reason"] if v.get("benched") else None
