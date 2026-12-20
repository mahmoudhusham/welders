# Backtest report: costs, thresholds, regimes, final result (Sprints 2 and 3)

Owner: Kur. **Drafted by Mahmoud's side with Claude Code; Kur to check, change
and confirm.** Educational only, no live trading.

## Short answer

1. The final signals never trade: 3,015 HOLDs, return 0 on 2023-2026.
2. That is the right answer for this model. On 2020-2022 we tried 84 settings;
   none earned a return clearly above zero, and the average lost 2.6%.
3. Recommendation: **keep 0.55 / 0.45 and the ADX regime filter.** No setting is
   better by more than luck.

Rebuild: `python -m src.backtest.analysis thresholds` (2020-2022),
`python -m src.backtest.analysis final` (test period) and
`python -m src.regime.compare`.

## Costs (assumptions, not measured)

The paid data has no bid/ask, so we use fixed spreads: EURUSD 1.0 pip, GBPUSD
1.5, USDJPY 1.0. Half is paid on each position change, so a round trip costs
one full spread. **Not included:** overnight financing (swap), slippage, and
wider spreads around news. A real account would probably do worse.

## Thresholds (2020-2022 only)

Grid: 7 threshold pairs x 3 regime filters (none, ADX, clustering) x volatility
filter on/off x 2 data sources = 84. Full table: `threshold_analysis.csv`.

| ADX + volatility filter | Yahoo trades | Yahoo return | Paid trades | Paid return |
|---|---|---|---|---|
| 0.505 / 0.495 | 107 | +1.8% | 15 | -2.0% |
| 0.52 / 0.48 | 37 | -1.0% | 11 | -1.9% |
| 0.55 / 0.45 | 13 | -3.2% | 3 | -0.8% |

- Best of all 84: +4.6% over three years (Yahoo, 0.505, ADX, no volatility
  filter). Its 95% interval is -1.0% to +3.4% per year, so it includes zero,
  and the same setting on paid data lost 2.9%.
- Intervals come from a block bootstrap: redraw the daily results in blocks of
  20 days, 2,000 times. With very few trades they are too narrow, so do not
  trust them for settings with under about 30 trades.
- Picking the best of 84 would be choosing luck. So we keep the agreed
  starting rule and say openly that it is a convention, not an optimum.

## Regime detectors (up to 2022 only)

Full table: `regime_comparison.csv`. `follow_5d` = how often the next five days
continue the direction of the last 20 days.

| Paid data, 2005-2019 | Days TRENDING | Average run | Follow in TRENDING | Follow in RANGING |
|---|---|---|---|---|
| v0 ADX rule | 38% | 28 days | 49.2% | 48.8% |
| v2 clustering | 38% | 10 days | 48.9% | 49.0% |

Both are coin flips (noise band about 3 points). The two agree on 69% of days.
Clustering changes its label three times as often, which means more trades and
more cost. **Recommendation: keep ADX, do not adopt v2.** Both describe how the
market looked; neither says the trend will go on.

## Final backtest (test period, 2023-01-02 to 2026-11-16, paid data)

The signals file exactly as exported, after costs, equal weight in 3 pairs:

| Strategy | Return | Sharpe | Max drawdown | Trades |
|---|---|---|---|---|
| Final signals | 0.0% | - | 0.0% | 0 |
| Buy and hold | +12.4% | 0.79 | -4.7% | 3 |
| Random signals (one seed) | -5.3% | -0.33 | -11.1% | 1,348 |

Buy and hold "won" mainly because USDJPY rose 22%. That is one market move, not
a skill, and swap is not counted. We did not try other thresholds on this
period: it is used once.

## Robustness

All checks on the final signals are 0, because nothing is traded. To learn
something, the same checks also ran on 2020-2022 at loose thresholds
(0.505 / 0.495). These are NOT results of the final system.

| Check | Yahoo 2020-2022 | Paid 2020-2022 |
|---|---|---|
| Base | +1.8% (107 trades) | -2.0% (15 trades) |
| Double costs | +1.5% | -2.0% |
| 2020 / 2021 / 2022 | +0.1% / no trades / +1.7% | -2.0% / no trades / no trades |
| EURUSD / GBPUSD / USDJPY | +1.9% / +1.4% / +1.8% | +3.8% / -3.7% / -6.0% |
| Only positions held into an event | +0.4% | -0.8% |
| No positions held into an event | +1.3% | -1.2% |

Pair rows are for that pair alone; the others are the 3-pair portfolio. An event
is a rate decision (either currency) or US jobs report on the next weekday.
Costs are not what decides the result: at so few trades, luck is.

## The professor's ideas in money terms

| Idea | Result |
|---|---|
| Trade around events or not | No clear difference: 16 (Yahoo) and 6 (paid) event trades are too few. Recommendation: no forced HOLD before events. |
| With or without sentiment | See `news_coverage_report.md`. |
| Reinforcement learning | Not built, see `docs/rl_note.md`. |

## Limits to say out loud

- Spreads are assumptions; swap and slippage are missing.
- Three years and a handful of trades cannot prove or rule out a small edge.
- The random baseline is one seed, an example and not a benchmark.
- Parts of 2023-2026 were seen when the frozen model was scored, so the test
  period is now spent. New claims need new data.
