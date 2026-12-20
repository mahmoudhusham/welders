"""Contract and leakage tests for features v3 (both sources; paid tests skip without the data)."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from features_v2 import FEATURE_COLS as V2_COLS, build_features_v2
from features_v3 import FEATURE_COLS, NEW_COLS, build_features_v3, rolling_z

SOURCES = {"yfinance": (Path("data/clean"), pd.Timestamp("2015-06-30")),
           "paid": (Path("data/paid/clean"), pd.Timestamp("2016-06-30"))}


def load(source):
    clean, _ = SOURCES[source]
    if not (clean / "prices.parquet").exists():
        pytest.skip(f"no {source} data")
    prices = pd.read_parquet(clean / "prices.parquet")
    events = pd.read_csv(clean / "events.csv", parse_dates=["date"])
    return prices, events


@pytest.fixture(scope="module", params=list(SOURCES))
def built(request):
    prices, events = load(request.param)
    return request.param, prices, events, build_features_v3(prices, events)


def test_columns_and_no_missing_values(built):
    _, _, _, feats = built
    assert list(feats.columns) == ["date", "pair"] + FEATURE_COLS + ["next_day_up"]
    assert feats.isna().sum().sum() == 0
    assert np.isfinite(feats[NEW_COLS].to_numpy()).all()


def test_v2_columns_are_unchanged(built):
    """v3 only adds columns: every v2 value must be identical, so v2 models are unaffected."""
    _, prices, events, feats = built
    v2 = build_features_v2(prices, events)
    both = feats.merge(v2, on=["date", "pair"], suffixes=("", "_v2"))
    assert len(both) == len(feats)
    for col in V2_COLS + ["next_day_up"]:
        assert (both[col] == both[f"{col}_v2"]).all(), col


def test_new_features_do_not_change_when_the_future_is_removed(built):
    source, prices, events, feats = built
    cutoff = SOURCES[source][1]
    cut = build_features_v3(prices[prices["date"] <= cutoff], events)
    both = cut.merge(feats, on=["date", "pair"], suffixes=("_cut", "_full"))
    assert len(both) == len(cut) > 5_000
    for col in NEW_COLS:
        assert np.allclose(both[f"{col}_cut"], both[f"{col}_full"]), col


def test_no_new_feature_predicts_the_label_suspiciously_well(built):
    """A leaking column would score far from 0.5 (the Yahoo high/low leak gave 0.1)."""
    _, _, _, feats = built
    for col in NEW_COLS:
        auc = roc_auc_score(feats["next_day_up"], feats[col])
        assert 0.45 < auc < 0.55, f"{col}: AUC {auc:.3f}"


def test_rolling_z_uses_only_the_window():
    x = pd.Series([1.0, 2.0, 3.0, 4.0, 100.0])
    z = rolling_z(x, 3)
    assert z.iloc[:2].isna().all()
    assert z.iloc[3] == pytest.approx((4 - 3) / 1)  # window 2,3,4: mean 3, std 1
    # changing a later value never changes an earlier z-score
    y = x.copy()
    y.iloc[4] = -50
    assert rolling_z(y, 3).iloc[:4].equals(z.iloc[:4])


def test_month_end_flags_the_last_weekday():
    dates = pd.Series(pd.to_datetime(["2024-05-30", "2024-05-31", "2024-06-03", "2024-06-28"]))
    from features_v3 import new_features_one_pair
    df = pd.DataFrame({"date": dates, "pair": "EURUSD", "close": [1.0, 1.1, 1.2, 1.3]})
    assert new_features_one_pair(df)["month_end"].tolist() == [0, 1, 0, 1]
