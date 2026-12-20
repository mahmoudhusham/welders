"""Final test run of the frozen direction model.

The model and its settings are fixed in FROZEN. It is trained once on all data
up to VAL_END and predicts every day after it (the test period). The fitted
model is saved so predict.py can use it without retraining. The test period is
scored a single time: once the results file exists, the script refuses to run
again unless --force is given.

Run from the repo folder:
    python src/models/final_test.py --source paid
    python src/models/final_test.py --source paid --force --log   (reproduce, and log it)
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources  # noqa: E402
import walk_forward as wf  # noqa: E402
from direction import (LABEL, ROOT, SEED, TRAIN_END, VAL_END, add_log_arg,  # noqa: E402
                       log_experiment, set_logging)
from predict import model_path, predict, save_model  # noqa: E402

FROZEN = {
    "model": "logistic_regression",
    "C_tuned_before": "2020-01-01",
    "calibration": "sigmoid on the latest 20% of training dates",
    "train_end": VAL_END,
    "inputs": "features_v2 + regimes_v0 (+ hourly features for the paid source)",
}
MODEL_VERSION = "v3.0"
NO_CUT = "2100-01-01"


def split(df: pd.DataFrame, val_end: str):
    """Development rows (up to val_end) and test rows (after it)."""
    cut = pd.Timestamp(val_end)
    return df[df["date"] <= cut].copy(), df[df["date"] > cut].copy()


def fit_frozen(dev: pd.DataFrame, cols: list, C: float, calib_frac: float = 0.2):
    """Train the frozen model on dev and fit its calibrator on the latest slice."""
    dates = np.sort(dev["date"].unique())
    cut = dates[int(len(dates) * (1 - calib_frac))]
    fit, cal = dev[dev["date"] < cut], dev[dev["date"] >= cut]
    model = wf.build_registry(C)[FROZEN["model"]]()
    model.fit(fit[cols], fit[LABEL])
    calibrator = wf.PlattCalibrator().fit(model.predict_proba(cal[cols])[:, 1], cal[LABEL])
    return model, calibrator


def score_test(dev: pd.DataFrame, test: pd.DataFrame, prob_cal, prob_raw,
               seed: int = SEED) -> pd.DataFrame:
    """Model and baselines on the same test rows."""
    y = test[LABEL].to_numpy()
    rows = []
    for name, p in wf.baseline_predictions(len(y), test["_yesterday"],
                                           np.random.default_rng(seed)).items():
        m = wf.score(y, p.astype(float))
        rows.append({"model": name, "probs": "baseline",
                     **{k: m[k] for k in ("accuracy", "balanced_acc", "f1")}})
    m = wf.score(y, np.full(len(y), dev[LABEL].mean()))
    rows.append({"model": "base_rate", "probs": "baseline",
                 **{k: m[k] for k in ("brier", "log_loss")}})
    for kind, p in (("raw", prob_raw), ("calibrated", prob_cal)):
        rows.append({"model": FROZEN["model"], "probs": kind, **wf.score(y, p)})
    table = pd.DataFrame(rows).set_index(["model", "probs"]).round(4)
    return table[["accuracy", "balanced_acc", "f1", "auc", "brier", "log_loss"]]


def by_pair(test: pd.DataFrame, prob_cal) -> pd.DataFrame:
    t = test[["pair", LABEL]].copy()
    t["p"] = prob_cal
    rows = []
    for pair, g in t.groupby("pair"):
        m = wf.score(g[LABEL], g["p"])
        rows.append({"pair": pair, "rows": len(g), "up_share": round(g[LABEL].mean(), 4),
                     **{k: round(m[k], 4) for k in ("accuracy", "auc", "log_loss")}})
    return pd.DataFrame(rows)


def main(source: str, force: bool):
    cfg = sources.get(source)
    clean = ROOT / cfg["clean"]
    suffix = "_paid" if source == "paid" else ""
    results_path = ROOT / "reports" / f"final_test_results{suffix}.csv"
    if results_path.exists() and not force:
        raise SystemExit(f"{results_path.name} already exists: the test period has been "
                         "scored. Rerunning would turn it into a tuning set. "
                         "Use --force only to reproduce the same run.")

    hourly = clean / "features_hourly_v2.parquet" if source == "paid" else None
    df, cols = wf.prepare(clean / "features_v2.parquet", clean / "regimes_v0.csv",
                          NO_CUT, hourly)
    dev, test = split(df, VAL_END)
    if test.empty:
        raise SystemExit("No rows after the end of the evaluation period.")

    eval_start = pd.Timestamp(TRAIN_END) + pd.Timedelta(days=1)
    C = wf.tune_logistic_C(df, cols, eval_start)
    model, calibrator = fit_frozen(dev, cols, C)
    bundle = {"model": model, "calibrator": calibrator, "columns": cols, "C": C,
              "version": MODEL_VERSION, "source": source, "frozen": FROZEN,
              "trained_from": str(dev["date"].min().date()), "trained_until": VAL_END}
    saved = save_model(bundle, model_path(source))
    prob_raw = model.predict_proba(test[cols])[:, 1]
    prob_cal = predict(bundle, test)["prob_up"].to_numpy()

    table = score_test(dev, test, prob_cal, prob_raw)
    pairs = by_pair(test, prob_cal)
    start, end = test["date"].min().date(), test["date"].max().date()
    n_train = int((dev["date"] < eval_start).sum())
    print(f"Frozen model  : {FROZEN['model']}, C = {C} (tuned on data before "
          f"{eval_start.date()}), trained on {dev['date'].min().date()} to {VAL_END}")
    print(f"Inputs        : {len(cols)} columns")
    print(f"Rows          : training {n_train}, evaluation {len(dev) - n_train}, "
          f"test {len(test)}")
    print(f"Test period   : {start} to {end}, scored once")
    print(f"Model saved   : {saved.relative_to(ROOT)}\n")
    print(table.to_string(), "\n")
    print(pairs.to_string(index=False), "\n")

    band = wf.auc_noise_band(len(test))
    auc = table.loc[(FROZEN["model"], "calibrated"), "auc"]
    bar = table.loc[("base_rate", "baseline"), "log_loss"]
    ll = table.loc[(FROZEN["model"], "calibrated"), "log_loss"]
    edge = ll < bar and auc > 0.5 + band
    print(f"Edge over the base rate: {'yes' if edge else 'no'} "
          f"(log loss {ll:.4f} vs {bar:.4f}, AUC {auc:.4f}, noise band +/- {band:.3f})")

    results_path.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(results_path)
    pairs.to_csv(ROOT / "reports" / f"final_test_by_pair{suffix}.csv", index=False)

    out = test[["date", "pair"]].copy()
    out["prob_up"] = np.round(prob_cal, 4)
    out["model_version"] = MODEL_VERSION
    out["date"] = out["date"].dt.strftime("%Y-%m-%d")
    pred_path = ROOT / "predictions" / f"predictions_final{suffix}.csv"
    pred_path.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(pred_path, index=False)
    print(f"Wrote {pred_path.relative_to(ROOT)} ({len(out)} rows, test period only)")

    m = table.loc[(FROZEN["model"], "calibrated")]
    log_experiment({
        "time": datetime.now().strftime("%Y-%m-%d %H:%M"), "data": source,
        "model": f"{FROZEN['model']}_final_test", "features": json.dumps(cols),
        "settings": f"C={C}, frozen {MODEL_VERSION}",
        "split": f"train ..{VAL_END}, test {start}..{end}",
        **{f"val_{k}": round(float(m[k]), 4) for k in m.index}})


if __name__ == "__main__":
    ap = sources.add_source_arg(argparse.ArgumentParser())
    ap.add_argument("--force", action="store_true",
                    help="overwrite an existing final run (reproduce only)")
    a = add_log_arg(ap).parse_args()
    set_logging(a.log)
    main(a.source, a.force)
