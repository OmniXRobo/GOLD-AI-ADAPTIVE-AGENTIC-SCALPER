# Trade audit: virtual

Filters: none. Closed trades: 1586.

Period: 2026-10-22T14:40:08.488000+00:00 to 2026-11-30T02:07:35.141000+00:00

## Headline (dashboard arithmetic)

- Trades 1586: 611 wins / 975 losses, win rate 38.5%
- Pips: +46,014 / -61,331, net -15,317; PF (pips) 0.75
- Average win 75.3 pips, average loss 62.9 pips
- Money: net -5,606.74, PF (money) 0.67
- Trades whose pip sign and money sign differ: 1

## Outcomes in R

- Expectancy -0.31R, 90% CI (-0.36, -0.26)
- Average win 0.87R, average loss -1.05R
- Break-even win rate at this payoff 54.8%; observed 38.5%; P(win rate this low | break-even) = 0.000

### Exploration vs model-approved

| Group | Trades | Win rate | Net pips | Net money | Avg R | PF |
|---|---|---|---|---|---|---|
| exploration | 1569 | 38.5% | -15,375 | -5,616.86 | -0.32 | 0.67 |
| model-approved | 17 | 41.2% | 58 | 10.11 | -0.13 | 1.04 |

### Entry rule

| Group | Trades | Win rate | Net pips | Net money | Avg R | PF |
|---|---|---|---|---|---|---|
| rejection_support | 583 | 38.6% | -1,386 | -2,182.81 | -0.35 | 0.65 |
| rejection_resistance | 566 | 39.6% | -1,134 | -1,328.16 | -0.31 | 0.71 |
| momentum_continuation | 351 | 38.5% | -9,854 | -1,232.09 | -0.29 | 0.68 |
| rule:trend_pullback | 34 | 23.5% | -1,607 | -735.65 | -0.46 | 0.34 |
| rule:failed_breakout | 29 | 34.5% | -1,336 | -260.40 | -0.20 | 0.70 |
| rule:breakout | 23 | 39.1% | -1 | 132.36 | 0.10 | 1.27 |

### Symbol

| Group | Trades | Win rate | Net pips | Net money | Avg R | PF |
|---|---|---|---|---|---|---|
| BTCUSD.lv | 289 | 43.9% | -5,844 | -696.53 | -0.17 | 0.79 |
| XAUUSD.sd | 285 | 43.9% | -4,111 | -1,441.50 | -0.11 | 0.78 |
| USDJPY.sd | 133 | 40.6% | -318 | -211.75 | -0.33 | 0.65 |
| AUDUSD.sd | 128 | 34.4% | -577 | -584.42 | -0.45 | 0.32 |
| NZDUSD.sd | 105 | 33.3% | -181 | -185.20 | -0.39 | 0.52 |
| USDCHF.sd | 99 | 40.4% | -145 | -175.39 | -0.22 | 0.70 |
| GBPUSD.sd | 81 | 35.8% | -305 | -306.08 | -0.38 | 0.41 |
| EURUSD.sd | 81 | 33.3% | -209 | -209.35 | -0.36 | 0.47 |
| USDCAD.sd | 71 | 33.8% | -306 | -219.81 | -0.44 | 0.40 |
| XAUUSD.pr | 71 | 33.8% | -2,436 | -752.38 | -0.27 | 0.63 |
| AUDUSD.pr | 43 | 37.2% | -179 | -180.93 | -0.61 | 0.31 |
| USDJPY.pr | 43 | 37.2% | -169 | -108.89 | -0.32 | 0.38 |
| NZDUSD.pr | 37 | 21.6% | -136 | -136.56 | -1.01 | 0.35 |
| USDCHF.pr | 35 | 34.3% | -118 | -148.39 | -0.54 | 0.33 |
| GBPUSD.pr | 34 | 32.4% | -69 | -70.19 | -0.44 | 0.64 |
| EURUSD.pr | 26 | 30.8% | -91 | -90.57 | -0.51 | 0.35 |
| USDCAD.pr | 25 | 44.0% | -123 | -88.80 | -0.72 | 0.41 |

### Style

| Group | Trades | Win rate | Net pips | Net money | Avg R | PF |
|---|---|---|---|---|---|---|
| scalp | 1323 | 38.9% | -8,916 | -3,553.25 | -0.32 | 0.69 |
| swing | 177 | 39.5% | -3,458 | -1,189.81 | -0.31 | 0.62 |
| research | 86 | 31.4% | -2,943 | -863.69 | -0.23 | 0.65 |

### Side

| Group | Trades | Win rate | Net pips | Net money | Avg R | PF |
|---|---|---|---|---|---|---|
| SELL | 794 | 40.7% | -5,105 | -1,548.40 | -0.26 | 0.79 |
| BUY | 792 | 36.4% | -10,213 | -4,058.34 | -0.37 | 0.59 |

### Exit reason

| Group | Trades | Win rate | Net pips | Net money | Avg R | PF |
|---|---|---|---|---|---|---|
| stop_loss | 788 | 0.0% | -58,081 | -15,942.62 | -1.21 | 0.00 |
| expiry | 339 | 45.4% | 1,074 | 81.39 | 0.00 | 1.07 |
| take_profit | 264 | 100.0% | 35,127 | 8,693.46 | 1.49 | n/a |
| trailing_stop | 195 | 99.0% | 6,563 | 1,561.03 | 0.34 | 1,041.69 |

### Regime at entry

| Group | Trades | Win rate | Net pips | Net money | Avg R | PF |
|---|---|---|---|---|---|---|
| ranging | 1065 | 37.7% | -14,784 | -4,391.85 | -0.32 | 0.64 |
| trending_down | 269 | 43.1% | -1,055 | -452.42 | -0.25 | 0.83 |
| trending_up | 244 | 37.3% | 273 | -694.70 | -0.36 | 0.68 |
| quiet | 5 | 0.0% | -71 | -63.74 | -1.11 | 0.00 |
| volatile | 3 | 66.7% | 320 | -4.04 | 0.32 | 0.91 |

### Entry hour (Dubai)

| Group | Trades | Win rate | Net pips | Net money | Avg R | PF |
|---|---|---|---|---|---|---|
| 18 | 117 | 46.2% | 2,055 | -32.62 | -0.11 | 0.97 |
| 17 | 105 | 41.9% | -1,246 | -397.80 | -0.25 | 0.63 |
| 11 | 99 | 34.3% | -1,243 | -282.47 | -0.39 | 0.70 |
| 12 | 93 | 46.2% | -124 | -200.26 | -0.12 | 0.73 |
| 10 | 88 | 36.4% | -330 | -188.31 | -0.45 | 0.75 |
| 05 | 81 | 37.0% | -1,177 | -413.33 | -0.27 | 0.64 |
| 13 | 80 | 30.0% | -1,917 | -295.67 | -0.40 | 0.58 |
| 19 | 76 | 30.3% | -846 | -391.55 | -0.36 | 0.49 |
| 23 | 74 | 36.5% | 583 | -228.84 | -0.29 | 0.65 |
| 04 | 73 | 52.1% | -377 | -156.50 | -0.04 | 0.84 |
| 20 | 71 | 40.8% | -110 | -805.65 | -0.52 | 0.37 |
| 15 | 70 | 38.6% | -896 | -265.94 | -0.37 | 0.60 |
| 16 | 69 | 31.9% | -656 | -182.23 | -0.42 | 0.73 |
| 00 | 65 | 26.2% | -2,287 | -565.38 | -1.23 | 0.35 |
| 22 | 62 | 48.4% | 438 | -38.44 | -0.05 | 0.92 |
| 21 | 56 | 35.7% | -2,615 | -321.74 | -0.29 | 0.55 |
| 03 | 52 | 38.5% | -826 | -162.54 | -0.26 | 0.76 |
| 06 | 51 | 21.6% | -2,743 | -415.93 | -0.47 | 0.42 |
| 09 | 51 | 37.3% | -1,371 | -442.58 | -0.39 | 0.41 |
| 14 | 45 | 31.1% | -497 | -88.96 | -0.38 | 0.77 |
| 07 | 36 | 38.9% | 1,690 | 18.04 | -0.07 | 1.05 |
| 08 | 29 | 62.1% | -352 | 186.05 | 0.21 | 1.71 |
| 02 | 26 | 50.0% | 49 | 120.23 | 0.04 | 1.51 |
| 01 | 17 | 47.1% | -520 | -54.32 | -0.18 | 0.65 |

### Strategy version

| Group | Trades | Win rate | Net pips | Net money | Avg R | PF |
|---|---|---|---|---|---|---|
| strat-56b6c2896e | 541 | 39.2% | -1,401 | -1,665.63 | -0.37 | 0.65 |
| strat-1c937ed400 | 446 | 38.8% | -2,723 | -1,130.01 | -0.27 | 0.67 |
| strat-f85f55f98f | 336 | 38.4% | -4,792 | -757.61 | -0.31 | 0.76 |
| strat-20c412defc | 86 | 40.7% | 1,788 | -381.38 | -0.35 | 0.74 |
| strat-a290cf732c | 59 | 40.7% | 11 | -350.86 | -0.27 | 0.59 |
| rule-trend_pullback-acf3f57d | 34 | 23.5% | -1,607 | -735.65 | -0.46 | 0.34 |
| strat-0c5bd67174 | 32 | 34.4% | -5,257 | -457.58 | -0.28 | 0.40 |
| rule-breakout-8d54bf35 | 23 | 39.1% | -1 | 132.36 | 0.10 | 1.27 |
| rule-failed_breakout-0f3a97a6 | 15 | 26.7% | -1,119 | -221.83 | -0.33 | 0.54 |
| rule-failed_breakout-6959798e | 14 | 42.9% | -217 | -38.57 | -0.07 | 0.90 |

## Exits

- stop_loss: 788 trades, avg -1.21R, median hold 1,174 s, net -58,081 pips
- take_profit: 264 trades, avg 1.49R, median hold 1,771 s, net 35,127 pips
- trailing_stop: 195 trades, avg 0.34R, median hold 2,305 s, net 6,563 pips
- expiry: 339 trades, avg 0.00R, median hold 3,601 s, net 1,074 pips
- Stop-loss exits lost 1.21x the planned risk on average
- MFE/MAE: {'recorded_trades': 1360, 'losers_that_reached_+0.5R': 160, 'losers_that_reached_+1R': 11, 'avg_winner_mfe_r': 1.3680587873196086, 'avg_winner_realized_r': 0.8664661306392365, 'avg_mae_r': -0.7983834837475017}

## Costs

- Spread 1,703.48, slippage 2,546.24, commission 0.00, swap -37.07; average cost 0.262R per trade
- Median stop distance 15.1 pips (some stops are the final (trailed) stop; the initial stop was not stored)

## Spacing

- Median gap after an exit 2,054 s; re-entries within 60 s: 137; within 5 min of a loss: 83

## Integrity

- Clean: False; issues: {'initial_stop_wrong_side': ['a581ad2ea1a4431199f65067073e19be', 'ab8d117195cb40ffa95df982910d640d'], 'inconsistent_money_per_price': ['USDCAD.sd', 'USDCHF.sd', 'USDJPY.sd'], 'overlapping_positions': [['538ccbe13f5949fdbfa66443d00c72de', '3d3a238d6b3d48ce957a6f97b8719a27'], ['d53e486cc88644a2aa557219695b2abf', 'b73ec723e2ca475c89ca792c97387d5c'], ['89172136edef47d3aa28b7dc7f18cd98', '9cec09bedf9948c3b167726651b17d41'], ['9cec09bedf9948c3b167726651b17d41', 'b013ddfc69ac40839937e6f20783d5f7'], ['b013ddfc69ac40839937e6f20783d5f7', '15a370ef26bd4a9183d5d15822fea821'], ['9d4d5f51ebaf4d98915e00dd86b55e50', 'c3bb4ec671ea4478951f770c65b5a740'], ['48cb10f5e5c2409485c6850f4bab092b', 'e9b028651d694c9e856f67b9d21f769b'], ['6111018bf1714f638dedd999edf05f7c', '75ff1ef2add34dd1b40bb78e33049775'], ['75ff1ef2add34dd1b40bb78e33049775', '6f76f439529340fbbba7141e44f6952a'], ['c5be39e9c20d4b12a550d1a3f534c7d8', 'a77fa18362af4aefaf45008f9292f83b'], ['a77fa18362af4aefaf45008f9292f83b', '496c3f4684fc41b0bf74e4fd8678dd5d'], ['fc8c394e17f0489baaa105874481f0ab', '9f874d8ae1944782a892a95764db746c'], ['050f322622bf4cdca990c3f54daf2a9f', 'ebb4075da01e466dbaa4d7bd5df2cb96'], ['257e9ac9b6c143f09b0b474231c99b9b', 'eed58c18d9494e178fdb0974e1d4fb2d'], ['be634e92dd1b4e85a5bbc1f47261a31b', '18e3c60b989e49fb9a439e7af48e6d04'], ['070d5a0ed3cf4e18b3dcd95d19186c97', '26f40085c87041f3a86a8d16ea1ea805'], ['26f40085c87041f3a86a8d16ea1ea805', '9e1101164f1d448c83b6dca6334f949c'], ['d2f8e99a38114187a87d4097730d8ef7', '4eeb6f6028b5494d9a0ea328ff70ac14'], ['b38887740d83443593b5f4537733da0a', '294633677821466cbc5cc207b1068bb3'], ['294633677821466cbc5cc207b1068bb3', '9c9918905d5b45c4bcab0ed8092a7d63'], ['67907b99464a4e108183726fe3e40b1f', '73ba282986c04f7aaf6b10c1ea64b4b0'], ['aebe5ade22804f589fbfa38c24c127fa', '2f0791ba3a624180b922673a9a732427'], ['d6e0ee2920cb45c083dad3128b6068b4', '8bf0d1a33e694010b87c4c87d8673b41']]}
- Implied money per price unit per lot: {'XAUUSD.sd': {'min': 99.99999999999999, 'max': 100.00000000000001}, 'USDCAD.sd': {'min': 69928.11389891192, 'max': 71533.82834742551}, 'AUDUSD.sd': {'min': 99999.99999999997, 'max': 100000.0}, 'GBPUSD.sd': {'min': 99999.99999999999, 'max': 100000.0}, 'USDCHF.sd': {'min': 119554.30156377028, 'max': 122010.73694485116}, 'USDJPY.sd': {'min': 626.6017507252915, 'max': 637.5274136787883}, 'EURUSD.sd': {'min': 99999.99999999999, 'max': 100000.0}, 'NZDUSD.sd': {'min': 99999.99999999999, 'max': 100000.0}, 'BTCUSD.lv': {'min': 0.9999999999999999, 'max': 1.0000000000000002}, 'AUDUSD.pr': {'min': 99999.99999999999, 'max': 100000.0}, 'NZDUSD.pr': {'min': 99999.99999999999, 'max': 100000.0}, 'USDJPY.pr': {'min': 632.167195579887, 'max': 633.0917033332279}, 'USDCAD.pr': {'min': 70873.73136020862, 'max': 71498.53785490087}, 'XAUUSD.pr': {'min': 99.99999999999999, 'max': 100.00000000000001}, 'GBPUSD.pr': {'min': 99999.99999999999, 'max': 100000.0}, 'EURUSD.pr': {'min': 99999.99999999999, 'max': 100000.0}, 'USDCHF.pr': {'min': 121991.38740804896, 'max': 122749.08858801721}}

