"""A pretend trading bot: reads the signals file, checks it, prints what it would do.

    python src/mock_bot.py                              signals/signals.json
    python src/mock_bot.py data/paid/signals/signals.json
    python src/mock_bot.py signals/signals.csv --date 2022-06-15

Educational only. It places no orders and connects to nothing. A real bot
would refuse to trade on a file that fails validation, and so does this one
(exit code 1).
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from signal_schema import COLUMNS, DEFAULT_THRESHOLDS, validate

ACTION = {"BUY": "go long ", "SELL": "go short", "HOLD": "stay flat"}


def read_signals(path):
    """Returns (signals table, thresholds) from a .json or .csv signals file."""
    path = Path(path)
    if path.suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        missing = {"signals", "thresholds"} - set(payload)
        if missing:
            raise ValueError(f"json is missing {sorted(missing)}")
        df = pd.DataFrame(payload["signals"])
        df = df[[c for c in COLUMNS if c in df.columns] + [c for c in df.columns if c not in COLUMNS]]
        return df, payload["thresholds"], payload
    return pd.read_csv(path, dtype={"date": str}), DEFAULT_THRESHOLDS, {}


def run(path, day=None, out=sys.stdout):
    df, thresholds, meta = read_signals(path)
    errors = validate(df, thresholds)
    if errors:
        print(f"REJECTED {path}:", *errors, sep="\n  ", file=out)
        return 1

    print(f"Signals file OK: {path}", file=out)
    if meta:
        print(f"  generated {meta.get('generated_at')}  source {meta.get('source')}  "
              f"model {meta.get('model_version')}  regime {meta.get('regime_version')}", file=out)
    print(f"  {len(df)} rows, {df['date'].min()} to {df['date'].max()}, thresholds {thresholds}", file=out)
    counts = df["signal"].value_counts()
    print("  " + "  ".join(f"{s} {counts.get(s, 0)}" for s in ["BUY", "SELL", "HOLD"]), file=out)

    day = day or df["date"].max()
    today = df[df["date"] == day]
    if today.empty:
        print(f"\nNo signals for {day}.", file=out)
        return 0
    print(f"\nOrders for the close of {day} (held until the next close):", file=out)
    for row in today.itertuples():
        extra = ""
        if "expected_move" in today.columns:
            extra = f"  exp. move {row.expected_move:.2%}  cost {row.cost:.3%}"
        print(f"  {row.pair}  {row.signal:<4}  -> {ACTION[row.signal]}   "
              f"prob_up {row.prob_up:.3f}  regime {row.regime}{extra}", file=out)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("path", nargs="?", default="signals/signals.json")
    ap.add_argument("--date", help="show the orders for this date (default: the latest)")
    a = ap.parse_args()
    sys.exit(run(a.path, a.date))
