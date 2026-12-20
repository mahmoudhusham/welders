"""Regime labeller v2 (data-driven): TRENDING vs RANGING from clustering.

    python -m src.regime.cluster --source yfinance     -> data/clean/regimes_v2.csv
    python -m src.regime.cluster --source paid         -> data/paid/clean/regimes_v2.csv

Instead of a textbook cut-off (ADX >= 25), a Gaussian mixture model looks for two
groups of days by itself, from two numbers per day:

  efficiency  |move over 20 days| / sum of the 20 daily |moves|. 1 = a straight
              line, near 0 = lots of movement that went nowhere.
  slope       |5-day change of the 20-day average|, divided by volatility, so
              that calm and stormy periods are comparable.

The group with the higher average efficiency is called TRENDING. trend_strength
is the model's probability of TRENDING x 100 (0 to 100, like ADX).

No look-ahead: both numbers use closes up to D only (no high/low, so Yahoo's
same-day high/low problem cannot reach them), and the model is fitted on days up
to FIT_END only, before the evaluation (2020-2022) and test (2023+) periods.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.mixture import GaussianMixture
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources  # noqa: E402

FIT_END = "2019-12-31"
INPUTS = ["efficiency", "slope"]


def regime_inputs(prices, n=20):
    """date, pair, efficiency, slope. Warm-up days are dropped."""
    out = []
    for pair, g in prices.sort_values(["pair", "date"]).groupby("pair"):
        log_close = np.log(g["close"])
        step = log_close.diff()
        sma = log_close.rolling(n).mean()
        out.append(pd.DataFrame({
            "date": g["date"], "pair": pair,
            "efficiency": log_close.diff(n).abs() / step.abs().rolling(n).sum(),
            "slope": sma.diff(5).abs() / (step.rolling(n).std() * np.sqrt(5))}))
    return pd.concat(out, ignore_index=True).dropna().reset_index(drop=True)


def fit(inputs, fit_end=FIT_END, seed=42):
    """Returns (model, number of the TRENDING group), fitted on days up to fit_end."""
    train = inputs.loc[inputs["date"] <= pd.Timestamp(fit_end), INPUTS]
    model = make_pipeline(StandardScaler(), GaussianMixture(2, n_init=5, random_state=seed))
    model.fit(train)
    group = model.predict(train)
    trending = int(train["efficiency"].groupby(group).mean().idxmax())
    return model, trending


def label_regimes(prices, fit_end=FIT_END):
    """date, pair, regime, trend_strength: the same columns as v0 and v1."""
    x = regime_inputs(prices)
    model, trending = fit(x, fit_end)
    prob = model.predict_proba(x[INPUTS])[:, trending]
    return pd.DataFrame({"date": x["date"], "pair": x["pair"],
                         "regime": np.where(prob >= 0.5, "TRENDING", "RANGING"),
                         "trend_strength": (100 * prob).round(4)})


if __name__ == "__main__":
    a = sources.add_source_arg(argparse.ArgumentParser()).parse_args()
    reg = label_regimes(pd.read_parquet(sources.clean_path(a.source, "prices.parquet")))
    path = sources.clean_path(a.source, "regimes_v2.csv")
    reg.to_csv(path, index=False)
    print(f"Wrote {len(reg)} rows to {path}")
    print(reg.groupby("pair")["regime"].value_counts(normalize=True).round(3))
