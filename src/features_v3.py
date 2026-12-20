"""Features v3: features v2 + rolling z-scores, trend crosses, vol regime, calendar.

features_v2.parquet stays exactly as it was, because the frozen v3.0 direction model
reads every numeric column of it. v3 is a NEW file with all v2 columns plus the
columns in NEW_COLS, for models trained after the final test.

Timing rule (same as v2): row D uses closes up to and including D only. No new
column uses high or low, so the Yahoo high/low timing problem cannot reach them.
Every rolling window looks BACKWARD (pandas rolling ends at the current row).

"Rolling z-score": instead of comparing a value with the mean of the whole
dataset (which would use the future), compare it with the mean and standard
deviation of the last N days only:
    z = (x - mean of last N values) / std of last N values
"""
import numpy as np
import pandas as pd

from features_v2 import FEATURE_COLS as V2_COLS, PAIRS, build_features_v2

ZSCORE_COLS = ["close_z_20", "close_z_60", "ret_1d_z_60", "ret_5d_z_60", "vol_20_z_250"]
TREND_COLS = ["ma_5_20_cross", "ma_20_50_cross", "ma_50_200_cross",
              "dist_high_250", "dist_low_250"]
CROSS_COLS = ["usd_strength_5d", "usd_strength_z_60"]
CALENDAR_COLS = ["month", "month_end"]
NEW_COLS = ZSCORE_COLS + TREND_COLS + CROSS_COLS + CALENDAR_COLS
FEATURE_COLS = V2_COLS + NEW_COLS


def rolling_z(x, n):
    """(x - mean of the last n values) / std of the last n values, row D included."""
    mean = x.rolling(n).mean()
    std = x.rolling(n).std()
    return (x - mean) / std.replace(0, np.nan)


def new_features_one_pair(df):
    """df: one pair, sorted by date, columns date, pair, close."""
    out = df[["date", "pair"]].copy()
    close = df["close"]
    ret_1d = close / close.shift(1) - 1
    ret_5d = close / close.shift(5) - 1

    # Rolling z-scores: how unusual is today compared with the recent past?
    out["close_z_20"] = rolling_z(close, 20)
    out["close_z_60"] = rolling_z(close, 60)
    out["ret_1d_z_60"] = rolling_z(ret_1d, 60)
    out["ret_5d_z_60"] = rolling_z(ret_5d, 60)
    out["vol_20_z_250"] = rolling_z(ret_1d.rolling(20).std(), 250)

    # Trend: fast average against slow average, and distance from the yearly
    # high / low of the CLOSE (not of high/low, see the module docstring).
    sma = {n: close.rolling(n).mean() for n in [5, 20, 50, 200]}
    out["ma_5_20_cross"] = sma[5] / sma[20] - 1
    out["ma_20_50_cross"] = sma[20] / sma[50] - 1
    out["ma_50_200_cross"] = sma[50] / sma[200] - 1
    out["dist_high_250"] = close / close.rolling(250).max() - 1
    out["dist_low_250"] = close / close.rolling(250).min() - 1

    # Calendar: known in advance. month_end = the next weekday is in a new month.
    out["month"] = df["date"].dt.month
    next_weekday = df["date"] + pd.offsets.BDay(1)
    out["month_end"] = (next_weekday.dt.month != df["date"].dt.month).astype(int)
    return out


def cross_features(prices):
    """US dollar strength over 5 days, and its rolling z-score (all pairs close together)."""
    wide = prices.pivot(index="date", columns="pair", values="close").sort_index()
    ret = {p: wide[p] / wide[p].shift(1) - 1 for p in PAIRS}
    usd_1d = (-ret["EURUSD"] - ret["GBPUSD"] + ret["USDJPY"]) / 3
    out = pd.DataFrame(index=wide.index)
    out["usd_strength_5d"] = usd_1d.rolling(5).sum()
    out["usd_strength_z_60"] = rolling_z(usd_1d, 60)
    return out.reset_index()


def build_features_v3(prices, events):
    v2 = build_features_v2(prices, events)
    prices = prices.sort_values(["pair", "date"])
    extra = pd.concat([new_features_one_pair(p) for _, p in prices.groupby("pair")],
                      ignore_index=True)
    feats = v2.merge(extra, on=["date", "pair"], how="left")
    feats = feats.merge(cross_features(prices), on="date", how="left")
    # Drops the extra warm-up rows (250-day windows) on top of v2's.
    feats = feats.replace([np.inf, -np.inf], np.nan).dropna(subset=FEATURE_COLS)
    cols = ["date", "pair"] + FEATURE_COLS + ["next_day_up"]
    return feats[cols].sort_values(["pair", "date"]).reset_index(drop=True)


if __name__ == "__main__":
    import argparse
    import sources
    source = sources.add_source_arg(argparse.ArgumentParser()).parse_args().source
    prices = pd.read_parquet(sources.clean_path(source, "prices.parquet"))
    events = pd.read_csv(sources.clean_path(source, "events.csv"), parse_dates=["date"])
    features = build_features_v3(prices, events)
    features.to_parquet(sources.clean_path(source, "features_v3.parquet"), index=False)
    print("features_v3 rows:", len(features), "| feature columns:", len(FEATURE_COLS),
          f"({len(NEW_COLS)} new)")
    print(features.groupby("pair")["date"].agg(["min", "max", "count"]))
