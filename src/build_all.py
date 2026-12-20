"""One command for the whole pipeline: raw prices -> features -> models -> signals file.

    python src/build_all.py                          yfinance data (in git), data only
    python src/build_all.py --signals                ... and regimes, predictions, signals, mock bot
    python src/build_all.py --source paid --signals  the paid data (needs data/paid/raw)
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
        ("validation tables", ["src/validate.py", *s]),
    ]


def signal_steps(source):
    cfg = sources.get(source)
    clean = cfg["clean"]
    walk = ["src/models/walk_forward.py", "--features", f"{clean}/features_v2.parquet",
            "--regimes", f"{clean}/regimes_v0.csv"]
    if source == "paid":   # hourly features cover the whole history only in the paid data
        walk += ["--hourly", f"{clean}/features_hourly_v2.parquet", "--label", "paid"]
    return [
        ("regimes (Kur)           -> regimes_v0.csv",
         ["-m", "src.regime.rule_based", "--prices", f"{clean}/prices.parquet",
          "--out", f"{clean}/regimes_v0.csv"]),
        ("predictions (Khatab)    -> " + Path(cfg["predictions"]).name, walk),
        ("signal generator        -> signals.csv / signals.json", ["src/signals.py", "--source", source]),
        ("mock bot reads the file", ["src/mock_bot.py", f"{cfg['signals']}/signals.json"]),
    ]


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
