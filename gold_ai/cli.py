"""Command-line entry point: `python -m gold_ai <command>`.

Commands
  create-user     create the owner/operator/viewer account (prompts for password)
  import-ticks    load an MT5 tick export / CSV into persistent storage
  backtest        Engine A on stored ticks
  walkforward     Engine B on stored ticks
  research        evaluate every setup and feature on stored ticks (chronological splits, baselines, costs)
  serve           start the API/dashboard (+ MT5 collector and live virtual engine with --mt5)
"""
from __future__ import annotations

import argparse
import getpass
import json
import logging
import re
import sys
from datetime import datetime, timedelta, timezone

from .agents.decision import StrategyParams
from .config import load_settings
from .domain import MemoryDomain, SymbolSpec
from .engines.backtest import run_backtest
from .engines.metrics import json_safe
from .engines.walkforward import WalkForwardConfig, run_walkforward
from .market.ingest import QualityReport, load_tick_file
from .memory.store import MemoryStore
from .security.auth import AuthService

log = logging.getLogger("gold_ai")


def _spec_from_store(store: MemoryStore, broker: str, symbol: str) -> SymbolSpec:
    d = store.kv_get(f"spec:{broker}:{symbol}")
    if not d:
        sys.exit(f"No symbol specification stored for {broker}/{symbol}. Run `serve --mt5` once to capture "
                 f"it from the broker, or `import-spec` with the EA's JSON snapshot.")
    d["filling_modes"] = tuple(d.get("filling_modes", ()))
    return SymbolSpec(**d)


class RedactTokens(logging.Filter):
    """Keep session tokens (WebSocket `?token=...`) out of uvicorn's logs."""

    _pat = re.compile(r"(token=)[^&\s\"]+")

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.args, tuple):
            record.args = tuple(self._pat.sub(r"\1REDACTED", a) if isinstance(a, str) else a for a in record.args)
        if isinstance(record.msg, str):
            record.msg = self._pat.sub(r"\1REDACTED", record.msg)
        return True


def _dt(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s) if s else None


def _research(a, settings, store: MemoryStore) -> int:
    import os
    from pathlib import Path

    from .news.agent import NewsAgent
    from .news.sources import CalendarFileSource
    from .research.features import evaluate_features, features_markdown
    from .research.setup_eval import VARIANT_PRESETS, ResearchConfig, evaluate_setups, to_markdown
    from .strategies.setups import RESEARCH_SETUPS

    from .research.stream import TickStream

    spec = _spec_from_store(store, a.broker, a.symbol)
    ticks = TickStream.from_store(store, a.broker, a.symbol, _dt(a.start), _dt(a.end))   # read in 6 h chunks
    if ticks is None:
        sys.exit("no stored ticks for that broker/symbol/period")
    sources = {r["source"] for r in store.tick_stats() if r["broker"] == a.broker and r["symbol"] == a.symbol}
    data_source = ",".join(sorted(sources)) or "stored"
    news = NewsAgent(sources=[CalendarFileSource(os.path.expandvars(p), name=Path(p).name)
                              for p in settings.news_calendar_files])
    news.refresh(ticks.start - timedelta(days=1), ticks.end + timedelta(days=1))
    cfg = ResearchConfig(setups=tuple(x.strip() for x in a.setups.split(",")) if a.setups else RESEARCH_SETUPS,
                         risk_rewards=tuple(float(x) for x in a.rr.split(",")), min_test_trades=a.min_test_trades,
                         variants=VARIANT_PRESETS.get(a.variants) or tuple(json.loads(a.variants)))
    log.info("research on ticks %s -> %s (%s), %d calendar events", ticks.start, ticks.end, data_source,
             len(news.events))
    rep = evaluate_setups(settings, spec, ticks, cfg, news=news.risk_events(), store=store, data_source=data_source,
                          progress=lambda m: log.info("research: %s", m))
    md = to_markdown(rep)
    out = {"report": rep.to_dict()}
    if not a.no_features:
        feats = evaluate_features(ticks, spec)
        md += "\n" + features_markdown(feats)
        out["features"] = json_safe(feats)
    dest = Path(a.out or Path(settings.data_dir) / "research")
    dest.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (dest / f"research-{a.symbol}-{stamp}.md").write_text(md, encoding="utf-8")
    (dest / f"research-{a.symbol}-{stamp}.json").write_text(json.dumps(out, indent=2, default=str), encoding="utf-8")
    store.audit("cli", "research", {"broker": a.broker, "symbol": a.symbol, "ticks": rep.ticks,
                                    "verdicts": {s.setup: s.verdict for s in rep.setups}})
    print(md.encode("ascii", "replace").decode())
    print(f"report written to {dest}")
    return 0


def _regime_eval(a, settings, store: MemoryStore) -> int:
    from pathlib import Path

    from .agents.regime import RegimeConfig
    from .market.candles import CandleBuilder
    from .research.regime_eval import RegimeEvalConfig, evaluate_regimes, regime_markdown
    from .research.stream import TickStream

    ticks = TickStream.from_store(store, a.broker, a.symbol, _dt(a.start), _dt(a.end))
    if ticks is None:
        sys.exit("no stored ticks for that broker/symbol/period")
    b = CandleBuilder(a.tf)
    bars = [c for t in ticks if (c := b.update(t)) is not None]   # streamed: only bars are kept in memory
    log.info("regime benchmark on %d %s bars (%s -> %s)", len(bars), a.tf, ticks.start, ticks.end)
    rep = evaluate_regimes(bars, RegimeEvalConfig(horizon=a.horizon), RegimeConfig(n_states=a.states),
                           timeframe=a.tf, progress=lambda m: log.info("regime-eval: %s", m))
    rep.update(broker=a.broker, symbol=a.symbol)
    md = regime_markdown(rep)
    dest = Path(a.out or Path(settings.data_dir) / "research")
    dest.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (dest / f"regime-{a.symbol}-{stamp}.md").write_text(md, encoding="utf-8")
    (dest / f"regime-{a.symbol}-{stamp}.json").write_text(json.dumps(rep, indent=2, default=str), encoding="utf-8")
    store.audit("cli", "regime_eval", {"broker": a.broker, "symbol": a.symbol, "bars": rep["bars"],
                                       "verdict": rep["verdict"]})
    print(md.encode("ascii", "replace").decode())
    print(f"report written to {dest}")
    return 0


def _audit_trades(a, settings, store: MemoryStore) -> int:
    from pathlib import Path

    from .instruments import canonical
    from .research.trade_audit import audit_markdown, audit_trades, safe_name

    domain = MemoryDomain(a.domain)
    names = None
    if a.symbol:
        want = canonical(a.symbol)
        names = [x for x in store.trade_symbols(domain) if x == a.symbol or (want and canonical(x) == want)]
    ts = store.load_trades(domain, broker=a.broker, symbols=names)
    if a.style:
        ts = [t for t in ts if t.context.get("style", "scalp") == a.style]
    if a.since:
        since = _dt(a.since)
        since = since if since.tzinfo else since.replace(tzinfo=timezone.utc)
        ts = [t for t in ts if t.entry_time >= since]
    filters = {k: v for k, v in (("broker", a.broker), ("symbol", a.symbol), ("style", a.style),
                                 ("since", a.since)) if v}
    rep = audit_trades(ts, domain=domain.value, filters=filters, local_timezone=settings.risk.local_timezone)
    md = audit_markdown(rep)
    dest = Path(a.out or Path(settings.data_dir) / "audit")
    dest.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = safe_name(f"audit-{domain.value}-{a.symbol or 'all'}-{stamp}")
    (dest / f"{base}.md").write_text(md, encoding="utf-8")
    (dest / f"{base}.json").write_text(json.dumps(json_safe(rep), indent=2, default=str), encoding="utf-8")
    store.audit("cli", "audit_trades", {"domain": domain.value, "filters": filters, "trades": rep["closed_trades"]})
    print(md.encode("ascii", "replace").decode())
    print(f"report written to {dest}")
    return 0


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    ap = argparse.ArgumentParser(prog="gold_ai")
    ap.add_argument("--config", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)

    u = sub.add_parser("create-user")
    u.add_argument("username")
    u.add_argument("--role", default="owner", choices=["owner", "operator", "viewer"])

    it = sub.add_parser("import-ticks")
    it.add_argument("path")
    it.add_argument("--broker", required=True)
    it.add_argument("--symbol", required=True)
    it.add_argument("--format", default="auto", choices=["auto", "mt5", "csv"])
    it.add_argument("--tz-offset-hours", type=float, default=0.0, help="server time offset from UTC")

    isp = sub.add_parser("import-spec", help="store a symbol spec from the EA's *_spec.json snapshot")
    isp.add_argument("path")
    isp.add_argument("--broker", required=True)
    isp.add_argument("--commission-per-lot-side", type=float, default=0.0)

    bf = sub.add_parser("backfill-ticks", help="copy the broker's tick history from a logged-in terminal (read-only)")
    bf.add_argument("--terminal-path", default=None)
    bf.add_argument("--symbol", default=None, help="broker symbol to copy (default: the discovered gold symbol)")
    bf.add_argument("--instrument", default=None, help="discover the broker symbol for this instrument, e.g. EURUSD")
    bf.add_argument("--days", type=float, default=5)
    bf.add_argument("--offset-from", default=None,
                    help="measure the broker's server-time offset on this symbol (one that is quoting now)")

    for name in ("backtest", "walkforward"):
        p = sub.add_parser(name)
        p.add_argument("--broker", required=True)
        p.add_argument("--symbol", required=True)
        p.add_argument("--start")
        p.add_argument("--end")
        p.add_argument("--params", default="{}", help="JSON StrategyParams overrides")
        if name == "walkforward":
            p.add_argument("--train-days", type=float, default=30)
            p.add_argument("--validation-days", type=float, default=7)
            p.add_argument("--test-days", type=float, default=7)
            p.add_argument("--anchored", action="store_true")

    rs = sub.add_parser("research", help="evaluate every strategy setup and indicator on stored ticks; "
                                         "writes a report to <data_dir>/research and runs to Memory A")
    rs.add_argument("--broker", required=True)
    rs.add_argument("--symbol", required=True)
    rs.add_argument("--start")
    rs.add_argument("--end")
    rs.add_argument("--setups", default=None, help="comma-separated setup names (default: all research setups)")
    rs.add_argument("--rr", default="1.0,1.5,2.0", help="reward:risk grid, chosen on the validation split")
    rs.add_argument("--variants", default="plain",
                    help='preset name (plain, cost-round2, intraday-round3, volatility-round5, session-round6, exits-round7) or a JSON list of rule overrides crossed with --rr, '
                         'e.g. \'[{}, {"min_atr_spread": 10}]\'')
    rs.add_argument("--min-test-trades", type=int, default=30)
    rs.add_argument("--no-features", action="store_true", help="skip the indicator evaluation")
    rs.add_argument("--out", default=None, help="report directory (default <data_dir>/research)")

    rg = sub.add_parser("regime-eval", help="out-of-sample benchmark of regime labels (rule vs HMM vs random) on "
                                            "stored ticks; research only, writes a report to <data_dir>/research")
    rg.add_argument("--broker", required=True)
    rg.add_argument("--symbol", required=True)
    rg.add_argument("--start")
    rg.add_argument("--end")
    rg.add_argument("--tf", default="M5", choices=["M1", "M5", "M15", "H1"])
    rg.add_argument("--states", type=int, default=4)
    rg.add_argument("--horizon", type=int, default=12, help="bars ahead for the future-volatility target")
    rg.add_argument("--out", default=None)

    au = sub.add_parser("audit-trades", help="read-only audit of stored trades (reconciles dashboard figures, "
                                             "breaks results down by rule, exit, regime, costs; checks integrity)")
    au.add_argument("--domain", default="virtual", choices=[d.value for d in MemoryDomain])
    au.add_argument("--broker", default=None)
    au.add_argument("--symbol", default=None, help="broker symbol or instrument (XAUUSD matches XAUUSD.sd)")
    au.add_argument("--style", default=None, choices=["scalp", "swing", "research"])
    au.add_argument("--since", default=None, help="ISO time; only trades entered at or after it")
    au.add_argument("--out", default=None, help="report directory (default <data_dir>/audit)")

    bk = sub.add_parser("backup", help="owner-authenticated database backup with checksum manifest")
    bk.add_argument("--owner", default="owner")
    bk.add_argument("--dest", default=None)

    ar = sub.add_parser("archive-ticks", help="move ticks older than N days from the database to compressed "
                                              "daily files (<data_dir>/tick_archive); research still reads them")
    ar.add_argument("--older-than-days", type=int, default=None,
                    help="default: config tick_retention_days")

    rv = sub.add_parser("reset-virtual", help="owner-approved fresh start: archive then delete inventory items "
                                              "A1..A8 (docs/audit/STORAGE_AUDIT_2026-11-30.md); service must be stopped")
    rv.add_argument("--items", required=True, help="comma-separated inventory ids, e.g. A1,A2,A3")
    rv.add_argument("--approved-by", default=None, help="who approved and where (required unless --dry-run)")
    rv.add_argument("--keep-brokers", default="equiti", help="brokers whose ticks are kept (A8 removes others)")
    rv.add_argument("--service-port", type=int, default=8001, help="refuse to run while this port answers")
    rv.add_argument("--dry-run", action="store_true")

    cp = sub.add_parser("compact-db", help="SQLite: write a compact copy (VACUUM INTO), verify it, replace the "
                                           "original; service must be stopped")
    cp.add_argument("--service-port", type=int, default=8001)

    ul = sub.add_parser("unlock-strategy", help="owner only: close a strategy safety lock (asks the owner password)")
    ul.add_argument("--owner", default="Owner")
    ul.add_argument("--target", default="family:adaptive-v1")
    ul.add_argument("--reason", default="owner unlocked for demo-account trading")

    sv = sub.add_parser("serve")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8000)
    sv.add_argument("--mt5", action="store_true", help="connect to the local MT5 terminal (read-only)")
    sv.add_argument("--terminal-path", default=None)
    sv.add_argument("--symbol", default=None, help="override automatic gold symbol discovery")
    sv.add_argument("--symbols", default=None,
                    help="comma-separated instruments to analyse, e.g. XAUUSD,BTCUSD,EURUSD (default: config "
                         "`symbols`, which is gold, BTCUSD and the 7 major forex pairs)")
    sv.add_argument("--dashboard", default="dashboard/dist")

    a = ap.parse_args(argv)
    settings = load_settings(a.config)
    store = MemoryStore(settings.database_url)
    from .memory.tick_archive import TickArchive
    store.tick_archive = TickArchive(settings.archive_dir())

    if a.cmd == "archive-ticks":
        from datetime import timedelta as _td
        from .memory.tick_archive import archive_old_ticks
        days = a.older_than_days or settings.tick_retention_days
        if not days:
            raise SystemExit("pass --older-than-days or set tick_retention_days in the config")
        done = archive_old_ticks(store, store.tick_archive, datetime.now(timezone.utc) - _td(days=days))
        store.audit("cli", "ticks_archived", {"older_than_days": days, **done})
        print(json.dumps(done, indent=2))
        return

    if a.cmd == "compact-db":
        import socket
        from .memory.compact import compact
        if not settings.database_url.startswith("sqlite:///"):
            raise SystemExit("compact-db is for SQLite databases only")
        with socket.socket() as sk:
            sk.settimeout(1)
            if sk.connect_ex(("127.0.0.1", a.service_port)) == 0:
                raise SystemExit(f"the service still answers on port {a.service_port}; stop it first. Nothing changed")
        store.engine.dispose()
        rep = compact(settings.database_url.removeprefix("sqlite:///"))
        print(json.dumps({k: v for k, v in rep.items() if k != "tables"}, indent=2))
        return

    if a.cmd == "reset-virtual":
        import socket
        from pathlib import Path
        from .memory import reset as rs
        items = [i.strip().upper() for i in a.items.split(",") if i.strip()]
        p = rs.plan(store, items, keep_brokers={b.strip() for b in a.keep_brokers.split(",") if b.strip()})
        print(json.dumps({"items": {i: rs.ITEMS[i] for i in p.items}, "counts": p.counts,
                          "stale_symbols": p.stale_symbols, "foreign_brokers": p.foreign_brokers}, indent=2))
        if a.dry_run:
            return
        if not a.approved_by:
            raise SystemExit("--approved-by is required; nothing changed")
        with socket.socket() as sk:
            sk.settimeout(1)
            if sk.connect_ex(("127.0.0.1", a.service_port)) == 0:
                raise SystemExit(f"the service still answers on port {a.service_port}; stop it first. Nothing changed")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        rep = rs.execute(store, p, Path(settings.data_dir).parent / "backups" / f"pre-reset-{stamp}.jsonl.gz",
                         approved_by=a.approved_by, tick_archive=store.tick_archive)
        print(json.dumps(rep, indent=2, default=str))
        return

    if a.cmd == "unlock-strategy":
        from .strategies import investigation
        u = AuthService(settings, store).authenticate(a.owner, getpass.getpass(f"Password for {a.owner}: "))
        if u is None or u.role != "owner":
            raise SystemExit("owner login failed; nothing changed")
        r = investigation.close_investigation(store, a.target, u, a.reason)
        print(f"{a.target}: {r['status']} by {r['closed_by']} at {r['closed_at']}")
        return

    if a.cmd == "create-user":
        pw = getpass.getpass("Password (min 10 chars): ")
        AuthService(settings, store).create_user(a.username, pw, a.role, actor="cli")
        print(f"created {a.role} {a.username}")
        return 0

    if a.cmd == "import-ticks":
        rep = QualityReport()
        ticks = load_tick_file(a.path, a.format, a.tz_offset_hours, rep)
        n = store.save_ticks(a.broker, a.symbol, ticks, source="mt5_export" if a.format != "csv" else "csv")
        store.audit("cli", "import_ticks", {"path": a.path, "rows": rep.rows, "accepted": n})
        print(json.dumps({"stored": n, **{k: v for k, v in rep.__dict__.items()}}, default=str, indent=2))
        return 0

    if a.cmd == "import-spec":
        raw = json.load(open(a.path))
        swap_modes = {1: "points"}
        spec = dict(broker=a.broker, symbol=raw["symbol"], digits=raw["digits"], point=raw["point"],
                    tick_size=raw["tick_size"], tick_value=raw["tick_value"], contract_size=raw["contract_size"],
                    volume_min=raw["volume_min"], volume_max=raw["volume_max"], volume_step=raw["volume_step"],
                    stops_level_points=raw["stops_level"], freeze_level_points=raw["freeze_level"],
                    swap_long=raw["swap_long"], swap_short=raw["swap_short"],
                    swap_mode=swap_modes.get(raw["swap_mode"], "money"),
                    commission_per_lot_side=a.commission_per_lot_side,
                    currency_base=raw["currency_base"], currency_profit=raw["currency_profit"])
        store.kv_set(f"spec:{a.broker}:{raw['symbol']}", spec)
        print(f"stored spec for {a.broker}/{raw['symbol']}")
        return 0

    if a.cmd == "backfill-ticks":
        import time as _time

        from .brokers.mt5_connector import MT5ReadOnlyConnector
        from .collector import backfill_history
        conn = MT5ReadOnlyConnector(terminal_path=a.terminal_path)
        if not conn.connect():
            sys.exit("could not connect to the MT5 terminal")
        acct = conn.account()
        found = conn.discover(a.instrument.upper()) if a.instrument else conn.discover_gold()
        symbol = a.symbol or (found or [None])[0]
        if not symbol:
            sys.exit("no symbol validated from broker metadata; pass --symbol")
        # The server-time offset is measured from live ticks; when this market is closed (gold at the
        # weekend), --offset-from measures it on a symbol that is still quoting (e.g. BTCUSD.lv).
        probe = a.offset_from or symbol
        deadline = _time.monotonic() + 60
        while not conn.server_offset_known and _time.monotonic() < deadline:
            conn.latest_tick(probe)
            _time.sleep(0.25)
        if not conn.server_offset_known:
            sys.exit("server time offset unknown (market closed?); try again while quotes are moving, "
                     "or pass --offset-from <a symbol that is quoting, e.g. BTCUSD.lv>")
        now = datetime.now(timezone.utc)
        n = backfill_history(conn, store, acct.broker, symbol, now - timedelta(days=a.days))
        store.audit("cli", "backfill_ticks", {"broker": acct.broker, "symbol": symbol, "days": a.days, "stored": n,
                                              "server_offset_hours": conn.server_time_info()["offset_hours"]})
        print(json.dumps({"broker": acct.broker, "symbol": symbol, "stored": n}))
        conn.shutdown()
        return 0

    if a.cmd in ("backtest", "walkforward"):
        spec = _spec_from_store(store, a.broker, a.symbol)
        ticks = store.load_ticks(a.broker, a.symbol, _dt(a.start), _dt(a.end))
        if not ticks:
            sys.exit("no stored ticks for that broker/symbol/period")
        params = StrategyParams(**json.loads(a.params))
        if a.cmd == "backtest":
            r = run_backtest(settings, spec, ticks, params=params, store=store, data_source="stored")
            print(json.dumps({"run_id": r.run_id, "metrics": json_safe(r.metrics)}, indent=2, default=str))
        else:
            cfg = WalkForwardConfig(timedelta(days=a.train_days), timedelta(days=a.validation_days),
                                    timedelta(days=a.test_days), anchored=a.anchored)
            rep = run_walkforward(settings, spec, ticks, [params], cfg, store=store, data_source="stored")
            print(json.dumps({"label": rep.label, "verdict": rep.verdict, "oos_trades": rep.oos_trades,
                              "oos_net": rep.oos_net, "flags": rep.overfit_flags}, indent=2))
        return 0

    if a.cmd == "research":
        return _research(a, settings, store)

    if a.cmd == "regime-eval":
        return _regime_eval(a, settings, store)

    if a.cmd == "audit-trades":
        return _audit_trades(a, settings, store)

    if a.cmd == "backup":
        from .backup import BackupService
        user = AuthService(settings, store).authenticate(a.owner, getpass.getpass("Owner password: "))
        if user is None:
            sys.exit("authentication failed")
        m = BackupService(store, settings.database_url, f"{settings.data_dir}/backups").backup(user, dest_dir=a.dest)
        print(json.dumps({k: v for k, v in m.items() if k != "table_counts"}, indent=2, default=str))
        return 0

    if a.cmd == "serve":
        import uvicorn

        if a.symbols:
            settings.symbols = [x.strip().upper() for x in a.symbols.split(",") if x.strip()]

        from .runtime import build_runtime
        app, supervisor = build_runtime(settings, store, use_mt5=a.mt5, terminal_path=a.terminal_path,
                                        symbol=a.symbol, dashboard_dir=a.dashboard)
        for name in ("uvicorn.error", "uvicorn.access"):
            logging.getLogger(name).addFilter(RedactTokens())
        supervisor.start()
        try:
            uvicorn.run(app, host=a.host, port=a.port)
        finally:
            supervisor.stop()
        return 0
    return 1
