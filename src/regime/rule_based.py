"""Regime labeller v0 (rule-based): TRENDING vs RANGING from ADX.

A row dated D only uses prices up to the close of day D (no look-ahead).

v0: ADX from the bars up to and including D (the original version).
v1: --lag-high-low, the regime on D is the ADX of day D-1 (previous-day high/low).
    Needed for the yfinance data: since about 2010 Yahoo's "close" for D is a
    snapshot at about 00:00 London at the START of D, while D's high and low
    cover the rest of the day, so they already contain part of the move that
    next_day_up asks about (reports/data_validation_v2.md). The paid bars end
    exactly at the close (17:00 New York), so v0 is fine there and the frozen
    final model (v3.0) keeps using it.

Usage:
    python -m src.regime.rule_based --prices data/clean/prices.parquet \
        --out data/clean/regimes_v0.csv
    python -m src.regime.rule_based --prices data/clean/prices.parquet \
        --lag-high-low --out data/clean/regimes_v1.csv
"""
import argparse

import numpy as np
import pandas as pd

from src.io_utils import read_table


def adx(df, n=14):
    """Average Directional Index (Wilder smoothing). Needs high, low, close."""
    high, low, close = df["high"], df["low"], df["close"]
    up = high.diff()
    down = -low.diff()
    plus_dm = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus_dm = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)
    prev_close = close.shift(1)
    tr = pd.concat(
        [high - low, (high - prev_close).abs(), (low - prev_close).abs()], axis=1
    ).max(axis=1)

    kw = dict(alpha=1.0 / n, adjust=False, min_periods=n)
    atr = tr.ewm(**kw).mean()
    plus_di = 100 * plus_dm.ewm(**kw).mean() / atr
    minus_di = 100 * minus_dm.ewm(**kw).mean() / atr
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di)
    return dx.ewm(**kw).mean()


def label_regimes(prices, adx_window=14, threshold=25.0, lag_high_low=False):
    """Return DataFrame: date, pair, regime (TRENDING/RANGING), trend_strength (=ADX).

    lag_high_low=True: row D gets the ADX computed up to D-1, so D's high and
    low are never used (regimes v1).
    """
    out = []
    for pair, g in prices.sort_values(["pair", "date"]).groupby("pair"):
        g = g.reset_index(drop=True)
        a = adx(g, adx_window)
        if lag_high_low:
            a = a.shift(1)
        r = pd.DataFrame(
            {
                "date": g["date"],
                "pair": pair,
                "regime": np.where(a >= threshold, "TRENDING", "RANGING"),
                "trend_strength": a.round(4),
            }
        )
        out.append(r[a.notna().values])  # drop warm-up rows with no ADX yet
    return pd.concat(out, ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prices", default="data/clean/prices.parquet")
    ap.add_argument("--out", default="data/clean/regimes_v0.csv")
    ap.add_argument("--window", type=int, default=14)
    ap.add_argument("--threshold", type=float, default=25.0)
    ap.add_argument("--lag-high-low", action="store_true",
                    help="use the ADX of the previous day (regimes v1, needed for yfinance)")
    args = ap.parse_args()

    prices = read_table(args.prices)
    reg = label_regimes(prices, args.window, args.threshold, args.lag_high_low)
    reg.to_csv(args.out, index=False)
    share = reg.groupby("pair")["regime"].value_counts(normalize=True).round(3)
    print(f"Wrote {len(reg)} rows to {args.out}")
    print(share)


if __name__ == "__main__":
    main()
