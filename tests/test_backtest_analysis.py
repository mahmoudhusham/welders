"""Threshold analysis and robustness helpers."""
import numpy as np
import pandas as pd
import pytest

from src.backtest.analysis import bootstrap_ci, event_days, only, robustness, summary


def toy(n=300, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-01", periods=n)
    prices = pd.concat([pd.DataFrame({"date": dates, "pair": p,
                                      "close": base * np.exp(np.cumsum(rng.normal(0, 0.005, n)))})
                        for p, base in [("EURUSD", 1.1), ("USDJPY", 110.0)]])
    signals = prices[["date", "pair"]].assign(
        signal=rng.choice(["BUY", "SELL", "HOLD"], size=len(prices)))
    signals["date"] = signals["date"].dt.strftime("%Y-%m-%d")
    return prices, signals.reset_index(drop=True)


def test_bootstrap_interval_contains_the_mean_and_sees_a_clear_gain():
    rng = np.random.default_rng(1)
    noise = rng.normal(0, 0.005, 750)
    low, high = bootstrap_ci(noise)
    assert low < noise.mean() * 252 < high
    assert bootstrap_ci(noise + 0.002)[0] > 0
    assert bootstrap_ci(np.zeros(100)) == (0.0, 0.0)


def test_double_costs_double_the_cost_and_leave_the_gross_result():
    prices, signals = toy()
    one, two = summary(prices, signals), summary(prices, signals, 2.0)
    assert one["gross"] == two["gross"]
    assert two["cost"] == pytest.approx(2 * one["cost"], abs=2e-4)
    assert two["net_return"] < one["net_return"]


def test_event_day_is_the_day_before_the_event_for_either_currency():
    events = pd.DataFrame({"date": ["2020-01-02", "2020-01-03"], "currency": ["EUR", "JPY"],
                           "event_type": "rate_decision", "days_until_event": [1, 0]})
    signals = pd.DataFrame({"date": ["2020-01-02", "2020-01-02", "2020-01-03"],
                            "pair": ["EURUSD", "USDJPY", "USDJPY"], "signal": "BUY"})
    flags = event_days(events, signals)
    assert flags.tolist() == [True, False, False]
    assert only(signals, ~flags)["signal"].tolist() == ["HOLD", "BUY", "BUY"]


def test_event_and_normal_slices_together_hold_every_position():
    prices, signals = toy()
    events = pd.DataFrame({"date": signals["date"].unique()[::10], "currency": "USD",
                           "event_type": "nfp", "days_until_event": 1})
    rows = pd.DataFrame(robustness(prices, signals, events, "toy"))
    total = rows.loc[rows["check"] == "base", "days_in_market"].iloc[0]
    for check in ["events", "by pair", "by year"]:
        assert rows.loc[rows["check"] == check, "days_in_market"].sum() == total


def test_signals_that_never_trade_give_zero():
    prices, signals = toy()
    s = summary(prices, signals.assign(signal="HOLD"))
    assert s["trades"] == 0 and s["net_return"] == 0 and s["cost"] == 0
