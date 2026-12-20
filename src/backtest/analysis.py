"""Threshold analysis (Sprint 2) and final backtest with robustness checks (Sprint 3).

    python -m src.backtest.analysis thresholds     2020-2022, both sources
    python -m src.backtest.analysis final          2023 on, the real paid signals file

thresholds -> reports/threshold_analysis.csv
final      -> reports/final_backtest.csv, reports/robustness.csv and figures
              (figures from paid data go to data/paid/reports/, not in git)

Rules of the game:
- Thresholds are studied on 2020-2022 only. The test period is used once, with the
  signals exactly as they were exported. Nothing is tuned on it.
- Costs are Kur's per-pair spreads (the paid data has no bid/ask), paid on every
  position change. Overnight financing (swap) is NOT included.
"""
import argparse
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import sources  # noqa: E402
from backtest.backtester import DEFAULT_SPREAD_PIPS, run_backtest  # noqa: E402
from backtest.signal_rules import buy_and_hold_signals, random_signals  # noqa: E402
from regime.plot_regime import plot_regime  # noqa: E402
from signals import build_signals  # noqa: E402

EVAL = ("2020-01-01", "2022-12-31")
GRID = [0.505, 0.51, 0.52, 0.53, 0.54, 0.55, 0.56]
REPORTS = Path("reports")
PAID_FIGURES = Path("data/paid/reports")


# -------------------------------------------------------------- helpers
def bootstrap_ci(net, block=20, n=2000, seed=0):
    """95% interval of the yearly net return: resample blocks of 20 days with replacement."""
    x = np.asarray(net, dtype=float)
    if not np.any(x):
        return 0.0, 0.0
    rng = np.random.default_rng(seed)
    k = int(np.ceil(len(x) / block))
    starts = rng.integers(0, len(x) - block + 1, size=(n, k))
    idx = (starts[:, :, None] + np.arange(block)).reshape(n, -1)[:, :len(x)]
    low, high = np.percentile(x[idx].mean(axis=1) * 252, [2.5, 97.5])
    return float(low), float(high)


def spreads(multiplier=1.0):
    return {p: v * multiplier for p, v in DEFAULT_SPREAD_PIPS.items()}


def backtest(prices, signals, multiplier=1.0):
    """Returns (row per pair + ALL, daily frames)."""
    s = signals[["date", "pair", "signal"]].copy()
    s["date"] = pd.to_datetime(s["date"])
    rows, daily = run_backtest(prices, s, "x", spreads(multiplier))
    return pd.DataFrame(rows).drop(columns="strategy").set_index("pair"), daily


def summary(prices, signals, multiplier=1.0):
    """One portfolio row: equal weight in the 3 pairs."""
    res, daily = backtest(prices, signals, multiplier)
    a = res.loc["ALL"]
    low, high = bootstrap_ci(daily["ALL"]["net"])
    pairs = [p for p in daily if p != "ALL"]
    return {"days_in_market": int((signals["signal"] != "HOLD").sum()),
            "trades": int(a["n_trades"]),
            "gross": round(float(np.mean([daily[p]["gross"].sum() for p in pairs])), 4),
            "cost": round(float(np.mean([daily[p]["cost"].sum() for p in pairs])), 4),
            "net_return": round(a["total_return"], 4), "sharpe": round(a["sharpe"], 2),
            "max_drawdown": round(a["max_drawdown"], 4),
            "ci_low": round(low, 4), "ci_high": round(high, 4)}


def window(prices, start, end):
    return prices[prices["date"].between(start, end)]


def load(source, regimes=None):
    cfg = sources.get(source)
    return (pd.read_parquet(sources.clean_path(source, "prices.parquet")),
            pd.read_csv(cfg["predictions"]),
            pd.read_csv(sources.clean_path(source, regimes or cfg["regimes"])))


# ------------------------------------------------- Sprint 2: thresholds
def thresholds():
    rows = []
    for source in ["yfinance", "paid"]:
        if not sources.clean_path(source, "prices.parquet").exists():
            print(f"skip {source}: no data")
            continue
        prices, preds, main_reg = load(source)
        v2 = load(source, "regimes_v2.csv")[2]
        filters = {"none": main_reg.assign(regime="TRENDING"), "ADX": main_reg, "cluster v2": v2}
        px = window(prices, *EVAL)
        for buy in GRID:
            for name, reg in filters.items():
                for vol in [False, True]:
                    s = build_signals(preds, reg, buy, round(1 - buy, 3),
                                      prices=prices if vol else None)
                    rows.append({"source": source, "buy": buy, "sell": round(1 - buy, 3),
                                 "regime_filter": name, "vol_filter": vol, **summary(px, s)})
    table = pd.DataFrame(rows)
    table.to_csv(REPORTS / "threshold_analysis.csv", index=False)
    show = table[(table["regime_filter"] == "ADX") & table["vol_filter"]]
    print(show.drop(columns=["regime_filter", "vol_filter"]).to_string(index=False))
    clear = table[(table["ci_low"] > 0) & (table["trades"] > 0)]
    print(f"\n{len(table)} settings tried; {len(clear)} have a yearly return clearly above 0 "
          f"(about {0.025 * len(table):.0f} expected by luck alone)")
    if len(clear):
        print(clear.to_string(index=False))
    return table


# ------------------------------------------ Sprint 3: final + robustness
def event_days(events, signals):
    """True where a rate decision or US jobs report for either currency is on the next
    weekday: the position opened at D's close is then held through the event."""
    e = events[events["days_until_event"] == 1]
    flagged = set(zip(pd.to_datetime(e["date"]), e["currency"]))
    return np.array([(d, p[:3]) in flagged or (d, p[3:]) in flagged
                     for d, p in zip(pd.to_datetime(signals["date"]), signals["pair"])])


def only(signals, keep):
    """Same signals, HOLD wherever keep is False."""
    return signals.assign(signal=np.where(keep, signals["signal"], "HOLD"))


def robustness(prices, signals, events, label):
    """Double costs, by year, by pair, event days against normal days."""
    base = {"signals": label}
    rows = [{**base, "check": "base", "slice": "all", **summary(prices, signals)},
            {**base, "check": "double costs", "slice": "all", **summary(prices, signals, 2.0)}]
    years = pd.to_datetime(signals["date"]).dt.year
    for year in sorted(years.unique()):
        rows.append({**base, "check": "by year", "slice": str(year),
                     **summary(window(prices, f"{year}-01-01", f"{year}-12-31"),
                               signals[years == year])})
    for pair in sorted(signals["pair"].unique()):
        rows.append({**base, "check": "by pair", "slice": pair,
                     **summary(prices, signals[signals["pair"] == pair])})
    ev = event_days(events, signals)
    rows.append({**base, "check": "events", "slice": "only positions held into an event",
                 **summary(prices, only(signals, ev))})
    rows.append({**base, "check": "events", "slice": "no positions held into an event",
                 **summary(prices, only(signals, ~ev))})
    return rows


def equity_figure(curves, title, path):
    fig, (a, b) = plt.subplots(2, 1, figsize=(10, 6), sharex=True, height_ratios=[2, 1])
    for name, net in curves.items():
        eq = (1 + net).cumprod()
        a.plot(eq.index, eq, lw=1.4, label=name)
        b.plot(eq.index, 100 * (eq / eq.cummax() - 1), lw=1.1)
    a.set_title(title)
    a.set_ylabel("equity (start = 1)")
    a.legend(fontsize=8)
    b.set_ylabel("drawdown %")
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def final():
    prices, preds, reg = load("paid")
    events = pd.read_csv(sources.clean_path("paid", "events.csv"))
    signals = pd.read_csv(Path(sources.get("paid")["signals"]) / "signals.csv")
    start = signals["date"].min()
    px = prices[prices["date"] >= start]
    strategies = {"final signals": signals, "buy and hold": buy_and_hold_signals(signals),
                  "random signals": random_signals(signals, seed=0)}
    rows, curves = [], {}
    for name, s in strategies.items():
        res, daily = backtest(px, s)
        curves[name] = daily["ALL"]["net"]
        for pair, r in res.iterrows():
            rows.append({"strategy": name, "pair": pair, **r.round(4).to_dict()})
    table = pd.DataFrame(rows)
    table.to_csv(REPORTS / "final_backtest.csv", index=False)
    print(table.to_string(index=False))

    # The final signals never trade, so every check on them is 0. To learn something,
    # the same checks also run on the 2020-2022 signals at loose thresholds.
    loose = build_signals(preds, reg, 0.505, 0.495, prices=prices)
    checks = (robustness(px, signals, events, "final 2023-2026")
              + robustness(window(prices, *EVAL), loose, events, "paid 2020-2022, 0.505/0.495"))
    yp, ypred, yreg = load("yfinance")
    yev = pd.read_csv(sources.clean_path("yfinance", "events.csv"))
    yloose = build_signals(ypred, yreg, 0.505, 0.495, prices=yp)
    checks += robustness(window(yp, *EVAL), yloose, yev, "yfinance 2020-2022, 0.505/0.495")
    checks = pd.DataFrame(checks)
    checks.to_csv(REPORTS / "robustness.csv", index=False)
    print("\n" + checks.to_string(index=False))

    equity_figure(curves, "Test period 2023-2026 after costs, equal weight in 3 pairs",
                  PAID_FIGURES / "final_equity.png")
    for pair in sorted(signals["pair"].unique()):
        plot_regime(prices, reg.assign(date=pd.to_datetime(reg["date"])), pair,
                    PAID_FIGURES / f"regime_{pair}.png", 4, 25.0)
    ypx = window(yp, *EVAL)
    equity_figure({name: backtest(ypx, s)[1]["ALL"]["net"] for name, s in
                   {"model at 0.505/0.495": yloose, "buy and hold": buy_and_hold_signals(yloose),
                    "random signals": random_signals(yloose, seed=0)}.items()},
                  "Yahoo data 2020-2022 after costs, equal weight in 3 pairs",
                  REPORTS / "figures/equity_2020_2022.png")
    return table, checks


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["thresholds", "final"])
    {"thresholds": thresholds, "final": final}[ap.parse_args().what]()
