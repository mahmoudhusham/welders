"""Volatility filter and extra-pair features: rule, schema, and look-ahead tests."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from signal_schema import COLUMNS, FILTER_COLUMNS, rule, validate
from signals import build_signals
from vol_filter import add_filter_columns, expected_move, round_trip_cost

TH = {"buy": 0.55, "sell": 0.45}
PAID = Path("data/paid/clean")


# ------------------------------------------------------------- the rule
def test_filter_keeps_a_trade_whose_edge_beats_the_cost():
    # edge = (2 * 0.60 - 1) * 0.005 = 0.001 > cost 0.0001
    assert rule(0.60, "TRENDING", 0.55, 0.45, 0.005, 0.0001) == "BUY"
    assert rule(0.40, "TRENDING", 0.55, 0.45, 0.005, 0.0001) == "SELL"


def test_filter_turns_a_trade_into_hold_when_the_move_is_too_small():
    # edge = 0.10 * 0.0005 = 0.00005 < cost 0.0001
    assert rule(0.55, "TRENDING", 0.55, 0.45, 0.0005, 0.0001) == "HOLD"
    assert rule(0.45, "TRENDING", 0.55, 0.45, 0.0005, 0.0001) == "HOLD"


def test_filter_never_creates_a_trade():
    """It can only remove trades: no BUY below the threshold or in RANGING."""
    assert rule(0.54, "TRENDING", 0.55, 0.45, 1.0, 0.0) == "HOLD"
    assert rule(0.90, "RANGING", 0.55, 0.45, 1.0, 0.0) == "HOLD"


def test_series_and_single_values_agree():
    prob = pd.Series([0.60, 0.55, 0.40, 0.45, 0.50])
    reg = pd.Series(["TRENDING"] * 5)
    em = pd.Series([0.005, 0.0005, 0.005, 0.0005, 0.005])
    cost = pd.Series([0.0001] * 5)
    vec = rule(prob, reg, 0.55, 0.45, em, cost).tolist()
    one = [rule(p, r, 0.55, 0.45, e, c) for p, r, e, c in zip(prob, reg, em, cost)]
    assert vec == one == ["BUY", "HOLD", "SELL", "HOLD", "HOLD"]


# ------------------------------------------------------------- the schema
def filtered_rows():
    return pd.DataFrame({
        "date": ["2022-06-15", "2022-06-15"], "pair": ["EURUSD", "GBPUSD"],
        "signal": ["BUY", "HOLD"], "prob_up": [0.60, 0.55],
        "regime": ["TRENDING", "TRENDING"], "model_version": ["v2.0", "v2.0"],
        "expected_move": [0.005, 0.0005], "cost": [0.0001, 0.0001]})


def test_validate_accepts_files_with_and_without_the_filter_columns():
    df = filtered_rows()
    assert validate(df, TH) == []
    plain = df[COLUMNS].copy()
    plain.loc[1, "signal"] = "BUY"    # without the filter, 0.55 TRENDING is a BUY
    assert validate(plain, TH) == []


def test_validate_rejects_a_signal_that_ignores_the_filter():
    df = filtered_rows()
    df.loc[1, "signal"] = "BUY"       # edge 0.00005 < cost: must be HOLD
    assert any("do not follow the rule" in e for e in validate(df, TH))


def test_validate_rejects_negative_or_missing_filter_values():
    df = filtered_rows()
    df.loc[0, "cost"] = -0.1
    assert any("cost" in e for e in validate(df, TH))


# --------------------------------------------- volatility: no look-ahead
def toy_prices(n=80, seed=0):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2022-01-03", periods=n)
    close = 1.1 * np.exp(np.cumsum(rng.normal(0, 0.005, n)))
    return pd.DataFrame({"date": dates, "pair": "EURUSD", "close": close})


def test_expected_move_does_not_change_when_the_future_changes():
    p = toy_prices()
    base = expected_move(p)
    q = p.copy()
    q.loc[60:, "close"] *= 1.5           # a huge jump after row 59
    changed = expected_move(q)
    assert np.allclose(base["expected_move"][:60].dropna(), changed["expected_move"][:60].dropna())
    assert not np.isclose(base["expected_move"].iloc[60], changed["expected_move"].iloc[60])


def test_cost_uses_pips_of_the_right_size():
    assert round_trip_cost("EURUSD", 1.0) == pytest.approx(1.0 * 0.0001)
    assert round_trip_cost("USDJPY", 100.0) == pytest.approx(1.0 * 0.01 / 100)
    assert round_trip_cost("GBPUSD", 1.25) == pytest.approx(1.5 * 0.0001 / 1.25)


def test_build_signals_with_prices_adds_the_filter_columns_and_validates():
    p = toy_prices()
    dates = p["date"].iloc[30:]
    preds = pd.DataFrame({"date": dates, "pair": "EURUSD",
                          "prob_up": np.linspace(0.40, 0.60, len(dates)), "model_version": "t"})
    regs = pd.DataFrame({"date": dates, "pair": "EURUSD", "regime": "TRENDING"})
    out = build_signals(preds, regs, prices=p)
    assert list(out.columns) == COLUMNS + FILTER_COLUMNS
    assert validate(out, TH) == []
    plain = build_signals(preds, regs)
    assert (out["signal"] != "HOLD").sum() <= (plain["signal"] != "HOLD").sum()


# ------------------------------------- volatility really is forecastable
@pytest.mark.skipif(not (PAID / "prices.parquet").exists(), reason="no paid data")
def test_expected_move_predicts_big_moves_on_the_paid_data():
    p = pd.read_parquet(PAID / "prices.parquet")
    em = expected_move(p).sort_values(["pair", "date"])
    em["next_abs"] = em.groupby("pair")["close"].pct_change().groupby(em["pair"]).shift(-1).abs()
    em = em.dropna()
    big = (em["next_abs"] > em["next_abs"].median()).astype(int)
    assert roc_auc_score(big, em["expected_move"]) > 0.58


# -------------------------------------------- extra pairs: no look-ahead
@pytest.fixture(scope="module")
def paid_pairs():
    if not (PAID / "prices_extra.parquet").exists():
        pytest.skip("no paid extra-pair data")
    from features_pairs import build_features_pairs
    prices = pd.read_parquet(PAID / "prices.parquet")
    extra = pd.read_parquet(PAID / "prices_extra.parquet")
    return prices, extra, build_features_pairs(prices, extra)


def test_pair_features_do_not_change_when_the_future_is_removed(paid_pairs):
    from features_pairs import FEATURE_COLS, build_features_pairs
    prices, extra, full = paid_pairs
    cut_day = pd.Timestamp("2016-06-30")
    cut = build_features_pairs(prices[prices["date"] <= cut_day], extra[extra["date"] <= cut_day])
    both = cut.merge(full, on=["date", "pair"], suffixes=("_cut", "_full"))
    assert len(both) == len(cut) > 5_000
    for col in FEATURE_COLS:
        assert np.allclose(both[f"{col}_cut"], both[f"{col}_full"]), col


def test_no_pair_feature_predicts_the_label_suspiciously_well(paid_pairs):
    from features_pairs import FEATURE_COLS
    _, _, feats = paid_pairs
    label = pd.read_parquet(PAID / "features_v2.parquet")[["date", "pair", "next_day_up"]]
    m = feats.merge(label, on=["date", "pair"])
    for col in FEATURE_COLS:
        auc = roc_auc_score(m["next_day_up"], m[col])
        assert 0.45 < auc < 0.55, f"{col}: AUC {auc:.3f}"


def test_extra_pairs_close_at_the_same_moment_as_the_traded_pairs(paid_pairs):
    """All bars must start at 21:00 or 22:00 UTC (17:00 New York), or same-day returns leak."""
    from clean_paid import EXTRA_PAIRS, load_paid_daily
    raw = load_paid_daily(pairs=EXTRA_PAIRS)
    raw = raw[raw["date"].dt.year >= 2005]
    assert set(raw["bar_start"].dt.hour.unique()) <= {21, 22}
