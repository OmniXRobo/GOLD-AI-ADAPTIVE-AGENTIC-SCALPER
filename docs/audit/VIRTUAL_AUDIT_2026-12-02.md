# Virtual results after the reset — audit of 2026-12-02

Source: `mem_c_virtual_trades` on the VPS, read-only, every trade entered since the 2026-11-30 reset
(86 trades, 2026-11-30 10:27 → 2026-12-02 01:17 UTC, all closed). Report produced by
`python -m gold_ai --config config.local.json audit-trades --domain virtual --since 2026-11-30T10:00:00+00:00`
(`data/audit/audit-virtual-all-20261202T014444Z.md` on the VPS). Every figure is from stored rows. These are
simulated live-virtual fills, not broker fills.

## Headline

| | Trades | Win rate | Avg R | Net (virtual money) | PF (money) |
|---|---|---|---|---|---|
| All | 86 | 41.9 % | −0.08 (90 % CI −0.29..+0.14) | +16.58 | 1.01 |
| Scalp engine (`strat-56b6c2896e`, S/R rejection) | 43 | 34.9 % | **−0.40** (CI −0.64..−0.16) | **−497.32** | 0.48 |
| Swing engine (`strat-20c412defc`) | 21 | 47.6 % | +0.09 | +128.91 | 1.67 |
| Research setups (breakout, trend pullback, failed breakout) | 22 | 50.0 % | +0.39 | +384.98 | 1.82 |

The pip totals on the Results page (+405 yesterday, +347 today) are positive because pips are not risk-weighted:
the scalp losses are many small-pip gold/BTC stops, while the research and swing winners are large-pip moves.
In money and in R the period is close to break-even, and the scalp engine is the whole loss.

## Mistakes found

1. **The scalp engine kept trading a rule its own results showed was losing.** All 43 scalps were exploration
   trades (the model is still immature, so it cannot approve or reject yet). Its estimated expected value did not
   separate winners from losers (EV > 0: 19 trades, −310.75; EV ≤ 0: 24 trades, −186.57). Gold scalp stops were
   hit within 1–5 minutes and losers barely went in favour first (12 of 50 losers overall reached +0.5 R,
   1 reached +1 R), so the entries, not the stop distance, are the problem. Scalp lost on gold (22 trades, −0.39 R)
   and BTC (20 trades, −0.39 R) alike. The 48 h adaptive review only reports this after the fact.
2. **Doubled exposure.** The two failed-breakout research lanes (R:R 1.5 and R:R 2) opened the identical gold trade
   at the same second three times (01:45, 02:15, 18:30 on 1 Dec), and 10 pairs of same-symbol positions overlapped,
   because research lanes did not share the symbol guard the scalp and swing engines use.
3. **Demo copies of research trades never reached the broker.** `order_check` refused the order comment
   `goldai rule-failed_breakout-ff8da1ca` (cut to 31 characters) with `(-2, 'Invalid "comment" argument')`;
   the 23-character `goldai strat-…` comment passes. (Scalp copies are refused separately by the broker,
   retcode 10026 "AutoTrading disabled by server" on demo 417770: an account setting at Equiti.)

## Fixes (this change)

- `gold_ai/agents/performance_guard.py`: a strategy version with ≥ 30 closed virtual trades since the reset whose
  90 % expectancy interval is wholly below zero, or whose PF is below 0.8, stops taking exploration entries
  (all engines and research lanes). Model-approved entries still pass, and the verdict lifts by itself when the
  evidence no longer shows a loss. With today's numbers this benches the scalp rule at once; swing and the
  research lanes are not affected. Visible as `performance_guard` in each engine's status. Setting:
  `performance_guard_enabled` (default true).
- `SymbolGuard.claim/sync`: no engine or research lane may open a position on a symbol in the direction another
  one already holds (or is about to fill). Research lanes join the guard for this check only; their measurement
  spacing rules are unchanged.
- `order_comment`: short ASCII comments (≤ 24 characters, `rule-<setup>-<hash>` → `goldai r-<hash>`); demo
  close comments are capped at 24 characters too.

## What this does and does not show

Replaying the guard and the exposure rule over the same 86 trades (in-sample, so optimistic) would have stopped
scalp after its 30th trade (1 Dec 11:36 UTC) and dropped the 3 duplicates: 70 trades, 43 % won, +149.78 instead of
+16.58. That is not evidence of a future edge. Only new forward virtual trades can show whether results improve.
No setup has yet passed the research promotion criteria; real-money trading stays disabled.
