"""Does the volatility filter help? Backtest 2020-2022 with and without it.

    python src/check_vol_filter.py        -> reports/vol_filter_check.csv

Uses the walk-forward predictions (2020-2022, never the 2023+ test years) and
Kur's backtester with his spreads. Lower thresholds are included because at
0.55/0.45 the model is already confident enough that the filter rarely bites.
Only a check: it does NOT choose the thresholds (that is Kur's analysis).
"""
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sources  # noqa: E402
from backtest.backtester import run_backtest  # noqa: E402
from signals import build_signals  # noqa: E402

RUNS = [("yfinance", "data/clean", "predictions/predictions_v2.csv"),
        ("paid", "data/paid/clean", "predictions/predictions_v2_paid.csv")]
THRESHOLDS = [(0.55, 0.45), (0.52, 0.48), (0.505, 0.495)]


def main():
    rows = []
    for source, clean, pred_path in RUNS:
        if not Path(pred_path).exists():
            print(f"skip {source}: no {pred_path}")
            continue
        prices = pd.read_parquet(f"{clean}/prices.parquet")
        regs = pd.read_csv(f"{clean}/{sources.get(source)['regimes']}")
        preds = pd.read_csv(pred_path)
        window = prices[(prices["date"] >= "2020-01-01") & (prices["date"] <= "2022-12-31")]
        for buy, sell in THRESHOLDS:
            for vol_filter in [False, True]:
                s = build_signals(preds, regs, buy, sell, prices=prices if vol_filter else None)
                s["date"] = pd.to_datetime(s["date"])
                res, _ = run_backtest(window, s[["date", "pair", "signal", "prob_up"]], "check")
                port = next(r for r in res if r["pair"] == "ALL")
                rows.append({"source": source, "buy": buy, "sell": sell, "vol_filter": vol_filter,
                             "days_in_market": int((s["signal"] != "HOLD").sum()),
                             "trades": port["n_trades"],
                             "net_return": round(port["total_return"], 4),
                             "sharpe": round(port["sharpe"], 2)})
    table = pd.DataFrame(rows)
    table.to_csv("reports/vol_filter_check.csv", index=False)
    print(table.to_string(index=False))


if __name__ == "__main__":
    main()
