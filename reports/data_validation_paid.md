# Paid data validation (Sprint 2, tasks 1-3 on the paid data)

Owner: Mahmoud. Source: the paid data on the team USB stick
(`Forex_11_pairs`, downloaded from Finnhub, quotes from OANDA). Rebuild with
`python src/build_all.py --source paid --import-from <USB>/Forex_11_pairs`.
The tables behind every number are written to `data/paid/reports/` (not in git).

**The paid data is not in git.** The licence has not been confirmed (team
decision 5), and Finnhub / OANDA terms normally forbid redistribution. Raw
files, clean files, paid predictions and paid signals all live in `data/paid/`
or in `*_paid.csv` files, which are in `.gitignore`. This report holds only
summary numbers.

## What is on the stick

| Folder | Content | Used? |
|---|---|---|
| `1d/` | daily bars, 11 pairs, 2002-2026 | yes, EURUSD, GBPUSD, USDJPY |
| `1h/` | hourly bars, 7 pairs (the USD majors), 2002-2026 | yes, same 3 pairs |
| `1m/` | minute bars, 7 pairs (15 GB) | no: no feature needs them |
| `indicators_1m_local/`, `scan_local/`, `methods/` | someone else's derived files (candle patterns, indicators) | no |

Columns: `timestamp, datetime_utc, open, high, low, close, volume`.
`datetime_utc` is when the bar starts. `volume` is a tick count. **There is no
bid/ask or spread column** (team decision 3): Kur keeps stated per-pair costs.

## Team decisions this answers

| # | Decision | Finding |
|---|---|---|
| 1 | Pairs | We kept EURUSD, GBPUSD, USDJPY (like Sprint 1). Daily data exists for 11 pairs and hourly for 7, so more pairs are possible if the team wants them. |
| 2 | Date range and close time zone | Usable from **2005-01-03 to 2026-11-17**. The daily bar runs **17:00 to 17:00 New York** (21:00 or 22:00 UTC), the standard FX day. |
| 3 | Spread | Not in the data. |
| 5 | Licence | Unknown. Kept out of git until someone confirms it. |

## Cleaning: what was removed and why

| Step | Rows | Why |
|---|---|---|
| Before 2005 | 2,510 | Filler bars: high = low = close, volume 1 or 2 |
| Flat bars | 517 | high = low, no trading (holidays, thin days) |
| Weekend-dated bars | 1,464 | Saturday and Sunday stubs that exist until 2013 (almost no ticks); the price carries into Monday's bar, so close-to-close returns are unchanged |
| Unfinished last day | 3 | 18 November 2026 was only half over when the data was downloaded |
| Duplicates, missing prices, spikes, impossible ranges, OHLC breaks | 0 | The data is clean on every Sprint 1 check |

Result: 17,046 daily rows (5,681-5,683 per pair) and 413,626 hourly bars from
2005. **The "clean" claim holds** for every check we run, once the filler years
and weekend stubs are removed.

## When does the paid day close?

- The daily close matches the close of the hourly bar **ending at 17:00 New
  York** (median difference 0.008-0.012%). Daily high and low match the hourly
  high and low of the same 17:00-to-17:00 day (0.005-0.007%).
- **No same-day leak.** "Where the close sits in today's high-low range" scores
  0.41-0.53 per year as a predictor of the next day (0.5 = no information; on
  Yahoo after 2010 it was 0.09-0.14). The close really is the end of the day,
  so the high and low of day D are known at D's close.

## Paid vs yfinance on the overlapping years

| Period | Same date: median close difference | Yahoo one day later: median close difference |
|---|---|---|
| 2005-2009 | **0.054%** | 0.373% |
| 2011-2026 | 0.287% | **0.048%** |

Before 2010 the two sources agree day for day. From 2011, Yahoo's close for
day D+1 matches the paid close for day D. This independently confirms the
Sprint 2 finding (`reports/data_validation_v2.md`): Yahoo's "close" since 2010
is taken at the start of the day. The paid data has no such problem.

Opens and highs/lows differ more (0.01-0.07% same date), because each source
starts its day at a different hour.

## Features on the paid data

| File | Rows | Dates |
|---|---|---|
| `features_v1.parquet` | 16,983 | 2005-01-31 to 2026-11-16 |
| `features_v2.parquet` | 16,443 | 2005-10-07 to 2026-11-16 |
| `features_hourly_v2.parquet` | 16,443 | 2005-10-07 to 2026-11-16 |

Same columns as the yfinance files. Hourly features now cover the whole
history (yfinance: two years only), with the cutoff at 17:00 New York. No
feature predicts the label on its own beyond 0.49-0.51 AUC.

**We kept the "previous day" high/low features** (`atr_14_pct_prev`,
`range_pct_prev`) so yfinance and paid results compare like for like, even
though the paid data would allow same-day versions.

## Pipeline check (Khatab's models, Kur's regimes, unchanged code)

Walk-forward on 2020-2022, calibrated probabilities, test period not read:

| Data | Logistic regression AUC | Log loss | Base rate log loss |
|---|---|---|---|
| yfinance features v2 | 0.496 | 0.6943 | 0.6932 |
| paid features v2 + hourly | 0.484 | 0.6937 | 0.6931 |

No model beats the base rate on either source. The paid data makes the inputs
trustworthy; it does not create a signal. The full comparison is Khatab's to
report (his Sprint 2 task 1).

## Tests

`tests/test_paid_data.py` (10 tests, skipped on a clone without the paid data):
date mapping, trading days only, unfinished day dropped, close at 17:00 New
York, feature contract, removing the future changes nothing, leak probe, no
same-day leak, hourly coverage, hourly cutoff at 17:00 New York.
