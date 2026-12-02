# Adaptive AI review (every 48 hours)

Code: `gold_ai/agents/adaptive_review.py`, worker `adaptive_review` in `gold_ai/runtime.py`,
API `/api/adaptive*`, dashboard page **Adaptive AI**.

## What a cycle does
1. Reads closed virtual trades (Memory C) entered since `adaptive_review:since` (set by the virtual reset).
2. Measures, overall and per strategy version / instrument / style / session (UTC) / regime / exit: net P/L after
   costs, win rate, profit factor, expectancy in R with a 90 % bootstrap interval, drawdown in R, average win and
   loss, consecutive losses, costs. The last 48 h are reported separately.
3. Verdict per strategy version:
   - `insufficient_data` — fewer than 30 trades: nothing changes, data collection continues;
   - `healthy` — not clearly losing;
   - `underperforming` — the whole 90 % interval of the expectancy is below zero, or PF < 0.8;
   - `critical` — 8 losses in a row or a 15 R drawdown: the version is locked at once in the safety-lock register
     (no signals, no demo orders) until the owner lifts it on the Risk page.
4. Failure patterns: any group of ≥ 10 trades losing ≥ 0.3 R on average.
5. Underperforming versions get a self-healing cycle (bounded parameter candidates → backtest on recent ticks →
   walk-forward → registered as `validated` only if better than the incumbent). Nothing is promoted automatically.
6. Champion–challenger: challengers are the research lanes; the scoreboard shows each lane's evidence and whether
   it is eligible. Promotion needs the owner; a champion is demoted automatically when its forward results turn
   negative (`strategy_selector.check_demotion`, run after every lane trade).

## Guarding against over-fitting to two days
Verdicts use every trade since the reset, not just the last 48 h. Candidates are validated out of sample
(walk-forward). Below 30 trades nothing changes. Repeated optimisation on the research holdout is not done.

## Controls
Run adaptive review, Pause, Resume (owner/admin, audited). Each cycle is kept in `kv_state["adaptive_review:history"]`
(last 100) and summarised in the audit log.
