# Root-cause analysis of the losing virtual trades — 2026-11-30

Source: the live VPS database (`data/gold_ai.db`, table `mem_c_virtual_trades`), read on 2026-11-30 at about
02:00 UTC. Every figure below is computed from stored rows only. The full machine report is
`audit-virtual-all-20261130T020816Z.md` / `.json` in this folder, produced by
`python -m gold_ai --config config.local.json audit-trades --domain virtual` (reproducible).

## 1. Is "70–80 % of virtual trades lose" true?

Partly. Over all 1,586 closed virtual trades (22 Oct → 30 Nov 2026):

| Measure | Value |
|---|---|
| Closed trades | 1,586 (611 won, 975 lost) |
| Losing share | **61.5 %** (win rate 38.5 %) |
| Net result | −5,606.74 USD virtual, PF 0.67 |
| Expectancy | −0.31 R per trade (90 % CI −0.36 to −0.26) |
| Break-even win rate at the realised payoff | 54.8 % |

The 70–80 % figure is accurate for specific slices, which are probably what was visible on the dashboard:

| Slice | Trades | Losing share |
|---|---|---|
| Trades whose round-trip costs were ≥ 0.3 R of the stop | 455 | **80.7 %** |
| `trend_pullback` research lane | 34 | 76.5 % |
| NZDUSD (old .pr account) | 37 | 78.4 % |
| Research lanes overall | 86 | 68.6 % |
| Trades with costs < 0.15 R | 724 | 48.6 % |

So the claim is not reproduced as an overall figure, but the system is clearly losing, and the worst slices do
reach 70–80 %.

## 2. Root causes (ranked by measured impact)

### RC1. Almost every trade was an "exploration" trade that the model itself rejected
1,569 of 1,586 trades (98.9 %) carry the `[EXPLORATION]` flag. The decision agent
(`gold_ai/agents/decision.py`) takes a trade when the model is mature, confident and has positive expected value,
**or** at random with the exploration rate when it is not. Because the model never became mature/confident, nearly
everything that traded was a random draw from setups the model had said NO to. 898 trades (57 %) had a
**negative** expected value after costs at the moment they were opened.
Only 17 trades were model-approved (net +10.11, PF 1.04: too few to mean anything).

**Effect:** the virtual record measures the candidate rules, not an AI decision. The "adaptive AI" was never in
control of the trades it is being judged on.

### RC2. Trading costs consumed about a quarter of the risk on every trade
Average round-trip cost was 0.262 R (spread 1,703 + modelled slippage 2,546 USD over the period). On forex pairs
with M1/M5-sized stops it was 0.42–0.50 R (AUDUSD, NZDUSD, USDCAD). Before costs the entries were roughly
break-even (−0.05 R); after costs they lost 0.31 R. Trades with costs ≥ 0.3 R lost 80.7 % of the time; trades with
costs < 0.15 R were near break-even (avg +0.09 R).
A cost-to-risk filter (`max_cost_to_risk_pct`) was added on 25 Nov; after that the average cost fell to 0.10–0.20 R,
which is why the last week looks less bad.

### RC3. The entry rules have no proven edge
Eight research rounds on 4+ months of real Equiti XAUUSD ticks (docs/research/README.md) found **no** setup with a
positive out-of-sample expectancy whose confidence interval excludes zero. The best lead (failed breakout, R:R 2,
M5 trigger, 8 h hold) is still inconclusive (+0.26 R on 15 holdout trades, CI −0.31..+0.89). The incumbent
"rejection near support/resistance" and "momentum continuation" rules, which made 1,500 of the trades, were
rejected in research (−0.31 R and ~0 R). Live, they lost −0.29 to −0.35 R each.

### RC4. Exits lose more than planned and give back most of the open profit
- Stop-loss exits averaged **−1.21 R** (planned −1 R): costs and slippage are paid on top of the stop.
- Winners reached +1.37 R on average but realised only +0.87 R: the trailing stop gives back ~0.5 R.
- Only 11 of 836 losers ever reached +1 R, so tighter profit-taking would not rescue them.

### RC5. The news context agent never worked
`TradeContextAgent._news` calls `self.news.events()` but `NewsAgent.events` is a property (a list), so every call
raised `TypeError` and was swallowed. All 534 trades since the trade-context recorder was added on 7 Nov have
`"_news: TypeError"` and no news features. (The separate news **blackout** in the risk engine does work: the
calendar file loads 207 events.) Fixed in this branch.

### RC6. Stale virtual positions on symbols that no longer receive prices
Nine virtual positions on the old `.pr` symbols (account 1281361) opened on 11 Nov are still "open" in `kv_state`
because those symbols stopped receiving ticks when the service moved to account 417770. They can never close.
They are not counted in results, but they are wrong state and must be resolved before the reset.

### RC7. Demo mirroring has never filled an order
All 11 demo orders sent since 28 Nov were rejected by the broker with retcode 10026, "AutoTrading disabled by
server" (account 417770). Before that, 50 were refused by the app because the strategy was under investigation.
No demo or real trade has ever been executed. This is an account setting on Equiti's side (external dependency).

### RC8. Smaller issues
- Re-entries: 137 trades opened within 60 s of an exit and 83 within 5 min of a loss on the same symbol. The
  spacing/cooldown rules are per engine, while scalp, swing and research engines run in parallel on one symbol.
- BUY trades lost twice as much as SELL (−0.37 R vs −0.26 R) during a period when gold and BTC fell; this is
  market drift, not a code fault, but it shows the rules do not adapt direction to regime.
- 2 trades had their initial stop on the wrong side of the entry (integrity check). To investigate.
- The rule regime labels ("trending") predict direction no better than chance (regime benchmark, 7 Nov); the
  HMM regime agent predicts volatility but not direction, and is still research-only.

## 3. What was checked and found correct
- P/L arithmetic: money per price unit per lot is consistent for every symbol (USD-base pairs vary with the
  exchange rate, as expected). Pip sign and money sign agree on 1,585 of 1,586 trades.
- Fills: decisions on tick t fill on tick t+1 at bid/ask with spread and modelled slippage (simulator).
- No look-ahead found in the live engines; the regime HMM is fitted on older bars and filtered forward.
- The risk engine's news blackout, spread and volatility filters are applied to every trade, exploration included.

## 4. Corrections (status)

| # | Correction | Status |
|---|---|---|
| RC5 | News context reads `NewsAgent.events` correctly | Done in this branch, tested |
| — | Audit tool crashed (float overflow) on 1,500+ trades | Done, tested |
| RC1 | Exploration may not open trades with negative EV after costs or costs above the limit; exploration becomes a separate, clearly labelled lane | Next |
| RC2 | Cost-to-risk gate on every entry (exploration included), per-instrument minimum stop in spread multiples | Next |
| RC8 | Cross-engine symbol cooldown and spacing | Next |
| RC6 | Close stale positions at their last known price, marked `stale_symbol` | Needs the reset approval |
| RC3 | Only research-validated setups trade by default; others run as challengers in virtual | Champion–challenger work |
| RC4 | Exit review in the 48 h adaptive cycle (trailing distance, break-even) with walk-forward validation | 48 h review work |
| RC7 | Owner/broker: enable algo trading on the Equiti demo account | External, owner action |

No claim of improved profitability is made. Improvements must be shown by new forward virtual results.
