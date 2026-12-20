"""Signal generator, schema validation and mock bot (Sprint 3 tasks 1 and 2)."""
import io
import json

import pandas as pd
import pytest

from mock_bot import read_signals, run
from signal_schema import COLUMNS, rule, validate
from signals import build_signals, write_signals

TH = {"buy": 0.55, "sell": 0.45}


def toy_inputs():
    """10 rows that hit every branch of the rule, including the exact thresholds."""
    days = pd.bdate_range("2021-03-01", periods=5).strftime("%Y-%m-%d")
    rows = [  # date, pair, prob_up, regime, expected
        (days[0], "EURUSD", 0.60, "TRENDING", "BUY"),
        (days[0], "GBPUSD", 0.55, "TRENDING", "BUY"),     # exactly the buy threshold
        (days[1], "EURUSD", 0.40, "TRENDING", "SELL"),
        (days[1], "GBPUSD", 0.45, "TRENDING", "SELL"),    # exactly the sell threshold
        (days[2], "EURUSD", 0.60, "RANGING", "HOLD"),     # strong signal, wrong regime
        (days[2], "GBPUSD", 0.40, "RANGING", "HOLD"),
        (days[3], "EURUSD", 0.50, "TRENDING", "HOLD"),    # no conviction
        (days[3], "USDJPY", 0.549, "TRENDING", "HOLD"),
        (days[4], "EURUSD", 0.451, "TRENDING", "HOLD"),
        (days[4], "USDJPY", 0.70, "TRENDING", "BUY"),
    ]
    t = pd.DataFrame(rows, columns=["date", "pair", "prob_up", "regime", "expected"])
    pred = t[["date", "pair", "prob_up"]].assign(model_version="v2.0")
    reg = t[["date", "pair", "regime"]].assign(trend_strength=30.0)
    return pred, reg, t


def test_rule_gives_the_expected_signal_on_every_toy_row():
    pred, reg, t = toy_inputs()
    out = build_signals(pred, reg, **TH)
    merged = out.merge(t[["date", "pair", "expected"]], on=["date", "pair"])
    assert (merged["signal"] == merged["expected"]).all()
    assert rule(0.55, "TRENDING", 0.55, 0.45) == "BUY" and rule(0.9, "RANGING", 0.55, 0.45) == "HOLD"


def test_output_follows_the_schema():
    pred, reg, _ = toy_inputs()
    out = build_signals(pred, reg, **TH)
    assert list(out.columns) == COLUMNS
    assert validate(out, TH) == []


def test_prediction_without_regime_is_left_out():
    pred, reg, _ = toy_inputs()
    out = build_signals(pred, reg.iloc[1:], **TH)
    assert len(out) == len(pred) - 1


def test_hold_before_events_turns_the_day_before_a_decision_into_hold():
    pred, reg, _ = toy_inputs()
    events = pd.DataFrame({"date": pd.to_datetime(["2021-03-01"]), "currency": ["EUR"],
                           "event_type": ["rate_decision"], "days_until_event": [1]})
    out = build_signals(pred, reg, events=events, **TH).set_index(["date", "pair"])
    assert out.loc[("2021-03-01", "EURUSD"), "signal"] == "HOLD"     # EUR decision tomorrow
    assert out.loc[("2021-03-01", "GBPUSD"), "signal"] == "BUY"      # GBPUSD has no EUR


@pytest.mark.parametrize("break_it, message", [
    (lambda d: d.drop(columns="regime"), "columns"),
    (lambda d: d.assign(prob_up=d["prob_up"].where(d.index != 0)), "missing"),
    (lambda d: d.assign(signal=d["signal"].replace("HOLD", "WAIT")), "signal: values"),
    (lambda d: d.assign(pair=d["pair"].replace("EURUSD", "EURGBP")), "pair: values"),
    (lambda d: d.assign(prob_up=d["prob_up"] + 1), "prob_up"),
    (lambda d: pd.concat([d, d.iloc[[0]]], ignore_index=True), "duplicate"),
    (lambda d: d.assign(signal="BUY"), "do not follow the rule"),
    (lambda d: d.assign(date="2021-03-06"), "weekend"),
    (lambda d: d.iloc[::-1].reset_index(drop=True), "sorted"),
])
def test_validation_catches_each_broken_rule(break_it, message):
    pred, reg, _ = toy_inputs()
    good = build_signals(pred, reg, **TH)
    errors = validate(break_it(good.copy()), TH)
    assert any(message in e for e in errors), errors


def test_mock_bot_accepts_a_good_file_and_rejects_a_bad_one(tmp_path):
    pred, reg, _ = toy_inputs()
    write_signals(build_signals(pred, reg, **TH), tmp_path, "v0", TH, "test")
    buf = io.StringIO()
    assert run(tmp_path / "signals.json", out=buf) == 0
    assert "USDJPY  BUY" in buf.getvalue()

    payload = json.loads((tmp_path / "signals.json").read_text())
    payload["signals"][0]["signal"] = "SELL"           # breaks the rule
    (tmp_path / "bad.json").write_text(json.dumps(payload))
    assert run(tmp_path / "bad.json", out=io.StringIO()) == 1


def test_json_and_csv_hold_the_same_signals(tmp_path):
    pred, reg, _ = toy_inputs()
    write_signals(build_signals(pred, reg, **TH), tmp_path, "v0", TH, "test")
    from_json, th, meta = read_signals(tmp_path / "signals.json")
    from_csv, _, _ = read_signals(tmp_path / "signals.csv")
    pd.testing.assert_frame_equal(from_json, from_csv, check_dtype=False)
    assert th == TH and meta["regime_version"] == "v0"


def test_the_committed_signals_file_is_valid():
    df, th, _ = read_signals("signals/signals.json")
    assert validate(df, th) == []
    assert df["date"].max() <= "2022-12-31"          # the test period stays untouched
