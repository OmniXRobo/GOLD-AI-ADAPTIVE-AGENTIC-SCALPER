# Project status — 2026-11-30 (session 8, master audit / repair spec)

## Session 9 (virtual results after the reset, 2026-12-02, branch claude/project-thread-11y0gz)
- Owner: results improved after the reset but asked for more. Audit of the 86 virtual trades since the reset
  (docs/audit/VIRTUAL_AUDIT_2026-12-02.md): net +16.58 virtual, −0.08 R/trade. Scalp engine (S/R rejection) −497.32,
  −0.40 R on 43 trades; swing +128.91; research setups +384.98. Two failed-breakout lanes opened identical trades;
  demo copies of research trades refused for an over-long order comment.
- Fixed: performance guard benches a strategy's exploration entries once its own results are clearly negative
  (≥ 30 trades); no doubled same-direction exposure per symbol across engines and research lanes; short order
  comments. Real-money trading stays disabled; demo AutoTrading at Equiti is still off (retcode 10026).

## Session 8 (master audit and repair spec, 2026-11-30, branch claude/project-thread-yiqmx6)
- Owner sent a large audit/repair/upgrade spec and reported "70–80 % of virtual trades lose".
- Verified on the VPS database: 1,586 closed virtual trades, **61.5 % lost**, net −5,606.74 (virtual), −0.31 R per
  trade (90 % CI −0.36..−0.26). 80.7 % lost where costs were ≥ 0.3 R. Report: docs/audit/ROOT_CAUSE_2026-11-30.md
  and audit-virtual-all-20261130T020816Z.md. Causes: 98.9 % exploration trades of model-rejected candidates (57 %
  negative EV at entry); costs 0.26 R/trade; no setup with a proven edge; stop-outs −1.21 R; trade-context news
  agent raised TypeError on every call since 7 Nov (fixed); 9 stale virtual positions on old `.pr` symbols;
  Equiti demo rejects all orders (retcode 10026, AutoTrading disabled by server).
- Storage: C: 94 % (4.8 GB free); gold_ai.db 19.5 GB of which 13 GB are free pages. Deletion inventory
  docs/audit/STORAGE_AUDIT_2026-11-30.md posted; **nothing deleted, waiting for owner approval by item**.
- Built (tested, not yet deployed): `reset-virtual` CLI (archive → verify → delete approved items, digest kept);
  storage manager (70/80/90/95 % levels, retention, `/api/storage`; auto-delete off until approved); exploration
  guard (no exploration once a direction's model is mature, none above 0.15 R costs); 48 h adaptive review with
  verdicts, auto-lock on critical breach, self-healing requests, failure patterns, challenger scoreboard
  (`/api/adaptive*`, dashboard page "Adaptive AI"); audit tool overflow fix; symbol-level entry spacing and loss pause shared by the scalp and swing engines.
- Not done yet (queued in TASK_QUEUE.json): exit study, agent weighting, per-agent status
  page, stocks, demo AutoTrading (owner/broker). Real-money execution stays disabled.
- Deploy needs: `git pull`, `cd dashboard && npm ci && npm run build`, restart GoldAI-Equiti. Not yet done because
  the cleanup (service stop + VACUUM) should happen in the same maintenance window.


## Session 7 (service moved to Equiti demo 417770 on MT5_1, 2026-11-24)
- Owner reported the app "not working". Cause: the service (task GoldAI-Equiti, MT5_2) had read no market data
  since 2026-11-11, when MT5_2 was switched to EquitiBrokerageSC-Demo 1288619 and later closed; the service kept
  waiting for its startup account 1281361 (216k failed reads per symbol, visible as `account_mismatch`).
- Owner asked to use EquitiSecurities-Demo 417770 (demo, hedging), logged in on MT5_1 since 2026-11-24 15:19 UTC.
  New settings `mt5_login` / `mt5_server` pin the account explicitly: at startup the service logs the terminal back
  into it (saved password, read-only) or refuses to start, instead of pinning whatever account it finds.
  config.local.json now has 417770 / EquitiSecurities-Demo; the task runs `start.ps1 -TerminalPath MT5_1 -Port 8001`
  without `--symbol` (previous task exported locally to deploy/windows/GoldAI-Equiti.backup-20261124.xml, not committed).
- On 417770 plain `XAUUSD` is trade-disabled (symbol trade_mode 0); discovery picks `XAUUSD.sd` and the `.sd`
  forex symbols. Tick history on this account starts 2026-11-20 01:00 server time.
- Collector: a confirmed empty slice now jumps to the broker's next tick (`copy_ticks_from`, one tick) instead of
  confirming every 15-minute slice of a long gap (the Nov 4 cursor would have taken ~6 h to reach Nov 20).
- MT5_1 also runs a third-party EA (Gold_EMA_Cross_EA_v1.04) with Algo Trading on; it is not part of this app.
  GoldAIBridge is not needed for the live service (it reads MT5 through the Python API); it is only a tick exporter.
- Real-money execution stays disabled. Demo execution ON since 2026-11-25 (owner request) on Equiti demo 417770:
  XAUUSD + BTCUSD virtual entries mirrored at 0.01 lot (docs/COST_FILTER.md). New risk rule max_cost_to_risk_pct.
- Disk (owner-approved cleanup, drive C had ~0-2 GB free): deleted MT5 Strategy Tester caches/logs (~3 GB);
  dropped ix_ticks_broker and ix_ticks_symbol (covered by ix_ticks_broker_symbol_time; ~3.5 GB of pages freed
  inside gold_ai.db for reuse). New tick retention: `tick_retention_days` (VPS config: 30) moves older ticks to
  `<data_dir>/tick_archive/<broker>/<symbol>/<day>.csv.gz` (written, read back and verified before the rows are
  deleted); `MemoryStore.load_ticks`/`tick_range`/`first_tick_time` read the archive transparently. Daily
  `tick_retention` worker in the live service, plus `archive-ticks` CLI. The SQLite file does not shrink (VACUUM
  needs free space about the size of the remaining DB); freed pages are reused, so it stops growing.
- Phone app: "not working" was Tailscale off on the phone (VPS side answered); fixed by the owner.

## Session 6e (empty-slice skip needs confirmation, 2026-11-07)
- Friday's check against MT5's own history: EURUSD/USDJPY/AUDUSD.pr had no ticks in MT5 after 15:38 UTC (feed, not
  the app), but GBPUSD.pr was missing ~5k ticks in hour 15 and ~8k in hour 16 versus MT5. The catch-up skipped an
  empty slice on the first empty answer, which loses ticks for good when the terminal is still downloading history.
  The collector now skips a slice only after MT5 answers empty twice at least 10 s apart, and logs every skip
  (`TickCollector.skipped`). The missing GBPUSD ticks are not backfilled yet.

## Session 6d (gold collector stuck at the daily break, 2026-11-06)
- After PR #26 was deployed, 8 of 9 symbols caught up within 15 min, but XAUUSD.pr stayed at 12:05 with its cursor
  pinned at 2026-11-05 21:58:59.984 (last tick before the daily break). MT5's copy_ticks_range takes whole seconds,
  so a start of :59.985 returned the :59.984 tick again, the cursor was reset to it and the slice never reached the
  empty break. The same rounding stored the ticks earlier in the cursor's second twice on every poll, for every
  symbol. Fix: the collector drops returned ticks that are not newer than its cursor. Existing duplicate rows are
  left in place (not deleted); counting them on the VPS is a follow-up.

## Session 6c (prices blocked by database locks, 2026-11-06)
- After MT5_2 was back on Equiti and the service restarted, live ticks were still mostly not saved ("database is
  locked"). Cause: after the 14 h gap each collector copied all missing hours from MT5 and inserted them through the
  ORM in a single transaction; with the service busy replaying history, one such write held SQLite's single write
  lock for minutes, the other writers (collectors, decisions, closed practice trades) timed out and retried the
  same huge batch. The 3.4 GB write-ahead log also never shrank.
- Fixed: ticks are bulk-inserted and committed every 5,000 rows; a collector that is behind catches up 15 minutes of
  broker history per step; a maintenance worker checkpoints the WAL every 10 minutes and tries to shrink it hourly.

## Session 6b (live data stopped again, 2026-11-06)
- MT5_2 closed at about 19:31 UTC on 5 Nov. The reconnect relaunched it at 20:28, and it logged into its last saved
  account (Exness demo 474869353) instead of Equiti 1281361, so every XAUUSD.pr read failed ("Terminal: Not found")
  with no clear warning. The start script had also hung (`Start-Process -Wait` waits for the MT5 child process).
- Fixed: the connector remembers the account it started on, reads no data while the terminal is on another
  account, tries to log back in with the terminal's saved password, re-selects symbols when it is back, and the
  app banner names the wrong account. start.ps1 waits for the Python process only. 292 tests pass.
- Owner action: log MT5_2 into Equiti 1281361 with "Save password". MT5_2 also runs an EA (OMNIX_OCL) that placed
  orders on 1281361 on 5 Nov; GOLD AI itself sends none.

## Session 6 (app "not working", 2026-11-05)
- Cause: on 2026-11-04 at 14:43 UTC the link between the service and the Equiti MT5 terminal broke
  (`IPC send failed`, usually the terminal closing, hanging or restarting for an update). The service kept running and
  answering the app, but no market data arrived for every instrument: no new ticks after 14:19 UTC, frozen prices,
  no new signals or virtual trades. It never tried to reconnect, and wrote a 111 MB log of identical tracebacks.
- Fixed: the MT5 connector reconnects by itself (shutdown + initialize with the same terminal path; retries back off
  from 5 s to 5 min while the terminal is down). The collector logs one traceback per outage, then one line every
  5 minutes, and logs when collection resumes. New `GET /api/feed/status`; the dashboard and app show a red
  "LIVE MARKET DATA STOPPED" banner while the feed is down (a closed market does not trigger it). 288 tests pass.
  Needs `git pull`, a dashboard rebuild and a service restart on the VPS; no new APK.
- Next queue task started, T-REGIME-AGENT: regime agent with uncertainty (Gaussian HMM + change-point detection,
  "NO TRADE: regime uncertain") and an out-of-sample benchmark against the rule labels (`regime-eval`). Research
  only; tested on synthetic data. It joins the live engines only if it beats the rule labels on real ticks.
- Seen on the VPS: database 16.6 GB plus a 3.4 GB write-ahead log, and "database is locked" on tick inserts at start-up.

**Real-money execution: DISABLED. Demo execution: DISABLED.** No order has been sent to any broker.
No strategy has shown an edge after costs (168 virtual trades, net -533.99 USD; all exploration trades).

## Session 5d (AI agents leaderboard, 2026-10-27)
- New "AI Agents" page: one row per AI agent and strategy version (adaptive scalp/swing agents, research lanes),
  with its total trades, won/lost, win rate, net P/L, profit factor, drawdown and average R from recorded closed
  trades only. Needs a dashboard rebuild and restart on the VPS.

## Session 5c (stay signed in, 2026-10-27)
- The Android app stays signed in after it is closed until Sign out: 30-day session token kept in the WebView's
  localStorage, renewed on every start (`POST /api/auth/refresh`). Browsers get a "Keep me signed in" box.
  Needs a dashboard rebuild on the VPS.
- Android 1.5.1: pages failed in 1.5.0 because the WebView restored saved pages and cached files from an older
  dashboard build (old page scripts → 404). The app now always loads the dashboard fresh and clears its HTTP cache
  once after each app update.

## Session 5b (app pages stuck loading, 2026-10-27)
- Cause: the live-status websocket read the database on the server's event loop every 2 s per open screen; with
  the large, busy VPS database each read stalled every page, script and API call. Fixed by reading in a worker
  thread. Also: index.html is never cached, polling no longer piles up, GETs time out after 30 s, and a page that
  fails to load shows Retry. Needs `git pull`, `npm run build` and a service restart on the VPS.

## Session 5 (profit alerts, 2026-10-27)
- Owner asked for an in-app notification when a trade closes in profit. Dashboard: a bell in the header with an
  unread count, the last profitable closes, and a pop-up for each new one. Android 1.5.0 source: a separate
  "Trades closed in profit" notification. Each alert says VIRTUAL (estimated fills) or REAL (broker fill) and
  marks exploration trades. Read-only; nothing is executed. 261 tests pass. APK still to be built with the key.

## Session 4 (root-cause audit of the losing virtual strategy, 2026-10-26)
- Owner reported 34 virtual trades, 32.4% win rate, −991 pips, PF ~0.50 (not yet reproduced from the DB).
  Code audit of 24 items in docs/ROOT_CAUSE_AUDIT.md. Main finding: every virtual trade so far was an
  exploration trade of two hard-coded candidate rules (immature model, exploration 0.2), which had no
  research evidence. The exit design gives ~50% wins of ~1R on a random walk, so a 32% win rate points to
  entries worse than random, not costs (~0.05R) or exits.
- The adaptive strategy family (`family:adaptive-v1`, all `strat-`/`heal-` versions) is under investigation:
  promotion, rollback, MT5 execution (demo included) and signals are blocked; virtual trading continues;
  only the owner can close it. Models are backed up in the registry at engine start.
- Fixed: EV uses realized win/loss size per direction; trades store initial stop and MFE/MAE; `/api/trades`
  reports exploration apart; new read-only `audit-trades` CLI. 253 tests pass.

## Session 3b (first real-data research, 2026-10-25)
- Stage 1 deployed on the VPS (239 tests pass). `research` ran on 3,285,567 real Equiti XAUUSD.sd ticks
  (2026-10-18 → 2026-10-23, ~5 trading days). Report committed as-is in docs/research/ with an interpretation.
- Result: every setup `insufficient_data` (0–11 test trades, 30 needed); no champion, nothing promoted. The most
  common rejection was round-trip costs above 0.25R of the stop; only spread/ATR and Bollinger bandwidth
  percentile carried stable information. The +0.91R of the incumbent S/R rejection on 11 test trades flipped
  sign from validation (−0.44R) and is not evidence.
- Research now streams ticks from the database in 6-hour chunks, so weeks of history can be evaluated.
  Next: backfill weeks of ticks on the VPS, then test cost-aware variants (volatility-to-spread filter, M5/M15 stops).

## Session 3 (agentic XAUUSD redesign, cloud container)
- Owner asked for a genuine evidence-driven agentic gold scalper. Design written: docs/AGENTIC_REDESIGN.md
  (gap analysis of what exists, architecture and agent roles, data sources with licensing/latency/indicative
  costs, database design, research and validation plan, risk-engine spec R1-R23, degraded operation, six stages
  with acceptance criteria). Live risk settings stay illustrative until the owner gives account size and risk
  tolerance.
- Stage 1 built and tested on synthetic data only: indicator library (EMA, ADX/DI, Bollinger %B/bandwidth,
  tick-volume VWAP and profile, swings, liquidity sweeps); strategy library (trend pullback, breakout, failed
  breakout, range mean reversion, liquidity sweep, the two incumbent candidates, random baseline); research
  harness (`python -m gold_ai research`) with chronological train/validation/test, the same fills/costs/risk
  as the engines, matched random-entry baselines, bootstrap intervals and conservative verdicts, results in
  Memory A (`kind=research`); feature evaluation (out-of-sample information, redundancy pruning).
- Decision agent: expected value is now computed after round-trip costs; WAIT reasons start with "NO TRADE".
- Risk engine v2 (applies to every engine, including the live virtual engines after deploy): weekly loss limit,
  3-loss cooldown, no re-entry for 5 min after a loss, 20 trades/day and 2 min spacing, abnormal volatility and
  spread filters, latency and margin checks, EV-after-cost gate, start-up observation window for demo/real,
  duplicate prevention, reconciliation after reconnect, stop may only tighten, manual overrides recorded but never
  applied, owner sessions in Dubai time, rule-set version on every verdict. Fixed: daily limits now roll over on
  the first tick of a new day (before, a daily block lasted until some trade closed).
- Not done yet: real-data research run (needs the VPS), Stages 2-6. No live behaviour was enabled.
## Session 2g (scalping and swing signals)
- Each instrument now runs two virtual engines: **scalping** (M1/M5/M15, SL 1.5× M5 ATR, TP 1.5R, held ≤ 1 h)
  and **swing** (M15/H1/H4, SL 1.5× H1 ATR, TP 2R, held ≤ 3 days). Separate virtual accounts, models, trade
  history (Memory C `context.style`), signals and self-healing. Shown in Signals, Results, Autopilot and app
  alerts (Android 1.4.0 source). See docs/TRADE_STYLES.md.
- Engines seed higher-timeframe bars from the broker at warm-up, so new symbols have H1/H4/D1 history at once.
- Fixed: an owner-promoted version was never loaded into the live engine (now applied and persisted, scoped to
  its symbol and style); live-status websocket crashed when the phone disconnected; concurrent signals could
  overwrite each other; dashboard reads moved the model's tick-acceleration input; empty Domain column on Signals.
- No swing results exist yet. Signals and virtual only; nothing is executed.

## Session 2f (BTCUSD and major forex pairs)
- Owner asked for BTCUSD and major currency pair signals. The live service now runs one collector, live virtual
  engine and learning memory per instrument: XAUUSD, BTCUSD, EURUSD, GBPUSD, USDJPY, USDCHF, AUDUSD, USDCAD,
  NZDUSD (whichever the broker offers). Per-instrument pip size, spread/slippage limits, trading hours, news
  currencies and swap rules (docs/INSTRUMENTS.md); contract values still come from broker metadata.
- Dashboard: market chips on Home (live price), Signals, Results (pips per instrument) and Analysis; `/api/instruments`.
  Android 1.3.0 source (alert prices with the right decimals); APK still to be built on the VPS with the signing key.
- Signals and virtual trades only; nothing is executed. No results exist yet for the new instruments.

## Session 2e (more reference-app screens)
- Results: period chips (today, yesterday, 7 days, month, all), gain/loss pips banner, stat tiles, green/red trade
  cards with exit reason and time held. Home: next medium/high impact calendar event with countdown. Autopilot:
  trading performance summary of the virtual account. Fixed a CSS clash that underlined green numbers. App 1.2.1.

## Session 2d (ideas from a reference gold-signal site)
- New dashboard pages: Results (win rate, pips won/lost, today / 7 days / month, trade history, virtual or real
  account), Learn (how it works, lot size and risk calculator, money management, FAQ), and a public landing page
  shown before sign-in. All figures come from the app's own recorded trades; no performance claims anywhere.
- Not built, waiting for the owner: paid packages, copy trading/rewards, multi-asset signals, profit lock,
  community links (TASK_QUEUE.json, NEXT_ACTIONS.md). Android app 1.2.0.

## Session 2c (simplified UI)
- New default look (cream and gold) with Home, Autopilot, Analysis, Practice; older pages under Advanced.
- Android app 1.1.0 built (same key as 1.0.0, installs as an update). Strategy ideas from the reference app are
  written up in docs/STRATEGY_IDEAS.md; engine changes wait for the owner.

## Session 2b (dashboard UI and Android app)
- Dashboard redesigned (dark gold theme, icons, live price from real ticks only, mobile layout) and code-split.
- Android app in `android/` (dashboard + read-only signal alerts). APK built and signature-verified; **not yet tested
  on a phone**. Phone access needs Tailscale on the VPS and phone (docs/ANDROID_APP.md).
- Fixed the signal Approve/Reject endpoint (was always rejected with 422). Tests 165 passed / 1 skipped.
- After merging, the VPS needs `git pull` and `npm run build` in `dashboard/` to serve the new UI.

## Session 2 (VPS)
- Installed on the VPS at `C:\Users\Administrator\Desktop\GOLD-AI-ADAPTIVE-AGENTIC-SCALPER` (Python 3.12.10, venv).
  Tests 159 passed / 1 skipped.
- **Owner decision (14:03 UTC): focus on Equiti only for now.** One read-only service runs: port 8001 on **Equiti demo**
  (MT5_2, XAUUSD.sd). The MetaQuotes-Demo service (port 8000) was stopped; its collected ticks stay in the DB:
  real XAUUSD demo ticks are being collected; the live virtual engine is warming up. See TEST_RESULTS.md.
- Fixed: broker server time → UTC conversion in the MT5 connector (ticks were 3 h off); Windows install/start scripts.
- Added: Supervisor-run workers (crash restart with backoff), virtual-engine warm-up from stored ticks, dashboard
  built and served by the service (Node 22 on the VPS). register-task.ps1 takes -Port. Auto-start task **GoldAI-Equiti** registered (owner OK) and running the service.
- Added: daily scheduled self-healing check on Equiti virtual trades; session tokens redacted from logs.
- MQL5 bridge compiled (0 errors).
- Still needed from the owner: Exness and MultiBank demo logins, tick exports, and an owner account
  (`create-user owner` asks for a password, so the owner runs it). See BLOCKERS.md.


## State
- Code for every component in the master plan exists with automated tests: 159 passed / 1 skipped
  (156/156 with PostgreSQL). See TEST_RESULTS.md.
- Verified only against simulated/fake brokers (FakeMT5) and synthetic data. Nothing has been verified on
  Exness, Equiti or MultiBank yet — that requires the owner's Windows VPS (BLOCKERS.md).
- Execution adapter exists and is tested with a fake MT5 module; it is intentionally not wired into the service.

## Where the code lives
- GitHub: https://github.com/OmniXRobo/GOLD-AI-ADAPTIVE-AGENTIC-SCALPER (branch `main`, public).
- Backup copy: git bundle in the project files folder `gold-ai-scalper/gold-ai-scalper.bundle`.

## Next task
First `todo` in TASK_QUEUE.json by priority: **T-STAGE1-REAL-RESEARCH** (VPS), then Stage 2. Owner-blocked tasks with priority 1:
T-VERIFY-BROKERS and T-REAL-DATA-RESEARCH.
