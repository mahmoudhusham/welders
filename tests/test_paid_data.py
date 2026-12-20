"""Tests for the paid data pipeline. Skipped when data/paid/ is not present
(the paid data is not in git; copy it with src/import_paid.py)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from clean_paid import trading_date
from features_v2 import FEATURE_COLS, HOURLY_FEATURES, build_features_v2, hourly_features

CLEAN = Path("data/paid/clean")
pytestmark = pytest.mark.skipif(not (CLEAN / "features_v2.parquet").exists(),
                                reason="paid data not built (python src/build_all.py --source paid)")
NY = "America/New_York"


@pytest.fixture(scope="module")
def prices():
    return pd.read_parquet(CLEAN / "prices.parquet")


@pytest.fixture(scope="module")
def hourly():
    return pd.read_parquet(CLEAN / "prices_hourly.parquet")


@pytest.fixture(scope="module")
def events():
    return pd.read_csv(CLEAN / "events.csv", parse_dates=["date"])


@pytest.fixture(scope="module")
def features():
    return pd.read_parquet(CLEAN / "features_v2.parquet")


# -------------------------------------------------------------- dates
def test_bar_starting_17h_new_york_belongs_to_the_next_day():
    starts = pd.Series(pd.to_datetime([
        "2020-01-05 22:00",   # Sunday 17:00 New York (winter) -> Monday
        "2020-06-01 21:00",   # Monday 17:00 New York (summer) -> Tuesday
        "2020-01-09 22:00",   # Thursday 17:00 -> Friday
    ], utc=True))
    assert list(trading_date(starts).dt.strftime("%Y-%m-%d")) == ["2020-01-06", "2020-06-02", "2020-01-10"]


def test_clean_prices_are_trading_days_from_2005(prices):
    assert prices["date"].min() >= pd.Timestamp("2005-01-01")
    assert (prices["date"].dt.day_of_week < 5).all()
    assert (prices["high"] > prices["low"]).all()                 # no flat filler bars
    assert not prices.duplicated(["date", "pair"]).any()


def test_unfinished_last_day_is_dropped(prices, hourly):
    for pair, g in prices.groupby("pair"):
        close = (g["date"].max() + pd.Timedelta(hours=17)).tz_localize(NY).tz_convert("UTC")
        last_bar_end = hourly.loc[hourly["pair"] == pair, "bar_start"].max() + pd.Timedelta(hours=1)
        assert close <= last_bar_end


def test_daily_close_matches_the_hourly_bar_ending_at_17h_new_york(prices, hourly):
    h = hourly[hourly["pair"] == "EURUSD"].copy()
    h["end_local"] = (h["bar_start"] + pd.Timedelta(hours=1)).dt.tz_convert(NY)
    at_close = h[h["end_local"].dt.hour == 17].copy()
    at_close["date"] = at_close["end_local"].dt.tz_localize(None).dt.normalize()
    m = prices[prices["pair"] == "EURUSD"].merge(at_close[["date", "close"]], on="date", suffixes=("", "_h"))
    assert len(m) > 5000
    assert (m["close"] / m["close_h"] - 1).abs().median() < 0.0002


# ------------------------------------------------------------ features
def test_contract_and_no_missing_values(features):
    assert list(features.columns) == ["date", "pair"] + FEATURE_COLS + ["next_day_up"]
    assert features.isna().sum().sum() == 0


def test_features_do_not_change_when_the_future_is_removed(prices, events, features):
    cut = build_features_v2(prices[prices["date"] <= "2016-06-30"], events)
    both = cut.merge(features, on=["date", "pair"], suffixes=("_cut", "_full"))
    assert len(both) == len(cut) > 5_000
    for col in FEATURE_COLS:
        pd.testing.assert_series_equal(both[f"{col}_cut"], both[f"{col}_full"], check_names=False)


def test_no_feature_predicts_the_label_suspiciously_well(features):
    for col in FEATURE_COLS:
        assert abs(roc_auc_score(features["next_day_up"], features[col]) - 0.5) < 0.05, col


def test_same_day_high_low_do_not_leak_in_the_paid_data(prices, features):
    """The Yahoo leak (AUC about 0.1) must not exist here: the close is end-of-day."""
    p = prices.copy()
    p["close_in_range"] = (p["close"] - p["low"]) / (p["high"] - p["low"])
    m = features.merge(p[["date", "pair", "close_in_range"]], on=["date", "pair"])
    assert abs(roc_auc_score(m["next_day_up"], m["close_in_range"]) - 0.5) < 0.05


# -------------------------------------------------------------- hourly
def test_hourly_features_cover_the_whole_history(features):
    hf = pd.read_parquet(CLEAN / "features_hourly_v2.parquet")
    assert hf["date"].min() < pd.Timestamp("2006-01-01")
    assert len(hf) > 0.95 * len(features)


def test_hourly_features_ignore_bars_after_the_17h_new_york_close(hourly):
    dates = pd.DataFrame({"date": pd.to_datetime(["2012-07-17", "2021-01-14"]), "pair": "GBPUSD"})
    base = hourly_features(hourly, dates, 17, NY)
    for day in dates["date"]:
        cutoff = (day + pd.Timedelta(hours=17)).tz_localize(NY).tz_convert("UTC")
        bar_end = hourly["bar_start"] + pd.Timedelta(hours=1)
        after = hourly.copy()
        after.loc[bar_end > cutoff, ["open", "high", "low", "close"]] *= 1.10
        pd.testing.assert_frame_equal(base, hourly_features(after, dates, 17, NY))

        before = hourly.copy()
        used = (hourly["pair"] == "GBPUSD") & (bar_end <= cutoff)
        before.loc[before[used].index[-1], "close"] *= 1.01
        changed = hourly_features(before, dates, 17, NY)
        assert not np.allclose(changed.loc[changed["date"] == day, HOURLY_FEATURES],
                               base.loc[base["date"] == day, HOURLY_FEATURES])
