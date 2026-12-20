"""Load the saved direction model and predict prob_up for new rows.

The model file is written by final_test.py. It holds the fitted model, its
calibrator and the exact list of input columns, so predictions do not depend
on retraining.

In Python:
    from predict import load_model, predict
    bundle = load_model("data/paid/models/direction_v3.0.joblib")
    out = predict(bundle, frame)          # frame: date, pair and the input columns

From the repo folder (latest day of every pair):
    python src/models/predict.py --source paid
    python src/models/predict.py --source paid --all --out predictions/my_file.csv
"""
import argparse
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources  # noqa: E402
import walk_forward as wf  # noqa: E402
from direction import ROOT, load_features  # noqa: E402

MODEL_FILE = "direction_v3.0.joblib"


def model_path(source: str) -> Path:
    """data/paid/models/ for the paid source (kept out of git), models/ otherwise."""
    base = ROOT / "data" / "paid" / "models" if source == "paid" else ROOT / "models"
    return base / MODEL_FILE


def save_model(bundle: dict, path: Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path)
    return path


def load_model(path) -> dict:
    path = Path(path)
    if not path.exists():
        raise SystemExit(f"No model file at {path}. Run final_test.py first.")
    bundle = joblib.load(path)
    for key in ("model", "calibrator", "columns", "version"):
        if key not in bundle:
            raise SystemExit(f"{path.name} is not a direction model file (no '{key}').")
    return bundle


def predict(bundle: dict, frame: pd.DataFrame) -> pd.DataFrame:
    """date, pair, prob_up, model_version for every row of frame."""
    cols = bundle["columns"]
    missing = [c for c in cols if c not in frame.columns]
    if missing:
        raise ValueError(f"missing input columns: {missing}")
    X = frame[cols].replace([np.inf, -np.inf], np.nan)
    if X.isna().any().any():
        bad = X.columns[X.isna().any()].tolist()
        raise ValueError(f"empty values in input columns: {bad}")
    raw = bundle["model"].predict_proba(X)[:, 1]
    out = frame[["date", "pair"]].copy()
    out["prob_up"] = bundle["calibrator"].transform(raw)
    out["model_version"] = bundle["version"]
    return out.reset_index(drop=True)


def load_inputs(source: str) -> pd.DataFrame:
    """Features, regimes and (paid) hourly features for every day, including the
    newest one. That day has no next-day label yet, so it is not in features_v2
    and comes from features_latest.parquet (which already has the hourly columns)."""
    clean = ROOT / sources.get(source)["clean"]
    df = load_features(clean / "features_v2.parquet")
    df = wf.add_regimes(df, clean / "regimes_v0.csv")
    if source == "paid":
        df = wf.add_table(df, clean / "features_hourly_v2.parquet", "2100-01-01")
    latest_path = clean / "features_latest.parquet"
    if not latest_path.exists():
        print(f"warning: no {latest_path.name}, so the newest day is missing. "
              f"Run: python src/features_v2.py --source {source}")
        return df
    latest = pd.read_parquet(latest_path)
    latest.columns = [c.lower() for c in latest.columns]
    latest = wf.add_regimes(latest, clean / "regimes_v0.csv")
    df = pd.concat([df, latest], ignore_index=True)
    return (df.drop_duplicates(["date", "pair"], keep="first")
              .sort_values(["pair", "date"]).reset_index(drop=True))


if __name__ == "__main__":
    ap = sources.add_source_arg(argparse.ArgumentParser())
    ap.add_argument("--model", help="model file (default: the source's saved model)")
    ap.add_argument("--all", action="store_true", help="every day, not only the latest")
    ap.add_argument("--out", help="csv to write (default: print only)")
    a = ap.parse_args()

    bundle = load_model(a.model or model_path(a.source))
    df = load_inputs(a.source).dropna(subset=bundle["columns"])
    if not a.all:
        df = df[df["date"] == df.groupby("pair")["date"].transform("max")]
    out = predict(bundle, df)
    print(f"Model {bundle['version']} (trained to {bundle.get('trained_until', '?')}), "
          f"{len(out)} rows")
    out["prob_up"] = out["prob_up"].round(4)
    print(out.tail(10).to_string(index=False))
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        out.assign(date=out["date"].dt.strftime("%Y-%m-%d")).to_csv(a.out, index=False)
        print(f"Wrote {a.out}")
