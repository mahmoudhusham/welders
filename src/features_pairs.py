"""Extra-pair features (paid data only): prices_extra.parquet -> features_pairs_v3.parquet.

    python src/features_pairs.py           (paid only: Yahoo data has just 3 pairs)

The 8 other pairs on the USB stick are NOT traded. Their moves are inputs for
the 3 traded pairs: on row (D, pair) every column describes the whole market
on day D, so the same values repeat for EURUSD, GBPUSD and USDJPY.

Timing: all 11 pairs close at the same moment (17:00 New York), so on date D
their day-D closes are known at our close. Returns use closes up to D only.
A pair with no bar on D gets return 0 that day (no move seen), never a later value.

Join to features_v2/v3 on (date, pair), like features_hourly_v2.parquet.
"""
import numpy as np
import pandas as pd

from clean_paid import EXTRA_PAIRS
from features_v2 import PAIRS

# Direction of each pair against the US dollar: +1 if the pair rises when the
# dollar rises (USD is the first currency), -1 if USD is the second currency.
USD_SIGN = {"EURUSD": -1, "GBPUSD": -1, "AUDUSD": -1, "NZDUSD": -1,
            "USDJPY": 1, "USDCAD": 1, "USDCHF": 1}
RET_COLS = [f"ret_1d_{p.lower()}" for p in EXTRA_PAIRS]
RET5_COLS = [f"ret_5d_{p.lower()}" for p in EXTRA_PAIRS]
MARKET_COLS = ["usd_broad_1d", "usd_broad_5d", "jpy_cross_1d", "fx_dispersion_1d"]
FEATURE_COLS = RET_COLS + RET5_COLS + MARKET_COLS


def daily_returns(prices, dates):
    """Wide table of 1-day returns on `dates`: each pair's own close-to-close return."""
    rets = {}
    for pair, one in prices.sort_values("date").groupby("pair"):
        close = one.set_index("date")["close"]
        rets[pair] = (close / close.shift(1) - 1).reindex(dates).fillna(0.0)
    return pd.DataFrame(rets, index=dates)


def market_features(prices, extra):
    """One row per trading date of the traded pairs, columns FEATURE_COLS."""
    dates = pd.DatetimeIndex(sorted(prices["date"].unique()), name="date")
    ret = daily_returns(pd.concat([prices, extra]), dates)
    out = pd.DataFrame(index=dates)
    for p in EXTRA_PAIRS:
        out[f"ret_1d_{p.lower()}"] = ret[p]
        out[f"ret_5d_{p.lower()}"] = ret[p].rolling(5).sum()
    usd = sum(USD_SIGN[p] * ret[p] for p in USD_SIGN) / len(USD_SIGN)
    out["usd_broad_1d"] = usd                       # 7 dollar pairs instead of 3
    out["usd_broad_5d"] = usd.rolling(5).sum()
    out["jpy_cross_1d"] = (ret["EURJPY"] + ret["GBPJPY"]) / 2   # yen crosses: risk on/off
    out["fx_dispersion_1d"] = ret.std(axis=1)        # how differently pairs moved today
    return out[FEATURE_COLS]


def build_features_pairs(prices, extra):
    """Long format (date, pair, FEATURE_COLS) for the 3 traded pairs."""
    m = market_features(prices, extra).dropna().reset_index()
    rows = prices[prices["pair"].isin(PAIRS)][["date", "pair"]]
    out = rows.merge(m, on="date", how="inner")
    return out.sort_values(["pair", "date"]).reset_index(drop=True)


if __name__ == "__main__":
    import sources
    prices = pd.read_parquet(sources.clean_path("paid", "prices.parquet"))
    extra = pd.read_parquet(sources.clean_path("paid", "prices_extra.parquet"))
    feats = build_features_pairs(prices, extra)
    feats.to_parquet(sources.clean_path("paid", "features_pairs_v3.parquet"), index=False)
    print("features_pairs_v3 rows:", len(feats), "| columns:", len(FEATURE_COLS))
    print(feats.groupby("pair")["date"].agg(["min", "max", "count"]))
