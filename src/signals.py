"""Sprint 3 signal generator: predictions + regimes -> signals.csv and signals.json.

    python src/signals.py                       yfinance files -> signals/
    python src/signals.py --source paid         paid files     -> data/paid/signals/
    python src/signals.py --buy 0.56 --sell 0.44                Kur's final thresholds
    python src/signals.py --vol-filter          trade only if the expected edge beats the
                                                spread (adds expected_move and cost columns)

Inputs (shared file contracts):
  predictions_vN.csv  date, pair, prob_up, model_version     (Khatab)
  regimes_vN.csv      date, pair, regime, trend_strength     (Kur)
  events.csv          only with --hold-before-events         (Mahmoud)

No look-ahead: every input on row D is known at D's daily close, and the
signal is for the move from D's close to D+1's close.
"""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

import sources
from signal_schema import COLUMNS, DEFAULT_THRESHOLDS, FILTER_COLUMNS, rule, validate
from vol_filter import LAMBDA, add_filter_columns


def build_signals(predictions, regimes, buy=0.55, sell=0.45, events=None, prices=None):
    """One row per (date, pair) that has both a prediction and a regime.

    prices given -> volatility filter on (adds expected_move and cost columns).
    """
    p = predictions[["date", "pair", "prob_up", "model_version"]].copy()
    r = regimes[["date", "pair", "regime"]].copy()
    p["date"], r["date"] = pd.to_datetime(p["date"]), pd.to_datetime(r["date"])
    df = p.merge(r, on=["date", "pair"], how="left")
    no_regime = df["regime"].isna()
    if no_regime.any():
        print(f"warning: {no_regime.sum()} predictions have no regime and are left out")
        df = df[~no_regime]

    cols = COLUMNS
    if prices is None:
        df["signal"] = rule(df["prob_up"], df["regime"], buy, sell)
    else:
        df = add_filter_columns(df, prices)
        no_vol = df["expected_move"].isna()
        if no_vol.any():
            print(f"warning: {no_vol.sum()} rows have no volatility forecast and are left out")
            df = df[~no_vol]
        df["signal"] = rule(df["prob_up"], df["regime"], buy, sell, df["expected_move"], df["cost"])
        cols = COLUMNS + FILTER_COLUMNS

    if events is not None:
        # Optional, not adopted yet (schema question 4): stand aside the day
        # before a scheduled rate decision for either currency of the pair.
        e = events[(events["event_type"] == "rate_decision") & (events["days_until_event"] == 1)]
        flagged = set(zip(e["date"], e["currency"]))
        before = [(d, pair[:3]) in flagged or (d, pair[3:]) in flagged
                  for d, pair in zip(df["date"], df["pair"])]
        df.loc[before, "signal"] = "HOLD"

    df["date"] = df["date"].dt.strftime("%Y-%m-%d")
    return df[cols].sort_values(["date", "pair"]).reset_index(drop=True)


def write_signals(df, out_dir, regime_version, thresholds, source, vol_filter=None):
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_dir / "signals.csv", index=False)
    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": source,
        "model_version": ",".join(sorted(df["model_version"].unique())),
        "regime_version": regime_version,
        "thresholds": thresholds,
        **({"vol_filter": vol_filter} if vol_filter else {}),
        "signals": df.to_dict(orient="records"),
    }
    (out_dir / "signals.json").write_text(json.dumps(payload, indent=1), encoding="utf-8")
    return out_dir


def main():
    ap = sources.add_source_arg(argparse.ArgumentParser())
    ap.add_argument("--predictions", help="default: the source's predictions_v2 file")
    ap.add_argument("--regimes", help="default: the source's regimes file (sources.py)")
    ap.add_argument("--buy", type=float, default=DEFAULT_THRESHOLDS["buy"])
    ap.add_argument("--sell", type=float, default=DEFAULT_THRESHOLDS["sell"])
    ap.add_argument("--hold-before-events", action="store_true",
                    help="HOLD the day before a scheduled rate decision (not adopted yet)")
    ap.add_argument("--vol-filter", action="store_true",
                    help="HOLD when (2p - 1) * expected move does not beat the spread")
    ap.add_argument("--out", help="output folder (default: the source's signals folder)")
    a = ap.parse_args()
    cfg = sources.get(a.source)

    pred_path = Path(a.predictions or cfg["predictions"])
    reg_path = Path(a.regimes or sources.clean_path(a.source, cfg["regimes"]))
    for path, owner in [(pred_path, "Khatab: src/models/walk_forward.py"),
                        (reg_path, "Kur: python -m src.regime.rule_based")]:
        if not path.exists():
            raise SystemExit(f"missing {path} (made by {owner})")

    events = None
    if a.hold_before_events:
        events = pd.read_csv(sources.clean_path(a.source, "events.csv"), parse_dates=["date"])
    thresholds = {"buy": a.buy, "sell": a.sell}
    prices = None
    if a.vol_filter:
        prices = pd.read_parquet(sources.clean_path(a.source, "prices.parquet"))
    df = build_signals(pd.read_csv(pred_path), pd.read_csv(reg_path), a.buy, a.sell, events, prices)

    if not a.hold_before_events:          # the event rule is not part of rule 6
        errors = validate(df, thresholds)
        if errors:
            raise SystemExit("signals failed validation:\n  " + "\n  ".join(errors))

    version = re.search(r"regimes_(v\d+)", reg_path.name)
    vol_info = None
    if a.vol_filter:
        vol_info = {"method": f"EWMA volatility, lambda {LAMBDA}",
                    "rule": "BUY/SELL only if (2p - 1) * expected_move > cost",
                    "cost": "one full spread (Kur's spread table), fraction of price"}
    out = write_signals(df, a.out or cfg["signals"], version.group(1) if version else reg_path.stem,
                        thresholds, a.source, vol_info)
    print(f"wrote {out}/signals.csv and signals.json: {len(df)} rows, "
          f"{df['date'].min()} to {df['date'].max()}")
    print(df["signal"].value_counts().to_string())


if __name__ == "__main__":
    main()
