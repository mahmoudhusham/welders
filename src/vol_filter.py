"""Volatility filter: trade only when the expected edge is bigger than the spread.

Direction stays the prediction (requirement 1). Volatility only decides WHEN a
BUY or SELL is worth its cost:

    expected_move = how big tomorrow's move is likely to be (fraction of price)
    cost          = one round trip (open + close) = one full spread, as a fraction
    edge          = (2 * p - 1) * expected_move,   p = prob_up for BUY, 1 - prob_up for SELL
    keep the trade only if edge > cost, otherwise HOLD

Why (2p - 1) * expected_move: right with probability p you win the move, wrong
with probability 1 - p you lose it, so on average you make (2p - 1) times it.

The volatility forecast is an EWMA (the RiskMetrics method, lambda = 0.94):
today's variance estimate = 0.94 * yesterday's + 0.06 * today's squared return.
It uses closes up to D only. For a normal move, E|move| = sigma * sqrt(2 / pi).
On the paid data it predicts "big move tomorrow" with AUC about 0.62, while
direction is about 0.50: move SIZE is forecastable, move DIRECTION barely.
"""
import numpy as np
import pandas as pd

from backtest.backtester import DEFAULT_SPREAD_PIPS, pip_size

LAMBDA = 0.94


def expected_move(prices, lam=LAMBDA):
    """prices: date, pair, close. Returns date, pair, close, expected_move."""
    parts = []
    for _, g in prices.sort_values(["pair", "date"]).groupby("pair"):
        ret = g["close"].pct_change()
        sigma = np.sqrt((ret ** 2).ewm(alpha=1 - lam, adjust=False, min_periods=20).mean())
        out = g[["date", "pair", "close"]].copy()
        out["expected_move"] = sigma * np.sqrt(2 / np.pi)
        parts.append(out)
    return pd.concat(parts, ignore_index=True)


def round_trip_cost(pair, close, spreads=None):
    """One full spread as a fraction of the price (Kur's spread table, in pips)."""
    spreads = {**DEFAULT_SPREAD_PIPS, **(spreads or {})}
    return spreads.get(pair, 1.0) * pip_size(pair) / close


def add_filter_columns(signals, prices, spreads=None):
    """Adds expected_move and cost (both fractions, rounded) to rows (date, pair, ...)."""
    em = expected_move(prices)
    em["cost"] = [round_trip_cost(p, c, spreads) for p, c in zip(em["pair"], em["close"])]
    out = signals.merge(em[["date", "pair", "expected_move", "cost"]], on=["date", "pair"],
                        how="left")
    out["expected_move"] = out["expected_move"].round(6)
    out["cost"] = out["cost"].round(6)
    return out
