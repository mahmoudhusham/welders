"""Clean the paid data: data/paid/raw/{1d,1h}/PAIR/*.csv -> data/paid/clean/.

    python src/clean_paid.py

Writes prices.parquet and prices_hourly.parquet in the SAME format as the
yfinance files, so every later step works unchanged, and prices_extra.parquet:
daily bars of the 8 other pairs on the stick, used only as model inputs
(src/features_pairs.py). All 11 pairs close at the same moment, 17:00 New York.

What the raw files look like (Finnhub, OANDA quotes):
  timestamp, datetime_utc, open, high, low, close, volume
  - One file per pair, year and resolution. `datetime_utc` is when the bar STARTS.
  - A daily bar runs 17:00 New York to 17:00 New York (21:00 or 22:00 UTC),
    so the bar that starts on the evening of day X is the trading day X+1.
  - Before 2005 the bars are filler: high = low = close and volume 1 or 2.
  - The last bar of the download (18 November 2026) is only part of a day.
  - No bid/ask or spread column.
"""
import numpy as np
import pandas as pd

from clean import PAIRS, PRICE_COLS, clean_daily, drop_rows
from clean_hourly import clean_hourly

RAW = "data/paid/raw"
OUT = "data/paid/clean"
FIRST_GOOD_YEAR = 2005
CLOSE_TZ, CLOSE_HOUR = "America/New_York", 17
# Not traded: their moves are inputs for the 3 traded pairs (team decision 1 keeps
# signals on EURUSD, GBPUSD, USDJPY).
EXTRA_PAIRS = ["AUDUSD", "NZDUSD", "USDCAD", "USDCHF", "EURGBP", "EURCHF", "EURJPY", "GBPJPY"]


def read_files(pair, res, folder=RAW):
    from pathlib import Path
    files = sorted(Path(folder, res, pair).glob(f"{pair}_*_{res}.csv"))
    if not files:
        raise SystemExit(f"no paid {res} files for {pair} in {folder}; "
                         "run: python src/import_paid.py --from <USB folder>")
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df["bar_start"] = pd.to_datetime(df["timestamp"], unit="s", utc=True)
    df.insert(0, "pair", pair)
    return df


def trading_date(bar_start_utc):
    """A bar starting at 17:00 New York on day X belongs to trading day X+1."""
    local = bar_start_utc.dt.tz_convert(CLOSE_TZ).dt.tz_localize(None)
    return (local + pd.Timedelta(hours=24 - CLOSE_HOUR)).dt.normalize()


def bar_close_utc(dates):
    """When the trading day D closes: D 17:00 New York, in UTC."""
    return (dates + pd.Timedelta(hours=CLOSE_HOUR)).dt.tz_localize(CLOSE_TZ).dt.tz_convert("UTC")


def load_paid_daily(folder=RAW, pairs=PAIRS):
    """All daily bars in the shared format, with dates mapped. Not cleaned."""
    parts = []
    for pair in pairs:
        df = read_files(pair, "1d", folder)
        df["date"] = trading_date(df["bar_start"])
        parts.append(df[["date", "pair"] + PRICE_COLS + ["volume", "bar_start"]])
    return pd.concat(parts, ignore_index=True)


def load_paid_hourly(folder=RAW):
    parts = [read_files(pair, "1h", folder) for pair in PAIRS]
    df = pd.concat(parts, ignore_index=True)
    return df[["bar_start", "pair"] + PRICE_COLS + ["volume"]]


def prepare_daily(daily, hourly):
    """Paid-specific steps before the shared cleaning."""
    d = daily.copy()
    d = drop_rows(d, d["date"].dt.year < FIRST_GOOD_YEAR,
                  f"before {FIRST_GOOD_YEAR} (filler bars)")
    d = drop_rows(d, d["high"] == d["low"], "flat bar (no trading)")
    # A bar is complete only if the download went past its close.
    # Pairs without hourly files (the extra pairs) use the latest hourly bar of any pair.
    last_hour_end = hourly.groupby("pair")["bar_start"].max() + pd.Timedelta(hours=1)
    cutoff = d["pair"].map(last_hour_end).fillna(last_hour_end.max())
    unfinished = bar_close_utc(d["date"]) > cutoff
    d = drop_rows(d, unfinished.to_numpy(), "unfinished last day")
    return d[["date", "pair"] + PRICE_COLS]


def prepare_hourly(hourly):
    h = hourly[hourly["bar_start"].dt.year >= FIRST_GOOD_YEAR]
    return h[["bar_start", "pair"] + PRICE_COLS]


if __name__ == "__main__":
    from pathlib import Path
    Path(OUT).mkdir(parents=True, exist_ok=True)
    daily_raw, hourly_raw = load_paid_daily(), load_paid_hourly()

    print("=== daily")
    daily = clean_daily(prepare_daily(daily_raw, hourly_raw))
    daily.to_parquet(f"{OUT}/prices.parquet", index=False)
    print("clean rows:", len(daily))
    print(daily.groupby("pair")["date"].agg(["min", "max", "count"]))

    print("\n=== daily, extra pairs (model inputs only)")
    extra = clean_daily(prepare_daily(load_paid_daily(pairs=EXTRA_PAIRS), hourly_raw))
    extra.to_parquet(f"{OUT}/prices_extra.parquet", index=False)
    print("clean rows:", len(extra))
    print(extra.groupby("pair")["date"].agg(["min", "max", "count"]))

    print("\n=== hourly")
    hourly, report = clean_hourly(prepare_hourly(hourly_raw))
    hourly.to_parquet(f"{OUT}/prices_hourly.parquet", index=False)
    print(report)
    print(hourly.groupby("pair")["bar_start"].agg(["min", "max", "count"]))
