"""The newest day: it gets features and a prediction, but never enters training.

Also checks when build_all.py may skip the frozen model step.
"""
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "src" / "models"))
import build_all  # noqa: E402
import predict as pr  # noqa: E402
import sources  # noqa: E402
from features_v2 import FEATURE_COLS, HOURLY_FEATURES, build_features_v2, build_latest  # noqa: E402


@pytest.fixture(scope="module", params=["yfinance", "paid"])
def data(request):
    clean, cfg = ROOT / sources.get(request.param)["clean"], sources.get(request.param)
    if not (clean / "prices.parquet").exists():
        pytest.skip(f"no {request.param} data")
    return (pd.read_parquet(clean / "prices.parquet"),
            pd.read_csv(clean / "events.csv", parse_dates=["date"]),
            pd.read_parquet(clean / "prices_hourly.parquet"), cfg)


def test_latest_is_the_last_price_day_and_is_not_in_features_v2(data):
    prices, events, hourly, cfg = data
    latest = build_latest(prices, events, hourly, cfg["close_hour"], cfg["close_tz"])
    assert list(latest.columns) == ["date", "pair"] + FEATURE_COLS + HOURLY_FEATURES
    assert latest.notna().all().all()
    newest = prices.groupby("pair")["date"].max()
    assert latest.set_index("pair")["date"].to_dict() == newest.to_dict()
    both = build_features_v2(prices, events).merge(latest[["date", "pair"]], on=["date", "pair"])
    assert both.empty


def test_latest_equals_the_row_the_model_sees_once_the_label_is_known(data):
    """Pretend an earlier day is the newest: same features as in the full history."""
    prices, events, hourly, cfg = data
    v2 = build_features_v2(prices, events)
    day = sorted(v2["date"].unique())[-20]
    latest = build_latest(prices[prices["date"] <= day], events, hourly,
                          cfg["close_hour"], cfg["close_tz"])
    full = v2[v2["date"] == day].set_index("pair")[FEATURE_COLS]
    assert len(latest) == 3
    pd.testing.assert_frame_equal(latest.set_index("pair")[FEATURE_COLS], full,
                                  check_dtype=False, rtol=1e-9)


def test_predict_inputs_reach_the_newest_day():
    clean = ROOT / sources.get("paid")["clean"]
    if not (clean / "features_latest.parquet").exists():
        pytest.skip("no paid data")
    df = pr.load_inputs("paid")
    assert not df.duplicated(["date", "pair"]).any()
    assert df["date"].max() == pd.read_parquet(clean / "prices.parquet")["date"].max()


# ------------------------------------------- when the frozen run may be skipped
@pytest.mark.parametrize("files, expected", [
    ([], ["run"]),
    (["results"], ["run", "--force"]),
    (["results", "predictions"], ["run", "--force"]),    # the model file is missing
    (["results", "model"], ["run", "--force"]),
    (["results", "predictions", "model"], []),
])
def test_final_step_is_skipped_only_when_predictions_and_model_exist(
        tmp_path, monkeypatch, files, expected):
    paths = {"results": build_all.FINAL_RESULTS, "predictions": build_all.FINAL_PREDICTIONS,
             "model": build_all.FINAL_MODEL}
    for f in files:
        (tmp_path / paths[f]).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / paths[f]).write_text("x")
    monkeypatch.setattr(build_all, "ROOT", tmp_path)
    steps = build_all.final_model_steps()
    got = [] if not steps else ["run"] + [a for a in steps[0][1] if a == "--force"]
    assert got == expected


def test_build_and_predict_agree_on_the_model_path():
    assert ROOT / build_all.FINAL_MODEL == pr.model_path("paid")
