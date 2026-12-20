"""Compare the regime detectors (v0/v1 ADX rule, v2 clustering) -> reports/regime_comparison.csv

    python -m src.regime.compare

Question: after a TRENDING label, does the trend go on more often than after a
RANGING label? "The trend" = the direction of the last 20 days. If a detector is
useful, following it should work better in TRENDING than in RANGING.

  follow_5d   share of days where the next 5 days continue that direction
              (every 5th day only, so the 5-day windows do not overlap)
  net_return  the same simple trend rule, held one day at a time, after spread costs
  avg_run     average number of days before the label changes (low = flickering)

Uses days up to 2022 only. The test period (2023+) is never read.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources  # noqa: E402
from backtest.backtester import run_backtest  # noqa: E402

PERIODS = {"2005-2019": ("2005-01-01", "2019-12-31"), "2020-2022": ("2020-01-01", "2022-12-31")}
LAST_DAY = "2022-12-31"
OUT = "reports/regime_comparison.csv"


def average_run(reg):
    """Average length of a stretch with the same label, over all pairs."""
    runs = sum((g["regime"] != g["regime"].shift()).sum()
               for _, g in reg.sort_values("date").groupby("pair"))
    return len(reg) / runs


def follow_through(prices, horizon=5, lookback=20):
    """Per day: direction of the last 20 days, and whether the next 5 days continued it."""
    parts = []
    for _, g in prices.sort_values("date").groupby("pair"):
        past = np.sign(g["close"] / g["close"].shift(lookback) - 1)
        future = np.sign(g["close"].shift(-horizon) / g["close"] - 1)
        d = pd.DataFrame({"date": g["date"], "pair": g["pair"], "past": past,
                          "follows": (past == future).astype(float)})
        d.loc[past.isna() | future.isna(), "follows"] = np.nan
        d["sampled"] = np.arange(len(g)) % horizon == 0
        parts.append(d)
    return pd.concat(parts, ignore_index=True)


def compare(prices, regimes, label):
    prices = prices[prices["date"] <= LAST_DAY]
    move = follow_through(prices)
    rows = []
    for period, (start, end) in PERIODS.items():
        px = prices[prices["date"].between(start, end)]
        for name, reg in regimes.items():
            d = move[move["date"].between(start, end)].merge(reg, on=["date", "pair"])
            for regime in ["TRENDING", "RANGING"]:
                inside = d["regime"] == regime
                s = d.loc[inside & d["sampled"], "follows"].dropna()
                sig = d[["date", "pair"]].assign(signal=np.where(
                    ~inside, "HOLD", np.where(d["past"] > 0, "BUY", "SELL")))
                res = next(r for r in run_backtest(px, sig, name)[0] if r["pair"] == "ALL")
                rows.append({"source": label, "period": period, "detector": name,
                             "regime": regime, "share_of_days": round(inside.mean(), 3),
                             "avg_run": round(average_run(d), 1), "n_5d": len(s),
                             "follow_5d": round(s.mean(), 3),
                             "noise_band": round(1.96 * np.sqrt(0.25 / len(s)), 3),
                             "net_return": round(res["total_return"], 4),
                             "sharpe": round(res["sharpe"], 2)})
    return pd.DataFrame(rows)


def main():
    tables = []
    for source, first in [("yfinance", "regimes_v1.csv"), ("paid", "regimes_v0.csv")]:
        path = sources.clean_path(source, "prices.parquet")
        if not path.exists():
            print(f"skip {source}: no data")
            continue
        regimes = {Path(f).stem.removeprefix("regimes_"):
                   pd.read_csv(sources.clean_path(source, f), parse_dates=["date"])
                   for f in [first, "regimes_v2.csv"]}
        tables.append(compare(pd.read_parquet(path), regimes, source))
        a, b = regimes.values()
        m = a.merge(b, on=["date", "pair"])
        print(f"{source}: detectors agree on {(m['regime_x'] == m['regime_y']).mean():.0%} of days")
    table = pd.concat(tables, ignore_index=True)
    table.to_csv(OUT, index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
