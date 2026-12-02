# Test results

## 2026-12-02 (session 9, cloud container)
- `python -m pytest -q`: 351 passed, 1 skipped, 2 failed in tests/test_runtime.py (`test_virtual_engine_warms_up_from_stored_ticks`
  fails the same way with and without this change in this container; `test_runtime_with_fake_mt5` passes when the
  file is run alone). New: tests/test_performance_guard.py (9): guard benches a losing strategy only with enough
  trades since the reset, caches/invalidates, model-approved entries pass; no doubled same-direction exposure across
  engines; order comments ≤ 24 plain characters.

## 2026-11-30 (session 8, VPS)
- `python -m pytest -q`: 344 passed, 1 skipped (after updating one test that rebuilds the strategy-version hash by
  hand). New: reset-virtual (4), storage manager (4), adaptive review (5), exploration guard + symbol guard (6),
  API adaptive/storage endpoints (1), real NewsAgent in trade context, binomial tail at 1,586 trades.
- Dashboard: `npx tsc --noEmit` clean; `vite build` to a temp folder succeeds (live dist not rebuilt yet).

## 2026-11-24 (session 7)
- `python -m pytest -q`: 306 passed, 1 skipped (3 new: pinned MT5 account at startup, refuse to start on another account, collector jumps a long history gap).
- After tick archive: 309 passed, 1 skipped (3 new in tests/test_tick_archive.py).

## 2026-11-07 — session 6e (cloud container, empty-slice confirmation)
- `python -m pytest -q` → 296 passed, 1 skipped, 1 failed: `test_virtual_engine_warms_up_from_stored_ticks`
  (timing-dependent; tests/test_runtime.py also fails 2 tests on unchanged main in this container). New test: a
  terminal whose first answer for a range is empty does not lose ticks.

## 2026-11-06 — session 6d (cloud container, collector second rounding)
- `python -m pytest -q` → **296 passed, 1 skipped**. New test: a fractional-second tick right before a market break,
  with a connector that floors the start to whole seconds like MT5; it fails without the fix.

## 2026-11-06 — session 6c (cloud container, write contention)
- `python -m pytest -q` → 294 passed, 1 skipped, 1 failed: `test_virtual_engine_warms_up_from_stored_ticks` is
  timing-dependent and also fails intermittently on main without this change (1 of 2 runs); it passed 2 of 2 runs
  with the change. New tests: collector catch-up slices, empty slice, batched tick saves.

## 2026-11-06 — session 6b (cloud container, MT5 account guard)
- `python -m pytest -q` → **292 passed, 1 skipped** (account mismatch stops reads and is reported, log back in with the
  saved password after a relaunch, feed status names the account). Dashboard `tsc --noEmit` and build pass.

## 2026-11-05 — session 6 (cloud container, MT5 reconnect)
- `python -m pytest -q` → **288 passed, 1 skipped** (adds tests/test_regime_agent.py and tests/test_mt5_reconnect.py: reconnect on IPC errors with the
  original terminal path, backoff while the terminal is down, no reconnect on other errors, one traceback per outage,
  `/api/feed/status`). Dashboard `tsc --noEmit` and build pass. Not yet run against the real terminal.

## 2026-10-27 — session 5d (cloud container, AI agents leaderboard)
- `python -m pytest -q` → **271 passed, 1 skipped** (adds tests/test_leaderboard.py). Dashboard `tsc --noEmit` and
  build pass.

## 2026-10-27 — session 4d (cloud container)
- `python -m pytest -q` → **267 passed, 1 skipped** (adds tests/test_strategy_selector.py).

## 2026-10-27 — session 5c (cloud container, stay signed in)
- `python -m pytest -q` → **263 passed, 1 skipped** (+ remembered 30-day token, refresh keeps the lifetime,
  bad and device tokens cannot refresh). Dashboard `tsc --noEmit` and build pass.
- Headless browser: signed in without "keep me signed in", closed the page, reopened → sign-in screen; with it
  checked → still signed in.
- After rebasing on main: **264 passed, 1 skipped**. Android 1.5.1 (versionCode 8) built and signed with the same key
  (no longer restores saved WebView pages; clears the HTTP cache once after an app update). Not run on a phone.

## 2026-10-27 — session 5b (cloud container, app pages stuck loading)
- Reproduced: with trade counts slowed to 0.75 s each (stand-in for the busy 10 GB VPS database) and two live
  websocket clients open, a dashboard script took **56 s** to download. After moving the websocket's database
  read to a worker thread: **0.01 s**.
- `python -m pytest -q` → **262 passed, 1 skipped** (+ websocket reads off the event loop, index.html no-cache;
  both fail on the old code). Dashboard `tsc --noEmit` and build pass. Android 1.5.0 built and signed (same key).

## 2026-10-27 — session 5 (cloud container, profit alerts)
- `python -m pytest -q` → **261 passed, 1 skipped** (adds tests/test_profit_alerts.py: only profitable closes from
  Memories C and D, newest first, real vs virtual labels, `since` filter, session and device-token endpoints).
- Dashboard `npx tsc --noEmit` and `npm run build` pass; bell, panel and pop-up checked in a headless browser at
  desktop and phone width against a seeded local database (test trades only).
- Android sources compile with javac against android-all 13 (stub R class). APK 1.5.0 not built here: the
  signing key is not in the container.

## 2026-10-26 — session 4c (cloud container)
- `python -m pytest -q` → **258 passed, 1 skipped** (adds tests/test_research_lanes.py: labelled simulated lane trades,
  restart, read-only source, runtime starts 3 gold lanes).

## 2026-10-26 — session 4b (cloud container)
- `python -m pytest -q` → **255 passed, 1 skipped** (adds intraday-scale research test and the momentum-off
  virtual engine test).

## 2026-10-26 — session 4 (cloud container)
- `python -m pytest -q` → **253 passed, 1 skipped** (adds tests/test_investigation_audit.py: investigation
  flags, promotion/rollback/execution/signal blocks, model snapshot, initial stop and MFE/MAE on trades,
  realized-payoff EV, audit headline vs dashboard arithmetic, integrity checks, binomial test, CLI, and the
  random-walk exit profile of the incumbent exits: ~50% wins of ~1R).

## 2026-10-25 — session 3b
- First real-data research (VPS, Equiti XAUUSD.sd, 3,285,567 ticks, 2026-10-18 → 2026-10-23): every setup
  insufficient_data (0–11 test trades of 30 required). Report and interpretation: docs/research/.
- Cloud container: `python -m pytest -q` → **241 passed, 1 skipped** (adds streamed-research equivalence and
  tick-order tests); then **242 passed, 1 skipped** with research variants (cost gate, M5 trigger).

## 2026-10-25 — session 3 (cloud container, Python 3.13)
- `python -m pytest -q` → **239 passed, 1 skipped** (adds tests/test_risk_v2.py: 21 rule tests incl. Dubai
  18:00-19:00 = 14:00-15:00 UTC; tests/test_research.py: 21 tests for indicators, setups, rule agent
  simulation-only, no look-ahead (results on a prefix identical to the full run), lane independence, verdicts,
  Memory A only, feature evaluation never reading the test split, EV after costs, CLI report; one execution test
  for the start-up observation window).
- Research harness speed on synthetic ticks: 30,000 ticks × 28 lanes (7 setups × 3 R:R + 7 baselines) in 3.3 s.
- Synthetic runs only; they say nothing about real markets and no real-data research result exists yet.

## 2026-10-24 — session 2g (cloud container)
- `python -m pytest -q` → **194 passed, 1 skipped** (adds tests/test_styles.py: scalp version ids unchanged,
  swing hourly features, swing backtest holds longer, broker-bar seeding with server-time conversion, separate
  memory and API style filter, promotion applied to the matching engine only and kept after restart, signal
  style text, 12 concurrent signals all kept).
- Dashboard `tsc --noEmit` and build OK. Android 1.4.0 source not compiled here (no signing key).
- Smoke run with FakeMT5 and synthetic ticks (labeled synthetic, not stored): all 27 dashboard GET endpoints
  and /ws/live return 200; no order calls. Says nothing about real markets.
- VPS logs read (read-only): one websocket "send after close" crash (fixed); no other errors since 2026-10-23
  17:24 UTC restart.

## 2026-10-23 — session 2f (cloud container)
- `python -m pytest -q` → **183 passed, 1 skipped** (adds tests/test_instruments.py: symbol matching, pip→point
  limits, news by currency, crypto swap, signal text, one engine per instrument with FakeMT5, per-symbol offset).
- Dashboard `tsc --noEmit` and build OK. Android 1.3.0 source not compiled here (no android.jar/signing key in
  the container); build it on the VPS.
- Synthetic smoke check (scaled synthetic ticks, labeled synthetic, not stored): EURUSD/USDJPY/BTCUSD specs are not
  blocked by the new spread limits. Says nothing about real markets. Not yet run against Equiti's real symbols.


## 2026-10-23 — session 2e (cloud container)
- `python -m pytest -q` → **173 passed, 1 skipped**. Dashboard `tsc --noEmit` and build OK.
- Results, Home and Autopilot checked in Chromium at 390×844 and 1440×900 against the local preview server
  (synthetic placeholder values, layout check only). Android 1.2.1 (versionCode 4) built with the same key.

## 2026-10-23 — session 2d (cloud container)
- `python -m pytest -q` → **173 passed, 1 skipped**.
- Dashboard `tsc --noEmit` and build OK. Results, Learn and landing pages checked in Chromium at 390×844 and
  1440×900 against a local preview server with synthetic placeholder values (layout check only).
- Android 1.2.0 (versionCode 3): built and signed with the same key. Not yet run on a device.


## 2026-10-22 — session 2c (cloud container)
- `python -m pytest -q` → **172 passed, 1 skipped** (adds tests/test_technical.py: RSI reference value from
  Wilder's example, insufficient-bar handling, trend direction, endpoint 503/422).
- Dashboard `tsc --noEmit` and build OK. New screens checked in Chromium at 390×844 and 1440×900 against a local
  preview server fed with synthetic placeholder values (layout check only; nothing from it is recorded anywhere).
- Android 1.1.0 (versionCode 2): built, aligned, `apksigner verify` OK, same signer certificate as 1.0.0.
  Not yet run on a device.

## 2026-10-22 — session 2b (cloud container, Linux, Python 3.13)
- `python -m pytest -q` → **165 passed, 1 skipped** (new: device-token scope/revocation, signal action JSON body,
  static file containment).
- Dashboard: `npx tsc --noEmit` and `npm run build` OK; pages split into chunks (entry + React ~83 kB gzip, charts
  108 kB gzip loaded with the first chart page). Checked in Chromium at 1440×900 and 390×844 against a local
  server with an empty database (no live engine, so the price ticker was hidden and Overview showed the 503 reason).
- Android: `android/build.sh` built `gold-ai.apk` (versionCode 1, minSdk 24, targetSdk 34) against the Robolectric
  Android 13 jar; `zipalign -c` OK; `apksigner verify` OK (v2 + v3). Not installed on a device or emulator (none
  available in the container).

## 2026-10-22 — session 2 (owner's Windows VPS: Windows Server 2022, Python 3.12.10)
- `deploy\windows\install.ps1` (after fixing its Python launcher pin) → `python -m pytest -q` **155 passed, 1 skipped**,
  matching session 1. After the server-time fix and its 4 new tests: **159 passed, 1 skipped**.
- MT5 terminals found: `C:\Program Files\MT5_1` (build 6241, running, logged in to **MetaQuotes-Demo**, demo account,
  hedging) and `C:\Program Files\MT5_2` (build 6244, not logged in). No Exness / Equiti / MultiBank login yet.
- Read-only connector on MetaQuotes-Demo: connect OK, account detected as `demo`, broker `generic`; gold discovery
  validated `XAUUSD` (base XAU, profit USD, contract 100, 2 digits, FOK/IOC, market execution, swap -12.6/-4.6 points,
  commission not reported by symbol info). Real demo quotes read (e.g. bid 4076.99 / ask 4077.36 at 13:29:55 UTC).
- **Defect found and fixed:** MT5 stamps ticks in broker server time (MetaQuotes-Demo = UTC+3). Before the fix the
  latest tick was labelled 3 h in the future and the collector's range queries returned ticks 3 h old. After the fix
  the measured offset is UTC+3.0 h, the latest tick's age is ~0.1 s, and a 2-minute range returns 2 minutes of ticks.
- `GoldAIBridge.mq5` compiled with MetaEditor (build 6241): **0 errors, 1 warning** (version string format, MQL5 Market
  only). Not attached to a chart yet; the Python collector does not need it.
- Service (`start.ps1`, read-only `--mt5`, real and demo execution disabled) running against MT5_1: tick collector
  stored 37,252 real XAUUSD demo ticks in its first ~2 minutes (1 h backfill + live). The live virtual engine started
  and is warming up (needs 20 M5 bars ≈ 100 min of live ticks before its first decision). No virtual trade yet.
- **Equiti demo (MT5_2, EquitiSecurities-Demo, demo/hedging), added 13:57 UTC:** broker identified as `equiti`.
  Discovery chose `XAUUSD.sd` (tradeable); plain `XAUUSD` exists but has trading disabled. Spec: 2 digits, contract
  100, tick value 1.0, IOC only, market execution, swap -11.41/+6.427 points, commission not reported by symbol info
  (check the account type's commission). Server offset measured UTC+3.0 h; latest tick age ~0 s (bid 4057.76 /
  ask 4058.03 at 13:57:08 UTC). Second read-only service on port 8001 stored 63,528 Equiti ticks in its first
  minute (1 h backfill + live). Virtual engine warming up; no decision or trade yet.
- **Later in session 2 (Equiti only, owner decision):** Node.js 22.20.0 installed; dashboard `npm ci`, `tsc --noEmit`
  and `npm run build` OK (697 kB JS bundle) and served at http://127.0.0.1:8001. Runtime workers now run under the
  Supervisor and the virtual engine warms up from stored ticks: tests **160 passed, 1 skipped**. After restart the
  engine replayed 82,305 stored Equiti ticks (12:57–14:10 UTC); that is under the 100 minutes needed, so it was not
  ready yet. Still no decision or virtual trade at that point.
- Service moved to the logon scheduled task `GoldAI-Equiti` (MT5_2, port 8001; restart every minute on failure);
  `/api/health` OK and the owner signed in to the dashboard. Scheduled self-healing and log token redaction added:
  tests **162 passed, 1 skipped**. Found that uvicorn logged the dashboard session token in WebSocket URLs; now
  redacted, and the two existing log files were scrubbed.
- **First research on real Equiti ticks (1,973,343 ticks copied read-only from the terminal, 2026-10-18 21:00 to
  2026-10-22 15:00 UTC, about 3.5 trading days; backtests use Equiti's live spec, commission 0 as reported):**
  - Backtest, default params (exploration 0): **0 trades** — a fresh model waits without evidence. 614 s.
  - Backtest, `exploration_rate=0.2`: 10 trades, 2 wins / 8 losses, net **-271.90 USD** on 10,000 (-2.7%),
    profit factor 0.25, expectancy -27.19 USD/trade, max drawdown 2.72%, spread 20.45 + slippage 15.35 USD.
    Exits: 7 stop loss, 1 trailing, 1 take profit, 1 expiry. 610 s. Run `backtest-e42ff115cdff`.
  - Walk-forward (train 1 d / validation 6 h / test 6 h, exploration 0.2): verdict **insufficient_data**, 0 OOS trades.
  - Interpretation: there is no evidence of an edge yet; the sample is far too small to judge. Not a performance claim.
- Live virtual (Equiti): first trade BUY 0.03 @ 4058.25 at 14:40 UTC closed on time expiry at 15:40 UTC,
  net -18.18 USD (exploration trade, estimated fill).
- Economic calendar: GoldAICalendar.mq5 compiled (0 errors, 0 warnings), attached in MT5_1 via start config;
  exported 346 events; service loaded 170 events in its 7-day window. Tests **164 passed, 1 skipped**.
- **PR #1 and #2 deployed on the VPS (18:08 UTC):** tests 172 passed / 1 skipped, dashboard built, new UI served at
  the Tailscale address. Found: the new Analysis page had no H1/H4/D1 history because warm-up replayed only 3 h.
  Warm-up now replays up to 7 days in 6 h chunks inside the engine worker (API stays up): on the VPS it replayed
  2,275,498 Equiti ticks (Oct 18 22:00 – Oct 22 18:16 UTC) in about 3 minutes, ~450 MB RAM for Python.
  Tests **173 passed, 1 skipped**.
- **PR #6 (BTCUSD + 7 forex majors) deployed 2026-10-23 17:20 UTC:** tests 183 passed / 1 skipped, dashboard built,
  task re-registered with `-Symbol XAUUSD.sd`. Equiti mapping: XAUUSD.sd, BTCUSD.lv, EURUSD.sd, GBPUSD.sd, USDCHF.sd,
  USDJPY.sd, AUDUSD.sd, NZDUSD.sd, USDCAD.sd — none skipped. First start hit 6 `database is locked` errors while
  nine collectors back-filled at once; SQLite busy timeout raised from 5 s to 30 s, after which a restart showed
  0 errors and all nine symbols storing ticks.
- **PR #7 (scalp + swing styles) deployed 2026-10-24 03:12 UTC (weekend; only BTCUSD trading):** tests 194 passed,
  dashboard built, 9 symbols × 2 styles = 18 engines, no tracebacks. Found: at a weekend start the broker's
  server-time offset is unknown until a quote moves, so the first engines to warm up (BTCUSD swing and scalp/swing
  of several forex pairs) got no broker bars and stayed not ready. Seeding is now retried from `poll_once` once
  the shared connector knows the offset. After restart: 18 of 18 engines seeded broker bars; a read-only check
  of BTCUSD.lv showed scalp and swing both ready (H1 499 bars, H4 498, D1 499). Tests **195 passed, 1 skipped**.
- **System Health "critical" fixed (2026-10-24):** every `agent:worker:*` check was critical because the
  Supervisor beats `worker:<name>` only when it starts a worker; the health agent now skips those when a
  supervisor reports the workers directly. CPU and memory were "warn" because psutil was missing on Windows
  (no `/proc`, no `getloadavg`); psutil added to requirements. Measured with 18 engines: CPU ~7-10%, RAM ~52%.
  Tests **196 passed, 1 skipped**. BTCUSD keeps evaluating on weekend quotes (~13 ticks/min); its virtual
  history is 18 trades (17 before styles, 1 scalp at 04:06 UTC), net +39.18 USD. No signals yet: real signals
  need 50 (scalp) / 30 (swing) closed trades per direction first.
- **Virtual results and owner-requested strategy update (2026-10-25):** Memory C holds 168 closed virtual
  trades, all learning (exploration) trades, net **-533.99 USD** across engines (each engine starts at 10,000).
  BTCUSD scalp 93 trades, 44.1% wins, -179.05, PF 0.71; BTCUSD swing 6 trades, -211.34; XAUUSD scalp 47 trades,
  51.1% wins, -91.17, PF 0.90; forex pairs 2-4 trades each (Friday only). Daily self-healing ran 39 times, all
  "insufficient trades". A forced cycle (owner request) on 5 days of real ticks: BTCUSD scalp flagged
  expectancy and win-rate drops; 4 candidate settings tested, none beat the current backtest (current: 73 trades,
  PF 0.64, -260.56) and walk-forward was insufficient_data for all; XAUUSD scalp: 4 candidates, none beat the
  current backtest (15 trades, PF 0.45, -214.26), walk-forward insufficient_data. **No version registered or
  promoted.** No edge shown yet.


## 2026-10-22 — session 1 (Linux cloud container, Python 3.13, Node 22)
- `python -m pytest -q` → **155 passed, 1 skipped** (skip = PostgreSQL test without `GOLDAI_TEST_PG_URL`).
- With `GOLDAI_TEST_PG_URL=postgresql+psycopg://...` against a local PostgreSQL 16 → **156 passed**.
- Dashboard: `npm install` (0 vulnerabilities after upgrading react-router-dom/vite), `npx tsc --noEmit` OK,
  `npm run build` OK (single 697 kB JS bundle, 203 kB gzipped).
- Browser smoke test (headless Chromium, API + FakeMT5 live feed, all 24 routes at 1280px and 375px):
  no console/page errors, no HTTP ≥400, no horizontal scroll. It found two defects, both fixed and re-verified:
  WebSocket handshake failed because uvicorn lacked a WebSocket library (now `uvicorn[standard]`), and the
  System Health page crashed rendering an object (backend payload adapted to the dashboard contract).

| File | Tests |
|---|---|
| test_api.py | 8 |
| test_backup.py | 5 |
| test_costs_and_simulator.py | 8 |
| test_engines.py | 11 |
| test_execution.py | 21 |
| test_health.py | 6 |
| test_ingest_collector.py | 4 |
| test_institutional.py | 8 |
| test_market.py | 5 |
| test_maturity.py | 7 |
| test_memory_and_auth.py | 9 |
| test_news.py | 24 |
| test_notifications.py | 13 |
| test_postgres.py | 1 |
| test_risk.py | 7 |
| test_runtime.py | 4 |
| test_self_healing.py | 11 |
| test_symbols_and_connector.py | 11 |

## Not tested (cannot be, in this environment)
- Real MT5 terminals (Windows only) and the Exness/Equiti/MultiBank servers — only FakeMT5.
- MQL5 EA compilation (done in session 2 on the VPS).
- Real Telegram/WhatsApp/push delivery — HTTP mocked.
- Windows PowerShell scripts — not executed in session 1 (install.ps1 and start.ps1 run on the VPS in session 2).

## Performance results
See session 2 above for the first runs on real Equiti ticks (no edge shown; sample too small). Session 1 runs used synthetic data only.
walk-forward or virtual result exists yet, and none is claimed.
- 2026-11-25 demo mirror + cost filter: 315 passed, 1 skipped (tests/test_demo_mirror.py new).
