"""Tests for the saved model, predict() and the --log switch.

Run from the repo folder:
    python -m pytest tests/test_predict.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "models"))
import direction  # noqa: E402
import final_test as ft  # noqa: E402
import predict as pr  # noqa: E402


def fitted_bundle():
    rng = np.random.default_rng(5)
    dates = pd.bdate_range("2016-01-01", periods=800)
    f = rng.normal(size=len(dates))
    df = pd.DataFrame({"date": dates, "pair": "EURUSD", "f1": f,
                       "next_day_up": (f + rng.normal(scale=2.0, size=len(dates)) > 0).astype(int)})
    model, cal = ft.fit_frozen(df, ["f1"], C=1.0)
    return {"model": model, "calibrator": cal, "columns": ["f1"], "version": "v-test"}, df


def test_saved_model_gives_the_same_predictions(tmp_path):
    bundle, df = fitted_bundle()
    path = pr.save_model(bundle, tmp_path / "m.joblib")
    before = pr.predict(bundle, df)
    after = pr.predict(pr.load_model(path), df)
    pd.testing.assert_frame_equal(before, after)
    assert list(after.columns) == ["date", "pair", "prob_up", "model_version"]
    assert after.prob_up.between(0, 1).all()
    assert (after.model_version == "v-test").all()


def test_predict_refuses_missing_or_empty_inputs():
    bundle, df = fitted_bundle()
    with pytest.raises(ValueError, match="missing input columns"):
        pr.predict(bundle, df.drop(columns="f1"))
    bad = df.copy()
    bad.loc[3, "f1"] = np.nan
    with pytest.raises(ValueError, match="empty values"):
        pr.predict(bundle, bad)


def test_load_model_rejects_other_files(tmp_path):
    with pytest.raises(SystemExit, match="No model file"):
        pr.load_model(tmp_path / "missing.joblib")
    import joblib
    joblib.dump({"something": 1}, tmp_path / "other.joblib")
    with pytest.raises(SystemExit, match="not a direction model file"):
        pr.load_model(tmp_path / "other.joblib")


def test_nothing_is_written_to_reports_without_log(tmp_path, monkeypatch):
    log = tmp_path / "experiment_log.csv"
    monkeypatch.setattr(direction, "LOG_PATH", log)
    table = pd.DataFrame({"a": [1]})

    direction.set_logging(False)
    direction.log_experiment({"model": "x"})
    direction.save_report(table, tmp_path / "t.csv")
    assert not log.exists() and not (tmp_path / "t.csv").exists()

    direction.set_logging(True)
    try:
        direction.log_experiment({"model": "x"})
        direction.save_report(table, tmp_path / "t.csv")
    finally:
        direction.set_logging(False)
    assert log.exists() and (tmp_path / "t.csv").exists()
