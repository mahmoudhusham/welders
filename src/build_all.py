"""One command for the whole pipeline: raw prices -> features -> models -> signals file.

    python src/build_all.py                          yfinance data (in git), data only
    python src/build_all.py --signals                ... and regimes, predictions, signals, mock bot
    python src/build_all.py --source paid --signals  the paid data (needs data/paid/raw); signals
                                                     come from the frozen model on 2023 onward
    python src/build_all.py --source paid --import-from D:/Forex_11_pairs --signals
                                                     copy the paid data from the USB first
    python src/build_all.py --download               re-download yfinance prices and the calendar

Each step is a separate script; the build stops at the first one that fails.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import sources  # noqa: E402


def data_steps(source):
    s = ["--source", source]
    if source == "paid":
        clean = [("clean paid daily + hourly -> data/paid/clean/", ["src/clean_paid.py"])]
    else:
        clean = [("clean daily prices      -> prices.parquet", ["src/clean.py"]),
                 ("clean hourly prices     -> prices_hourly.parquet", ["src/clean_hourly.py"])]
    return clean + [
        ("features v1             -> features_v1.parquet", ["src/features.py", *s]),
        ("event calendar          -> events.csv", ["src/events.py", *s]),
        ("features v2 + hourly    -> features_v2.parquet", ["src/features_v2.py", *s]),
        ("features v3 (v2 + new)  -> features_v3.parquet", ["src/features_v3.py", *s]),
        *([("extra-pair features     -> features_pairs_v3.parquet", ["src/features_pairs.py"])]
          if source == "paid" else []),
        ("validation tables", ["src/validate.py", *s]),
    ]


def signal_steps(source):
    cfg = sources.get(source)
    clean = cfg["clean"]
    regimes = f"{clean}/{cfg['regimes']}"
    walk = ["src/models/walk_forward.py", "--features", f"{clean}/features_v2.parquet",
            "--regimes", regimes]
    if source == "paid":   # hourly features cover the whole history only in the paid data
        walk += ["--hourly", f"{clean}/features_hourly_v2.parquet", "--label", "paid"]
    steps = [
        ("regimes v0 (Kur)        -> regimes_v0.csv",
         ["-m", "src.regime.rule_based", "--prices", f"{clean}/prices.parquet",
          "--out", f"{clean}/regimes_v0.csv"]),
        ("regimes v1, lagged H/L  -> regimes_v1.csv",
         ["-m", "src.regime.rule_based", "--prices", f"{clean}/prices.parquet",
          "--lag-high-low", "--out", f"{clean}/regimes_v1.csv"]),
        ("regimes v2, clustering  -> regimes_v2.csv",
         ["-m", "src.regime.cluster", "--source", source]),
        ("direction predictions   -> " + Path(cfg["predictions"]).name, walk),
    ]
    signals = ["src/signals.py", "--source", source, "--vol-filter", "--regimes", regimes]
    if source == "paid":
        steps += final_model_steps()
        signals += ["--predictions", FINAL_PREDICTIONS]
    steps += [
        ("signal generator        -> signals.csv / signals.json", signals),
        ("mock bot reads the file", ["src/mock_bot.py", f"{cfg['signals']}/signals.json"]),
    ]
    if source == "paid":   # the final signals exist for the paid data only
        steps.append(("final backtest          -> final_backtest.csv, robustness.csv",
                      ["-m", "src.backtest.analysis", "final"]))
    return steps


# The frozen direction model, scored once on the test period (2023 on, paid data only).
FINAL_PREDICTIONS = "predictions/predictions_final_paid.csv"
FINAL_RESULTS = "reports/final_test_results_paid.csv"
FINAL_MODEL = "data/paid/models/direction_v3.0.joblib"   # read by src/models/predict.py


def final_model_steps():
    """The final signals come from the frozen model's test-period predictions.

    final_test.py refuses a second run once its results file exists, so that
    the test period cannot be used for tuning. So: predictions AND the saved
    model already here -> reuse them; results here but one of those missing ->
    reproduce the SAME frozen run (--force, nothing is changed or tuned);
    no results -> first run.
    """
    name = "final direction model   -> " + Path(FINAL_PREDICTIONS).name
    if (ROOT / FINAL_PREDICTIONS).exists() and (ROOT / FINAL_MODEL).exists():
        print(f"skip    {name}  (already made; the test period is scored once)")
        return []
    args = ["src/models/final_test.py", "--source", "paid"]
    if (ROOT / FINAL_RESULTS).exists():
        args.append("--force")
    return [(name, args)]


def run(name, args):
    start = time.time()
    result = subprocess.run([sys.executable, *args], cwd=ROOT, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"FAILED  {name}\n{result.stdout}\n{result.stderr}")
        sys.exit(1)
    print(f"ok      {name}  ({time.time() - start:.1f}s)")
    return result.stdout


if __name__ == "__main__":
    ap = sources.add_source_arg(argparse.ArgumentParser())
    ap.add_argument("--signals", action="store_true", help="also run regimes, model, signals, mock bot")
    ap.add_argument("--download", action="store_true", help="re-download yfinance prices and calendar")
    ap.add_argument("--import-from", help="copy the paid data from this folder (the USB stick) first")
    a = ap.parse_args()

    steps = []
    if a.download:
        steps += [("download daily prices", ["src/download.py"]),
                  ("download hourly prices", ["src/download_hourly.py"]),
                  ("fetch economic calendar", ["src/fetch_calendar.py"])]
    if a.import_from:
        steps += [("import paid data from " + a.import_from, ["src/import_paid.py", "--from", a.import_from])]
    if a.source == "paid" and not a.import_from and not (ROOT / "data/paid/raw/1d").exists():
        sys.exit("no paid data in data/paid/raw. Add --import-from <folder on the USB stick>.")
    steps += data_steps(a.source)
    if a.signals:
        steps += signal_steps(a.source)

    last = ""
    for name, args in steps:
        last = run(name, args)
    if a.signals:
        print("\n" + last.strip())
    print(f"\nDone ({a.source}). Run 'python -m pytest' to check for look-ahead.")
