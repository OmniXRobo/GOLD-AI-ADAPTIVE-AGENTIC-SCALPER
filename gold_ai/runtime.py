"""Wires all agents and services into the API process.

Without --mt5 the API runs in research mode (stored ticks, backtests, walk-forward,
dashboard). With --mt5 it also connects to the local terminal read-only, captures
the broker's gold symbol spec, starts the tick collector and the live virtual engine,
and turns risk-approved non-exploratory virtual decisions into signal-only alerts.
No execution adapter is started here: real/demo execution stays off.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable

from fastapi import HTTPException

from .agents.decision import STYLES, StrategyParams, style_params
from .agents.health import HeartbeatRegistry, Supervisor, SystemHealthAgent
from .agents.institutional import InstitutionalFlowAgent
from .agents.maturity import assess, assess_all_brokers
from .agents.self_healing import SelfHealingAgent, model_scope
from .market.trade_context import IntermarketMonitor, TradeContextAgent
from .agents.trade_learner import THRESHOLDS as TRADE_LEARNER_THRESHOLDS, TradeHistoryLearner
from .api.app import AppState, create_app, json_safe_any
from .backup import BackupService
from .brokers.mock_feed import synthetic_spec
from .strategies import investigation
from .config import Settings
from .domain import SymbolSpec
from .memory.store import MemoryStore
from .news import CalendarFileSource, NewsAgent
from .notifications import DashboardChannel, SignalService, channels_from_settings
from .notifications.service import TOKENS_KEY

log = logging.getLogger(__name__)


def register_services(state: AppState, *, news: NewsAgent | None = None,
                      institutional: InstitutionalFlowAgent | None = None,
                      heartbeats: HeartbeatRegistry | None = None,
                      health_agent: SystemHealthAgent | None = None,
                      supervisor: Supervisor | None = None) -> dict:
    """Attach optional service providers to the API. Returns the created service objects."""
    s = state
    news = news or NewsAgent(sources=[
        CalendarFileSource(os.path.expandvars(p), name=f"calendar_file:{Path(p).name}")
        for p in s.settings.news_calendar_files])
    institutional = institutional or InstitutionalFlowAgent()
    heartbeats = heartbeats or HeartbeatRegistry()
    dashboard = DashboardChannel()
    signals = SignalService(s.store, s.auth, channels_from_settings(s.settings, dashboard=dashboard))
    spec = next(iter(s.specs.values()), None) or synthetic_spec()
    healer = SelfHealingAgent(s.settings, spec, s.store)
    backups = BackupService(s.store, s.settings.database_url, Path(s.settings.data_dir) / "backups")
    health = health_agent or SystemHealthAgent(
        connector=next(iter(s.connectors.values()), None), store=s.store, heartbeats=heartbeats,
        supervisor=supervisor, disk_path=s.settings.data_dir if Path(s.settings.data_dir).exists() else ".")

    maturity_cache: dict[str | None, tuple[float, dict]] = {}

    def maturity(broker: str | None = None):
        # Grading every broker's evidence takes ~9 s on the VPS (thousands of trades, bootstrap intervals);
        # the inputs change slowly, so a 60 s cache keeps the AI Maturity page responsive.
        hit = maturity_cache.get(broker)
        if hit and time.monotonic() - hit[0] < 60:
            return hit[1]
        ops = health.run().as_operational_checks()
        if broker:
            out = assess(s.store, broker, operational_checks=ops).to_dict()
        else:
            reports = assess_all_brokers(s.store, operational_checks=ops)
            out = {"brokers": {b: r.to_dict() for b, r in reports.items()}}
        maturity_cache[broker] = (time.monotonic(), out)
        return out

    def signal_list():
        signals.expire_stale()
        toks = s.store.kv_get(TOKENS_KEY, {}) or {}
        out = []
        for sig in signals.list():
            d = sig.to_dict()
            if d.get("status") == "pending" and sig.id in toks:
                d["action_token"] = toks[sig.id]
            out.append(d)
        return out

    def signal_action(signal_id, action, token, user):
        r = signals.act(signal_id, action, token, actor=user.username)
        if not r.ok:
            raise HTTPException(400, r.reason)
        return {"ok": True, "reason": r.reason, "signal": r.signal.to_dict() if r.signal else None,
                "execution_requested": r.execution_requested, "order_placed": False}

    def news_view():
        now = datetime.now(timezone.utc)
        return json_safe_any({
            "events": [asdict(e) for e in news.events],
            "blackout_active": _blackout(state, now),
            "flags": news.regime_flags(now), "source_errors": getattr(news, "source_errors", []),
        })

    def institutional_view():
        f = institutional.features(datetime.now(timezone.utc))
        d = {"available": f.available, "features": f.values, "sources": f.sources}
        if not f.available:
            d["reason"] = "no licensed institutional data source configured"
        return d

    def system_health():
        d = health.run().to_dict()
        # Dashboard contract: `overall` plus a human-readable `detail`; raw values kept under `data`.
        checks = [{"name": c["name"], "status": c["status"], "detail": c.get("message", ""),
                   "data": c.get("detail")} for c in d.get("checks", [])]
        return json_safe_any({"overall": d.get("status"), "time": d.get("time"), "checks": checks})

    def owner_only(user):
        if user.role != "owner":
            raise HTTPException(403, "owner only")

    def apply_to_engine(version: str) -> dict:
        """Load an approved version's strategy into the live virtual engine it was validated for."""
        m = s.store.get_model(version) or {}
        broker, symbol, style = model_scope(m)
        engine = next((e for e in s.virtual_engines.values() if e.style == style
                       and (symbol is None or e.spec.symbol == symbol)
                       and (broker is None or e.spec.broker == broker)), None)
        if engine is None:
            return {"applied": False, "reason": f"no running {style} engine for {symbol or 'this model'}"}
        engine.apply_params(StrategyParams(**m["params"]), version)
        return {"applied": True, "engine": engine.key, "strategy_version": engine.agent.params.version()}

    def promote(version, user):
        owner_only(user)
        try:
            out = healer.promote(version, user)
            return json_safe_any({**out, "live_engine": apply_to_engine(version)})
        except (KeyError, ValueError, PermissionError, TypeError) as e:
            raise HTTPException(400, str(e))

    def rollback(version, user):
        owner_only(user)
        try:
            out = healer.rollback(version, user)
            return json_safe_any({**out, "live_engine": apply_to_engine(version)})
        except (KeyError, ValueError, PermissionError, TypeError) as e:
            raise HTTPException(400, str(e))

    def backup_list():
        root = backups.backup_dir
        if not root.exists():
            return []
        out = []
        for f in sorted(root.glob("gold_ai-*")):
            if f.suffix not in (".db", ".pgdump"):
                continue
            out.append({"name": f.name, "path": str(f), "size_bytes": f.stat().st_size,
                        "created_at": datetime.fromtimestamp(f.stat().st_mtime, timezone.utc).isoformat()})
        return out

    def create_backup(user):
        owner_only(user)
        m = backups.backup(user)
        return {"name": m["file"], "path": m["path"], "size_bytes": m.get("size"), "created_at": m["created_at"],
                "sha256": m.get("sha256"), "status": m.get("status", "completed")}

    s.extras.update({
        "maturity": maturity,
        "self_healing": lambda: json_safe_any({"history": healer.history(),
                                               "current_diagnosis": (healer.history() or [None])[-1]}),
        "system_health": system_health,
        "news": news_view,
        "institutional": institutional_view,
        "signals": signal_list,
        "signal_action": signal_action,
        "promote": promote,
        "rollback": rollback,
        "backups": backup_list,
        "create_backup": create_backup,
        "trade_learner": lambda: json_safe_any({"latest": TradeHistoryLearner(state.store).latest(),
                                                "thresholds": list(TRADE_LEARNER_THRESHOLDS)}),
    })
    return {"news": news, "institutional": institutional, "signals": signals, "healer": healer,
            "backups": backups, "health": health, "heartbeats": heartbeats, "dashboard_channel": dashboard}


SELF_HEAL_INTERVAL = timedelta(hours=24)
SELF_HEAL_RECENT_TRADES = 50


def scheduled_self_healing(engine, healer: SelfHealingAgent, store: MemoryStore, *,
                           error_counters: dict[str, int] | None = None, now: datetime | None = None,
                           interval: timedelta = SELF_HEAL_INTERVAL) -> dict | None:
    """One scheduled self-healing check on Memory C (live virtual) trades for the engine's broker/symbol.

    Runs at most once per `interval` (last run persisted, so restarts do not repeat it). The last
    SELF_HEAL_RECENT_TRADES closed virtual trades are compared with the ones before them; candidates are
    backtested/walk-forwarded on the last 2 days of stored ticks and only registered as "validated" —
    activation always needs the owner. Returns the recorded history entry, or None when not due.
    """
    from .domain import MemoryDomain
    from .engines.walkforward import WalkForwardConfig
    now = now or datetime.now(timezone.utc)
    style = getattr(engine, "style", "scalp")
    key = f"self_healing:last_cycle:{engine.spec.broker}:{engine.spec.symbol}" + ("" if style == "scalp" else f":{style}")
    last = store.kv_get(key)
    if last and now - datetime.fromisoformat(last) < interval:
        return None
    trades = [t for t in store.load_trades(MemoryDomain.VIRTUAL, broker=engine.spec.broker,
                                           symbols=[engine.spec.symbol])
              if t.exit_time is not None and t.context.get("style", "scalp") == style]
    trades.sort(key=lambda t: t.exit_time)
    recent, baseline = trades[-SELF_HEAL_RECENT_TRADES:], trades[:-SELF_HEAL_RECENT_TRADES][-200:]
    ticks = store.load_ticks(engine.spec.broker, engine.spec.symbol, now - timedelta(days=2), now)
    feed = [t for t in ticks if t.time >= now - timedelta(minutes=10)]
    healer.run_cycle(engine.agent.params, ticks, baseline, recent,
                     WalkForwardConfig(timedelta(hours=24), timedelta(hours=6), timedelta(hours=6)),
                     incumbent_version=engine.agent.model.version(), model=engine.agent.model,
                     error_counters=error_counters, now=now, data_source="mt5_live_demo",
                     actor="self_healing_scheduler", feed_ticks=feed)
    store.kv_set(key, now.isoformat())
    return healer.history()[-1]


TRADE_LEARN_INTERVAL = timedelta(hours=24)


def scheduled_trade_learning(engine, learner: TradeHistoryLearner, store: MemoryStore, *,
                             now: datetime | None = None, interval: timedelta = TRADE_LEARN_INTERVAL):
    """Once a day per engine: replay its closed virtual trades and register a validated threshold candidate when
    the held-out evidence supports one (agents/trade_learner.py). Activation always needs the owner."""
    now = now or datetime.now(timezone.utc)
    key = f"trade_learner:last_run:{engine.key}"
    last = store.kv_get(key)
    if last and now - datetime.fromisoformat(last) < interval:
        return None
    rep = learner.run(engine, actor="trade_learner_scheduler")
    store.kv_set(key, now.isoformat())
    return rep


def _blackout(state: AppState, now: datetime) -> bool:
    return any(e.loop.risk.blocked_by_news(now) is not None for e in state.virtual_engines.values())


def resolve_symbols(conn, broker: str, wanted: list[str], override: str | None = None) -> list[SymbolSpec]:
    """Match each wanted canonical instrument to the broker's own symbol and read its spec (read-only).

    `override` is a broker symbol name given on the command line (e.g. XAUUSD.sd); it replaces discovery
    for its instrument. Other instruments prefer the gold symbol's account-type suffix. An instrument the
    broker does not offer, or whose spec cannot be read, is logged and skipped.
    """
    from .instruments import INSTRUMENTS, canonical, suffix_of
    wanted = [w.upper() for w in wanted]
    over_inst = canonical(override) if override else None
    if override and over_inst is None:
        over_inst = "XAUUSD"   # unknown name: treat as the gold symbol, as before
    if over_inst and over_inst not in wanted:
        wanted.insert(0, over_inst)
    if "XAUUSD" in wanted:     # gold first: it is the primary instrument and sets the preferred suffix
        wanted.remove("XAUUSD")
        wanted.insert(0, "XAUUSD")
    specs: list[SymbolSpec] = []
    prefer: str | None = None
    for inst in wanted:
        if inst not in INSTRUMENTS:
            log.warning("unknown instrument %s in settings.symbols; supported: %s", inst, ", ".join(INSTRUMENTS))
            continue
        if inst == over_inst:
            names = [override]
        elif inst == "XAUUSD":
            names = conn.discover_gold()
        else:
            names = conn.discover(inst, prefer)
        if not names:
            log.warning("%s: no matching symbol at %s; skipped", inst, broker)
            continue
        try:
            spec = conn.symbol_spec(names[0], broker)
        except Exception as e:
            log.warning("%s: could not read spec for %s (%s); skipped", inst, names[0], e)
            continue
        if inst == "XAUUSD":
            prefer = suffix_of(spec.symbol)
        log.info("%s -> %s (%s)", inst, spec.symbol, broker)
        specs.append(spec)
    return specs


def _engine_worker(engine, heartbeats: HeartbeatRegistry, beat_name: str):
    warmed = threading.Event()

    def run_engine(stop: threading.Event) -> None:
        # Warm-up replays up to 7 days of stored ticks (minutes on a VPS), so it runs here rather
        # than before the API starts; it happens once, not again after a worker restart.
        if not warmed.is_set():
            engine.warm_up()
            warmed.set()
        while True:
            engine.poll_once()
            heartbeats.beat(beat_name)
            if stop.wait(engine.poll_interval) or engine._stop.is_set():
                return
    return run_engine


def build_runtime(settings: Settings, store: MemoryStore, *, use_mt5: bool = False, terminal_path: str | None = None,
                  symbol: str | None = None, dashboard_dir: str | None = None,
                  connector_factory: Callable | None = None):
    """Returns (app, supervisor). Call `supervisor.start()` to run the background workers; a crashed
    worker is restarted with exponential backoff and recorded as an incident."""
    state = AppState(settings, store)
    investigation.seed(store)   # before any engine registers a model snapshot
    heartbeats = HeartbeatRegistry()
    supervisor = Supervisor(store, heartbeats=heartbeats)
    engines: list = []
    from .risk.engine import SymbolGuard
    symbol_guard = SymbolGuard()   # entry spacing and loss pause per symbol across the scalp and swing engines
    from .agents.performance_guard import PerformanceGuard
    perf_guard = PerformanceGuard(store) if settings.performance_guard_enabled else None
    state.performance_guard = perf_guard
    lanes: list = []
    collectors: dict[str, object] = {}
    if use_mt5:
        from .brokers.mt5_connector import MT5ReadOnlyConnector
        from .collector import TickCollector
        from .engines.live_virtual import LiveVirtualEngine
        from .engines.research_lanes import ResearchLaneEngine, lane_params
        from .instruments import canonical
        pinned = ((settings.mt5_login, settings.mt5_server)
                  if settings.mt5_login and settings.mt5_server else None)
        conn = connector_factory() if connector_factory else MT5ReadOnlyConnector(
            terminal_path=terminal_path, expected_account=pinned)
        if not conn.connect():
            raise RuntimeError("could not connect to the MT5 terminal"
                               + (f" on account {pinned[0]} ({pinned[1]})" if pinned else ""))
        acct = conn.account()
        specs = resolve_symbols(conn, acct.broker, settings.symbols, override=symbol)
        if not specs:
            raise RuntimeError("no symbol validated from broker metadata; pass --symbol explicitly")
        state.connectors[acct.broker] = conn
        for i, spec in enumerate(specs):
            store.kv_set(f"spec:{spec.broker}:{spec.symbol}",
                         {**asdict(spec), "filling_modes": list(spec.filling_modes)})
            store.audit("runtime", "mt5_connected", {"broker": acct.broker, "server": acct.server,
                                                     "account": acct.login, "mode": acct.trade_mode,
                                                     "symbol": spec.symbol})
            state.specs[(spec.broker, spec.symbol)] = spec
            # The first symbol keeps the original worker names; the others are suffixed with their symbol.
            tag = "" if i == 0 else f":{spec.symbol}"
            collector = TickCollector(conn, store, spec.broker, spec.symbol)
            collectors[spec.symbol] = collector
            state.collectors[spec.symbol] = collector
            supervisor.register(f"collector{tag}", collector.run)
            # One engine per trade style: scalping (M1/M5/M15, held up to 1 h) and swing (M15/H1/H4, up to
            # 3 days). Each has its own virtual account, open position, learning model and trade history.
            for style in settings.trade_styles:
                if style not in STYLES:
                    log.warning("unknown trade style %s in settings.trade_styles; supported: %s", style,
                                ", ".join(STYLES))
                    continue
                engine = LiveVirtualEngine(settings, spec, conn, store,
                                           params=style_params(style, exploration_rate=settings.virtual_exploration_rate),
                                           account=f"virtual-{acct.login}")
                sfx = "" if style == "scalp" else f":{style}"
                state.virtual_engines[f"{spec.broker}:{spec.symbol}{sfx}"] = engine
                engine.loop.risk.shared, engine.loop.risk.owner_tag = symbol_guard, f"{style} engine"
                engine.loop.performance_guard = perf_guard
                engines.append(engine)
                name = f"live_virtual{sfx}{tag}"
                supervisor.register(name, _engine_worker(engine, heartbeats, name))
            # Forward research lanes (simulation only, no signals, no self-healing): see engines/research_lanes.py.
            if canonical(spec.symbol) in {canonical(x) or x for x in settings.research_lane_symbols}:
                for cfg in settings.research_lanes:
                    try:
                        lane = ResearchLaneEngine(settings, spec, conn, store, lane_params(cfg),
                                                  account=f"research-{acct.login}")
                    except (TypeError, ValueError) as e:
                        log.warning("research lane %s not started: %s", cfg, e)
                        continue
                    state.research_lanes[lane.key] = lane
                    # Lanes share only the exposure check (no doubled same-direction position on the symbol);
                    # their measurement risk keeps its own spacing rules.
                    lane.loop.risk.shared, lane.loop.risk.shared_spacing = symbol_guard, False
                    lane.loop.risk.owner_tag = f"research {lane.agent.params.setup} rr{lane.agent.params.risk_reward:g}"
                    lane.loop.performance_guard = perf_guard
                    lanes.append(lane)
                    name = f"research_lane:{lane.agent.params.setup}{tag}"
                    if name in supervisor.status():   # second lane of the same setup (different variant)
                        name = f"research_lane:{lane.agent.params.setup}:rr{lane.agent.params.risk_reward:g}{tag}"
                    supervisor.register(name, _engine_worker(lane, heartbeats, name))

    svc = register_services(state, heartbeats=heartbeats, supervisor=supervisor)
    if engines:
        news: NewsAgent = svc["news"]
        signals: SignalService = svc["signals"]
        healers = {e.key: (svc["healer"] if i == 0 else SelfHealingAgent(settings, e.spec, store))
                   for i, e in enumerate(engines)}
        if settings.demo_execution_enabled:
            from .demo_mirror import DemoMirror
            from .instruments import canonical as _canon
            wanted = {_canon(x) or x for x in settings.demo_execution_symbols}
            for e in engines:
                if (_canon(e.spec.symbol) or e.spec.symbol) in wanted and e.style in settings.demo_execution_styles:
                    try:
                        m = DemoMirror(e, state.connectors[e.spec.broker], state.auth, store, settings,
                                       lots=settings.demo_execution_lots,
                                       max_risk_per_trade_pct=settings.demo_execution_max_risk_pct,
                                       include_exploration=settings.demo_execution_include_exploration)
                        state.demo_mirrors[e.key] = m
                        rep = m.adapter.reconcile()
                        log.info("demo mirror on for %s (magic %s, %s lots); reconcile: %d matched, %d orphans",
                                 e.key, m.magic, m.lots, len(rep.matched), len(rep.orphans))
                    except Exception:
                        log.exception("demo mirror for %s not started", e.key)
            lane_keys = set(settings.demo_execution_lanes)
            for ln in lanes:
                p = ln.agent.params
                if (f"{p.setup}:{float(p.risk_reward)}" in lane_keys
                        and (_canon(ln.spec.symbol) or ln.spec.symbol) in wanted):
                    try:
                        m = DemoMirror(ln, state.connectors[ln.spec.broker], state.auth, store, settings,
                                       lots=settings.demo_execution_lots,
                                       max_risk_per_trade_pct=settings.demo_execution_max_risk_pct,
                                       include_exploration=True)   # lanes label every entry exploration
                        state.demo_mirrors[ln.key] = m
                        log.info("demo mirror on for research lane %s (magic %s)", ln.key, m.magic)
                    except Exception:
                        log.exception("demo mirror for lane %s not started", ln.key)

        for engine in [*engines, *lanes]:   # lanes signal only while promoted to champion
            engine.signal_hook = (lambda p, tick, e=engine:
                                  signals.create(p, tick, e.spec.broker, e.spec.symbol,
                                                 max_hold_seconds=e.agent.params.max_hold_seconds))

        # Technical, news, intermarket and regime context recorded with every virtual and research trade.
        intermarket = IntermarketMonitor()
        context_agent = TradeContextAgent(news=news, intermarket=intermarket)
        for lane in lanes:
            if hasattr(lane.agent.setup, "set_events_provider"):
                lane.agent.setup.set_events_provider(lambda: news.events)
        for engine in [*engines, *lanes]:
            engine.loop.context_provider = (lambda tick, st, e=engine: context_agent.snapshot(e.spec.symbol, tick, st))

        def intermarket_sampler(stop: threading.Event) -> None:
            while not stop.wait(60):
                for e in engines:
                    intermarket.observe(e.spec.symbol, e.loop.last_tick)
        supervisor.register("intermarket", intermarket_sampler)

        def news_sync(stop: threading.Event) -> None:
            # Released figures are kept for 14 days in kv (the MT5 export only covers yesterday onwards), so the
            # Fundamental tab and the news agent still see last week's releases after a restart.
            news.restore_released(store.kv_get("news_released_events", []) or [])
            while True:   # refresh at start, then every 5 minutes
                now = datetime.now(timezone.utc)
                try:
                    n = news.refresh(now - timedelta(days=1), now + timedelta(days=7))
                    store.kv_set("news_released_events", news.released_records(now - timedelta(days=14)))
                    for e in [*engines, *lanes]:
                        news.sync_risk_engine(e.loop.risk)
                    log.info("news refresh: %d events loaded, %d upcoming high-impact in 24 h", n,
                             sum(e.impact == "high" for e in news.upcoming(now)))
                except Exception:
                    log.exception("news refresh failed")
                if stop.wait(300):
                    return
        supervisor.register("news_sync", news_sync)

        def self_healing(stop: threading.Event) -> None:
            # First check an hour after start (feed settled), then every 10 min whether the 24 h interval is due.
            delay = 3600
            from .storage_manager import nonessential_suspended
            while not stop.wait(delay):
                if nonessential_suspended(store):           # disk >= 95 %: backtests wait
                    delay = 600
                    continue
                for e in engines:
                    try:
                        scheduled_self_healing(e, healers[e.key], store,
                                               error_counters={"collector": collectors[e.spec.symbol].errors})
                    except Exception:
                        log.exception("self-healing check failed for %s", e.key)
                delay = 600
        supervisor.register("self_healing", self_healing)

        from .agents import strategy_selector as _selector
        from .agents.adaptive_review import AdaptiveReview

        def _heal_version(version: str) -> dict:
            done = []
            for e in engines:
                if e.agent.params.version() == version:
                    r = scheduled_self_healing(e, healers[e.key], store, interval=timedelta(0),
                                               error_counters={"collector": collectors[e.spec.symbol].errors})
                    done.append({"engine": e.key, "cycle": (r or {}).get("id") if isinstance(r, dict) else None})
            return {"engines": done} if done else {"note": "no running engine uses this version"}

        review = AdaptiveReview(
            store, request_healing=_heal_version,
            scoreboard=lambda: _selector.scoreboard(store, state.research_lanes.values(),
                                                    _selector.PromotionCriteria(**settings.promotion_criteria)))
        state.extras["adaptive_review"] = review

        def adaptive_review_worker(stop: threading.Event) -> None:
            # Checks every 10 min (first after 30 min) whether the 48 h review is due; skips while paused or
            # while disk usage has paused non-essential work.
            from .storage_manager import nonessential_suspended
            delay = 1800
            while not stop.wait(delay):
                delay = 600
                try:
                    if review.due() and not nonessential_suspended(store):
                        c = review.run("scheduler")
                        log.info("adaptive review %s: %s", c["id"], c["summary"]["headline"])
                except Exception:
                    log.exception("adaptive review failed")
        supervisor.register("adaptive_review", adaptive_review_worker)

        def trade_learning(stop: threading.Event) -> None:
            # Re-reads every engine's closed virtual trades once a day (first check 2 h after start).
            from .storage_manager import nonessential_suspended
            learner, delay = TradeHistoryLearner(store), 7200
            while not stop.wait(delay):
                if nonessential_suspended(store):
                    delay = 600
                    continue
                for e in engines:
                    try:
                        scheduled_trade_learning(e, learner, store)
                    except Exception:
                        log.exception("trade-history learning failed for %s", e.key)
                delay = 600
        supervisor.register("trade_learner", trade_learning)

        def db_maintenance(stop: threading.Event) -> None:
            # SQLite WAL: readers that never pause let the -wal file grow (3.4 GB on the VPS). Copy it back
            # every 10 minutes and try to shrink it every hour; both give up at once if they would block.
            n = 0
            while not stop.wait(600):
                n += 1
                try:
                    r = store.checkpoint("TRUNCATE" if n % 6 == 0 else "PASSIVE")
                    if r is not None:
                        log.info("database checkpoint: %s", r)
                except Exception:
                    log.exception("database checkpoint failed")
        supervisor.register("db_maintenance", db_maintenance)

        if settings.storage_manager_enabled:
            from .storage_manager import StorageManager, StoragePolicy
            storage = StorageManager(store, settings.database_url, settings.data_dir, "logs", StoragePolicy(
                log_retention_days=settings.log_retention_days, temp_retention_hours=settings.temp_retention_hours,
                analysis_retention_days=settings.analysis_retention_days,
                extra_log_dirs=list(settings.storage_extra_log_dirs)), auto_cleanup=settings.storage_auto_cleanup)
            state.extras["storage_status"] = storage.status
            state.extras["storage_cleanup"] = storage.cleanup

            def storage_watch(stop: threading.Event) -> None:
                # Disk check every 10 minutes (first after 2 min); a daily safe cleanup regardless of the level.
                delay, last_daily = 120, None
                while not stop.wait(delay):
                    try:
                        storage.check()
                        today = datetime.now(timezone.utc).date()
                        if last_daily != today:
                            if last_daily is not None and settings.storage_auto_cleanup:
                                storage.cleanup("daily retention")
                            last_daily = today
                    except Exception:
                        log.exception("storage check failed")
                    delay = 600
            supervisor.register("storage_manager", storage_watch)

        if settings.tick_retention_days and store.tick_archive is not None:
            from .memory.tick_archive import archive_old_ticks

            def tick_retention(stop: threading.Event) -> None:
                # Once a day (first run 15 min after start): move ticks older than the retention window to the
                # compressed archive. Each day's file is verified before its rows are deleted.
                delay = 900
                while not stop.wait(delay):
                    try:
                        cutoff = datetime.now(timezone.utc) - timedelta(days=settings.tick_retention_days)
                        done = archive_old_ticks(store, store.tick_archive, cutoff, stop=stop)
                        if done:
                            log.info("tick retention: archived %s", done)
                            store.audit("runtime", "ticks_archived", {"before": cutoff.isoformat(), **done})
                    except Exception:
                        log.exception("tick retention failed")
                    delay = 86400
            supervisor.register("tick_retention", tick_retention)
    app = create_app(state, dashboard_dir)
    return app, supervisor
