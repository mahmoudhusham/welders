# Data sources and how to get them

Owner: Mahmoud. Two price sources run through the same code:

- **paid** (main source from Sprint 2 on): the professor's data on the team USB
  stick. Finnhub download, OANDA quotes. **Not in git.**
- **yfinance** (Sprint 1 baseline, in git): kept so anyone can run the project
  from a fresh clone, and as the comparison baseline.

Every build script takes `--source paid` or `--source yfinance` (default).
Both produce files with the same columns.

## How teammates get the paid data

1. Plug in the team USB stick (folder `Forex_11_pairs`).
2. Run, with your drive letter:

   ```powershell
   python src/build_all.py --source paid --import-from D:/Forex_11_pairs --signals
   ```

   This copies the daily and hourly files of our 3 traded pairs and the daily
   files of the 8 other pairs (model inputs only) into
   `data/paid/raw/` and builds everything into `data/paid/clean/`.
3. Afterwards `python src/build_all.py --source paid --signals` rebuilds
   without the stick.

**No stick?** Ask Mahmoud for `paid_raw.zip` (the `data/paid/raw`
folder) through a private channel (Teams, OneDrive or a direct message,
never GitHub or a public link). Unzip it so the files land in
`data/paid/raw/`, then run step 3. `*.zip` is in `.gitignore`; keep it
that way.

Never commit anything under `data/paid/`, or `predictions/*_paid.csv` /
`reports/*_paid.csv`: they are in `.gitignore` because the licence (team
decision 5) has not confirmed that this data may be shared.

## Paid data facts

| | |
|---|---|
| Content on the stick | daily bars for 11 pairs, hourly and minute bars for 7 pairs, 2002-2026 |
| Usable range | 2005-01-03 to 2026-11-17 (earlier bars are filler) |
| Day boundary | 17:00 New York to 17:00 New York; the close is a true end-of-day price |
| Spread / bid-ask | not included |
| Hourly bars | from 2005, so hourly features cover the whole history |
| Validation | `reports/data_validation_paid.md` |

## What is in the repo (yfinance baseline)

| File | Source | Coverage | In git? |
|---|---|---|---|
| `data/raw/{PAIR}.csv` | Yahoo daily bars (`src/download.py`) | 2000/2003 to 2026-10-30 | yes |
| `data/raw/hourly/{PAIR}.csv` | Yahoo hourly bars (`src/download_hourly.py`) | 2024-12-19 to 2026-11-30 | yes |
| `data/raw/calendar/events_raw.csv` | Fed, ECB, Bank of England and Bank of Japan websites, and the BLS release rule (`src/fetch_calendar.py`) | 2003 to 2027 | yes |

Pairs: EURUSD, GBPUSD, USDJPY for both sources (more pairs are on the stick
if the team decides to add them).

**Teammates do not need to download anything.** The raw snapshots are
committed, and `python src/build_all.py` rebuilds every clean file from them.
Re-running the download scripts is only needed to refresh the data, and will
give slightly different numbers because Yahoo revises its history.

## Limits of the yfinance data

- **Hourly history is short.** Yahoo only serves the last 730 days of hourly
  bars, so hourly features exist from December 2024 only. That is why they
  live in a separate file (`features_hourly_v2.parquet`) instead of inside
  `features_v2.parquet`.
- **No bid/ask or spread.** Kur's cost assumptions stay as fixed spreads.
- **Economic calendar has no CPI.** bls.gov blocks scripts, so US CPI release
  dates could not be downloaded. They can be added later by saving the BLS
  release schedule pages by hand.
- **The calendar does not update itself.** Run
  `python src/build_all.py --download` (or `python src/fetch_calendar.py`) to
  pick up newly announced meeting dates. NFP dates are generated up to
  `LAST_YEAR` in `src/fetch_calendar.py`.
- **Daily close timing changes around 2010.** See
  `reports/data_validation_v2.md`. This affects which columns may be used.

## If the licence allows sharing later

Remove the paid lines from `.gitignore` and commit `data/paid/raw/`. Until then
the USB stick and the privately shared zip are the only copies for the team.
