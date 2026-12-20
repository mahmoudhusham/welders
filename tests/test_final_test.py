"""Tests for the frozen final test run.

Run from the repo folder:
    python -m pytest tests/test_final_test.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "models"))
import final_test as ft  # noqa: E402


def make_df(n_days=1200):
    rng = np.random.default_rng(3)
    dates = pd.bdate_range("2016-01-01", periods=n_days)
    rows = []
    for pair in ["EURUSD", "USDJPY"]:
        f = rng.normal(size=n_days)
        y = (f + rng.normal(scale=2.0, size=n_days) > 0).astype(int)
        rows.append(pd.DataFrame({"date": dates, "pair": pair, "f1": f,
                                  "_yesterday": rng.integers(0, 2, n_days),
                                  "next_day_up": y}))
    return pd.concat(rows, ignore_index=True)


def test_split_keeps_test_rows_after_the_cut():
    dev, test = ft.split(make_df(), "2018-12-31")
    assert dev.date.max() <= pd.Timestamp("2018-12-31")
    assert test.date.min() > pd.Timestamp("2018-12-31")
    assert len(dev) + len(test) == len(make_df())


def test_frozen_model_never_sees_test_rows():
    df = make_df()
    dev, test = ft.split(df, "2018-12-31")
    test = test.copy()
    test["next_day_up"] = 1 - test["next_day_up"]  # flipping test labels must change nothing
    model, cal = ft.fit_frozen(dev, ["f1"], C=1.0)
    model2, cal2 = ft.fit_frozen(dev, ["f1"], C=1.0)
    p1 = cal.transform(model.predict_proba(test[["f1"]])[:, 1])
    p2 = cal2.transform(model2.predict_proba(test[["f1"]])[:, 1])
    assert np.allclose(p1, p2)
    assert ((p1 >= 0) & (p1 <= 1)).all()


def test_score_table_has_model_and_baselines_on_the_same_rows():
    df = make_df()
    dev, test = ft.split(df, "2018-12-31")
    model, cal = ft.fit_frozen(dev, ["f1"], C=1.0)
    raw = model.predict_proba(test[["f1"]])[:, 1]
    table = ft.score_test(dev, test, cal.transform(raw), raw)
    for name in ("always_up", "repeat_yesterday", "coin_flip", "base_rate"):
        assert (name, "baseline") in table.index
    assert ("logistic_regression", "calibrated") in table.index
    assert table.loc[("logistic_regression", "raw"), "auc"] > 0.5  # signal in f1 is found


def test_by_pair_covers_every_pair():
    df = make_df()
    dev, test = ft.split(df, "2018-12-31")
    pairs = ft.by_pair(test, np.full(len(test), 0.5))
    assert sorted(pairs.pair) == ["EURUSD", "USDJPY"]
    assert pairs.rows.sum() == len(test)


def test_refuses_to_score_the_test_period_twice(tmp_path, monkeypatch):
    reports = tmp_path / "reports"
    reports.mkdir()
    (reports / "final_test_results_paid.csv").write_text("done")
    monkeypatch.setattr(ft, "ROOT", tmp_path)
    with pytest.raises(SystemExit, match="already exists"):
        ft.main("paid", force=False)
