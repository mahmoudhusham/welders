"""Regimes v2 (clustering): behaviour, contract and look-ahead."""
import numpy as np
import pandas as pd

from src.regime.cluster import fit, label_regimes, regime_inputs


def make_prices(seed=0, n=1500, pair="EURUSD"):
    """Alternating blocks of 100 days: steady trend, then sideways noise."""
    rng = np.random.default_rng(seed)
    trend = (np.arange(n) // 100) % 2 == 0
    sign = np.where((np.arange(n) // 200) % 2 == 0, 1, -1)
    step = np.where(trend, 0.004 * sign, 0.0) + rng.normal(0, 0.003, n)
    step[~trend] -= np.roll(step, 1)[~trend] * 0.6
    dates = pd.bdate_range("2014-01-01", periods=n)
    return pd.DataFrame({"date": dates, "pair": pair, "close": np.exp(np.cumsum(step))}), trend


def test_columns_and_values_follow_the_contract():
    reg = label_regimes(make_prices()[0])
    assert list(reg.columns) == ["date", "pair", "regime", "trend_strength"]
    assert set(reg["regime"]) == {"TRENDING", "RANGING"}
    assert reg["trend_strength"].between(0, 100).all()
    assert ((reg["trend_strength"] >= 50) == (reg["regime"] == "TRENDING")).all()


def test_trending_blocks_are_labelled_trending_more_often():
    prices, trend = make_prices()
    m = label_regimes(prices).merge(prices.assign(trend=trend)[["date", "trend"]], on="date")
    share = (m["regime"] == "TRENDING").groupby(m["trend"]).mean()
    assert share[True] > share[False] + 0.3


def test_labels_do_not_change_when_the_future_is_removed():
    """Days after FIT_END may not influence any label, neither directly nor via the fit."""
    prices, _ = make_prices(n=2200)
    cut_day = pd.Timestamp("2021-06-30")
    full = label_regimes(prices)
    cut = label_regimes(prices[prices["date"] <= cut_day])
    both = cut.merge(full, on=["date", "pair"], suffixes=("_cut", "_full"))
    assert len(both) == len(cut)
    assert np.allclose(both["trend_strength_cut"], both["trend_strength_full"])


def test_model_is_fitted_only_on_days_up_to_fit_end():
    x = regime_inputs(make_prices(n=2200)[0])
    changed = x.copy()
    late = changed["date"] > "2019-12-31"
    assert late.any()
    changed.loc[late, ["efficiency", "slope"]] = 99.0
    a, b = fit(x)[0], fit(changed)[0]
    assert np.allclose(a[-1].means_, b[-1].means_)
