# Data card

Everything needed to reproduce the data behind the signals file: every
source, cleaning step, time zone, coverage gap and licence limit.
Owner: Mahmoud. Educational project only; no live trading.

## 1. Sources

| Data | Source | Coverage used | Licence / sharing | In git? |
|---|---|---|---|---|
| Daily + hourly prices (**main**) | Professor's paid data: Finnhub download of OANDA quotes, on the team USB stick | 2005-01-03 to 2026-11-17 | **Not confirmed.** Treated as not shareable | No (`data/paid/`) |
| Daily prices (baseline) | Yahoo Finance via `yfinance` | 2003-12-01 to 2026-10-30 | Yahoo terms: personal / research use | Yes (`data/raw/`) |
| Hourly prices (baseline) | Yahoo Finance via `yfinance` | 2024-12-19 to 2026-11-30 (Yahoo keeps 730 days) | as above | Yes |
| FOMC decisions (USD) | federalreserve.gov meeting calendars | 2003-2027 | US government, public | Yes |
| ECB decisions (EUR) | ecb.europa.eu monetary policy decision pages | 2003-2026 | public, reuse with source | Yes |
| BoE decisions (GBP) | bankofengland.co.uk MPC voting history + upcoming dates | 2003-2027 | public, reuse with source | Yes |
| BoJ decisions (JPY) | boj.or.jp meeting minutes + schedule | 2003-2027 | public, reuse with source | Yes |
| US jobs report (NFP) | BLS release rule (third Friday after the week with the 12th) | 2003-2027 | rule, no download | Yes |

Pairs: EURUSD, GBPUSD, USDJPY.

## 2. Time zones and what "day D" means

| Source | Day D runs | Close of D | Stored as |
|---|---|---|---|
| Paid | 17:00 New York on D-1 to 17:00 New York on D | 17:00 New York (21:00 or 22:00 UTC) | `date` = D |
| Yahoo daily, 2003-2009 | midnight to midnight London | end of D | `date` = D |
| Yahoo daily, 2011 on | high/low midnight to midnight London | **about 00:00 London at the START of D** | `date` = D |
| Hourly bars (both) | one hour | `bar_start` + 1 hour | `bar_start` in UTC |

Golden rule as built: row D uses closes up to D, high and low up to D-1, and
hourly bars that ended by D's close (17:00 New York, or 00:00 London for
yfinance). The label `next_day_up` compares D+1's close with D's close.

## 3. Cleaning steps

Daily (both sources, `clean_daily` in `src/clean.py`): drop duplicate dates,
missing prices, weekend dates, prices not above 0, close spikes (more than 3%
that reverse by more than 3% the next day), ranges above 15% of the close;
widen high/low to contain open and close; start all pairs on a common date.

Paid only, before that (`src/clean_paid.py`):

| Step | Rows removed |
|---|---|
| Bars before 2005 (filler: high = low = close) | 2,510 |
| Flat bars (no trading) | 517 |
| Saturday/Sunday stubs (until 2013) | 1,464 |
| Unfinished last day (18 Nov 2026) | 3 |

yfinance (Sprint 1): 9 spikes, 2 impossible ranges, 495 OHLC repairs, 1,020
rows before the common start.

Hourly (`src/clean_hourly.py`): duplicates, missing and non-positive prices,
OHLC repair. Paid hourly bars before 2005 are dropped.

Events (`src/fetch_calendar.py`): 13 unscheduled emergency meetings removed;
6 Bank of England vote dates moved to the announcement date.

## 4. Coverage gaps and known limits

- No bid/ask or spread in either source: backtest costs are assumptions.
- yfinance hourly data covers two years only.
- Yahoo's daily close after 2010 is taken at the start of the day; its
  same-day high/low must never be used on row D.
- No CPI release dates (bls.gov blocks scripts).
- NFP dates moved by US government shutdowns (Oct 2013, autumn 2025) are not
  corrected.
- Bank of Japan 2003-2005 may include a few extra meetings.
- Traded pairs stay EURUSD, GBPUSD, USDJPY. The 8 other pairs on the stick
  (AUDUSD, NZDUSD, USDCAD, USDCHF, EURGBP, EURCHF, EURJPY, GBPJPY) are used
  only as model inputs (`prices_extra.parquet` -> `features_pairs_v3.parquet`),
  daily bars only, 2005-01-03 to 2026-11-17. They close at the same moment as
  the traded pairs (17:00 New York, checked by a test).
- The shared cleaning rules drop 10 real shock days from the extra pairs
  (2008 crisis days, the Swiss franc unpeg on 2015-01-15, the Brexit vote on
  2016-06-24): the spike and range limits were tuned for the 3 majors. The
  next day's return then spans two days. Small effect, inputs only.
- Final signals (paid) cover the test period 2023-01-02 to 2026-11-16 from
  Khatab's frozen model v3.0, which gives every day the same probability
  (0.510), so they are all HOLD. The yfinance signals cover 2020-2022 only.
- No saved model file: a day after 2026-11-16 needs the frozen model rerun.

## 5. Output files

| File | Built by | yfinance | paid |
|---|---|---|---|
| prices, prices_hourly | clean scripts | `data/clean/` | `data/paid/clean/` |
| events.csv | `src/events.py` | `data/clean/` | `data/paid/clean/` |
| features_v1, features_v2, features_hourly_v2 | feature scripts | `data/clean/` | `data/paid/clean/` |
| regimes_v0.csv | Kur's `src/regime/rule_based.py` | `data/clean/` | `data/paid/clean/` (used by the paid build and the frozen model) |
| regimes_v1.csv | same, `--lag-high-low`: ADX of day D-1 | `data/clean/` (used by the yfinance build) | `data/paid/clean/` |
| predictions_v2 | Khatab's `src/models/walk_forward.py` | `predictions/predictions_v2.csv` | `predictions/predictions_v2_paid.csv` |
| predictions_final | Khatab's `src/models/final_test.py` (run once) | none | `predictions/predictions_final_paid.csv` |
| signals.csv / .json | `src/signals.py` | `signals/` | `data/paid/signals/` |

Column meanings: `reports/data_dictionary.md`. Signal format:
`docs/signal_schema.md`. Validation: `reports/data_validation_v2.md`
(yfinance) and `reports/data_validation_paid.md` (paid).

## 6. Reproduce

```powershell
python src/build_all.py --signals                                              # yfinance, fresh clone
python src/build_all.py --source paid --import-from D:/Forex_11_pairs --signals  # paid, from the USB stick
python -m pytest                                                               # 70 tests incl. look-ahead checks (2 skip without PyTorch)
```
