# VPS storage audit and deletion inventory — 2026-11-30

Measured on the VPS on 2026-11-30 about 02:00 UTC. **Nothing has been deleted.** Each item below needs the owner's
explicit approval (by item number) before anything is removed.

## Disk now
Drive C: 70 GB, 66 GB used, **4.8 GB free (94 %)**.

| Area | Size |
|---|---|
| `data/gold_ai.db` (app database) | 19.5 GB, of which **13.0 GB are empty pages** |
| MT5 terminal data (`%APPDATA%\MetaQuotes\Terminal`, all terminals) | 15 GB |
| Windows + WindowsApps + pagefile | ~26 GB (not touched) |
| `data/tick_archive` (compressed old ticks, used by research) | 458 MB |
| `logs/` (app logs) | 145 MB |

## Diagnostic summary saved before any deletion
- `docs/audit/audit-virtual-all-20261130T020816Z.md/.json`: every closed virtual trade broken down by symbol,
  style, entry rule, exit, regime, hour, costs, MFE/MAE and integrity checks.
- `docs/audit/ROOT_CAUSE_2026-11-30.md`: ranked failure patterns for the new adaptive cycle to avoid.
- Both are in git, so they survive the cleanup.

## Inventory

### Group A — app database records (the "fresh start"). Small in size, big in effect.
Before deleting, every row is exported to one compressed file `backups/pre-reset-2026-11-30.jsonl.gz`
(estimated 5–10 MB) and the export is read back and counted. Say if you want the export deleted too.

| # | What | Rows | Approx. size |
|---|---|---|---|
| A1 | Virtual trade history (`mem_c_virtual_trades`), all accounts | 1,586 | ~3 MB |
| A2 | Open virtual positions: 4 live (AUDUSD scalp, NZDUSD swing, USDJPY scalp, XAUUSD research) are closed at the current market price, marked `reset`; 9 stale ones on the old `.pr` symbols are closed at their last price, marked `stale_symbol` | 13 | tiny |
| A3 | Old signal/decision records (`decisions`) | 14,915 | ~10 MB |
| A4 | Old optimisation and self-healing backtest trades (`mem_a_historical_trades`) and their run records (`runs`, except the research reports already committed in docs/research) | 22,374 + 292 | ~25 MB |
| A5 | Obsolete strategy/model versions (`model_registry`: 170 "under investigation", 16 snapshots) | 186 | <1 MB |
| A6 | Learning state: self-healing history, trade-learner history, per-engine model states, virtual account equity, research-lane equity (`kv_state` keys `virtual:*`, `research:*`, `self_healing*`, `trade_learner*`, `strategy_investigations`) | ~250 keys | ~1 MB |
| A7 | Ticks of the old account's `.pr` symbols (5–12 Nov, no longer collected) — archived to `data/tick_archive` as verified gzip first, then removed from the DB | 7.6 M | ~1.1 GB |
| A8 | Exness test ticks (one hour on 5–6 Nov) | 33 k | ~5 MB |

Kept in the database: users and logins, `audit_log` (security and the 11 demo order attempts), `mem_b`/`mem_d`
(forward and real trades, both empty), news calendar history, collector cursors, symbol specs, configuration,
the current XAUUSD.sd and other `.sd` ticks (needed by research and the engines).

### Group B — reclaim the database's empty space (no data deleted)
| # | What | Recovers |
|---|---|---|
| B1 | `VACUUM` the database after Group A (service stopped for about 20–40 min, then restarted). Needs free disk about the size of the remaining data (~6 GB), so it runs after Groups C/D free space. | **~13–14 GB** |

### Group C — MT5 terminal files (logs and caches regenerate by themselves)
| # | What | Size |
|---|---|---|
| C1 | `MT5_Research` Strategy Tester logs (`Tester\logs`) | 2.4 GB |
| C2 | `MT5_1` (the app's data terminal) logs older than 7 days | ~450 MB |
| C3 | `MT5_2` logs older than 7 days | ~40 MB |
| C4 | `temp` folders of MT5_4 and MT5_5 | ~130 MB |

Not proposed (other projects or live terminals, owner decides separately): MT5_2/3/4/5 and OCL/GHR tester `bases`
history caches (~6 GB). A terminal logged into a **live (real-money) account** is running on this VPS; it is not
part of this app and will not be touched.

### Group D — app files
| # | What | Size |
|---|---|---|
| D1 | App logs in `logs/` older than 7 days | 132 MB |
| D2 | User temp files older than 24 h | ~5 MB |

## Expected result if everything is approved
About **17–18 GB** recovered (4.8 GB free → roughly 22 GB free). Exact before/after figures will be reported
after the cleanup, not estimated.

## After the cleanup (fresh virtual cycle)
Virtual balances reset to the configured start value, new validated-only strategy set, repaired agents, the 48 h
adaptive review switched on, and new results counted from the reset time only. An automatic storage manager
(retention, log rotation, 70/80/90/95 % disk alerts) keeps this from happening again.
