import numpy as np
import pandas as pd

from src.regime.rule_based import adx, label_regimes


def make_ohlc(close, pair="EURUSD"):
    close = np.asarray(close, dtype=float)
    return pd.DataFrame(
        {
            "date": pd.bdate_range("2020-01-01", periods=len(close)),
            "pair": pair,
            "open": close,
            "high": close * 1.002,
            "low": close * 0.998,
            "close": close,
        }
    )


def test_steady_trend_is_trending():
    n = np.arange(300)
    reg = label_regimes(make_ohlc(100 * 1.002**n))
    assert (reg["regime"].iloc[-100:] == "TRENDING").all()


def test_sideways_oscillation_is_ranging():
    n = np.arange(300)
    reg = label_regimes(make_ohlc(100 + 2 * np.sin(2 * np.pi * n / 10)))
    assert (reg["regime"].iloc[-100:] == "RANGING").all()


def test_no_lookahead_labels_do_not_change_when_future_is_removed():
    rng = np.random.default_rng(0)
    close = 100 * np.exp(np.cumsum(rng.normal(0, 0.005, 400)))
    full = label_regimes(make_ohlc(close))
    cut = label_regimes(make_ohlc(close[:250]))
    merged = cut.merge(full, on=["date", "pair"], suffixes=("_cut", "_full"))
    assert len(merged) == len(cut)
    assert (merged["regime_cut"] == merged["regime_full"]).all()
    assert np.allclose(merged["trend_strength_cut"], merged["trend_strength_full"])


def test_warmup_rows_are_dropped_and_adx_in_range():
    df = make_ohlc(100 + np.random.default_rng(1).normal(0, 1, 200).cumsum())
    a = adx(df)
    assert a.iloc[:13].isna().all()
    assert a.dropna().between(0, 100).all()


# ------------------------------------------- v1: previous-day high/low only
def test_lagged_regime_is_yesterdays_adx():
    rng = np.random.default_rng(2)
    df = make_ohlc(100 * np.exp(np.cumsum(rng.normal(0, 0.005, 300))))
    v0 = label_regimes(df).set_index("date")
    v1 = label_regimes(df, lag_high_low=True).set_index("date")
    dates = df["date"]
    for i in [100, 200, 299]:
        assert v1.loc[dates[i], "trend_strength"] == v0.loc[dates[i - 1], "trend_strength"]


def test_lagged_regime_ignores_the_same_day_high_and_low():
    """Changing day D's high/low must not change the v1 regime on D."""
    rng = np.random.default_rng(3)
    df = make_ohlc(100 * np.exp(np.cumsum(rng.normal(0, 0.005, 300))))
    base = label_regimes(df, lag_high_low=True)
    changed = df.copy()
    changed.loc[250, "high"] *= 1.05
    changed.loc[250, "low"] *= 0.95
    new = label_regimes(changed, lag_high_low=True)
    day = df.loc[250, "date"]
    assert (base.loc[base["date"] <= day, "trend_strength"].to_numpy()
            == new.loc[new["date"] <= day, "trend_strength"].to_numpy()).all()
    v0, v0_new = label_regimes(df), label_regimes(changed)   # v0 does react (the leak)
    assert not np.isclose(v0.loc[v0["date"] == day, "trend_strength"].iloc[0],
                          v0_new.loc[v0_new["date"] == day, "trend_strength"].iloc[0])


def test_yahoo_regimes_v1_do_not_know_tomorrows_move_size():
    """On Yahoo since 2011, same-day ADX inputs contain part of tomorrow's move.
    v1 must not be more related to tomorrow's move size than to today's."""
    from pathlib import Path
    path = Path("data/clean/prices.parquet")
    if not path.exists():
        return
    prices = pd.read_parquet(path)
    v1 = label_regimes(prices, lag_high_low=True)
    p = prices.sort_values(["pair", "date"]).copy()
    p["next_abs"] = (p.groupby("pair")["close"].shift(-1) / p["close"] - 1).abs()
    m = v1.merge(p[["date", "pair", "next_abs"]], on=["date", "pair"]).dropna()
    m = m[m["date"] >= "2011-01-01"]
    from sklearn.metrics import roc_auc_score
    auc = roc_auc_score(m["regime"] == "TRENDING", m["next_abs"])
    assert 0.45 < auc < 0.56
