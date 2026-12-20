"""The signals file format (docs/signal_schema.md) and its validation rules.

Used by the signal generator before it writes, by the mock bot when it reads,
and by the tests, so all three check exactly the same rules.
"""
import pandas as pd

COLUMNS = ["date", "pair", "signal", "prob_up", "regime", "model_version"]
# Optional, written with --vol-filter (src/vol_filter.py): both are fractions of the price.
FILTER_COLUMNS = ["expected_move", "cost"]
PAIRS = {"EURUSD", "GBPUSD", "USDJPY"}
SIGNALS = {"BUY", "SELL", "HOLD"}
REGIMES = {"TRENDING", "RANGING"}
DEFAULT_THRESHOLDS = {"buy": 0.55, "sell": 0.45}


def rule(prob_up, regime, buy, sell, expected_move=None, cost=None):
    """The trading rule, one place for everyone.

    BUY  if prob_up >= buy  and the regime is TRENDING
    SELL if prob_up <= sell and the regime is TRENDING
    HOLD otherwise
    With the volatility filter (expected_move and cost given), a BUY or SELL
    also needs edge > cost, where edge = (2p - 1) * expected_move and
    p = prob_up for BUY, 1 - prob_up for SELL. See src/vol_filter.py.
    Works on single values and on pandas Series.
    """
    trending = regime == "TRENDING"
    use_filter = expected_move is not None
    if isinstance(prob_up, pd.Series):
        buy_ok = (prob_up >= buy) & trending
        sell_ok = (prob_up <= sell) & trending
        if use_filter:
            buy_ok &= (2 * prob_up - 1) * expected_move > cost
            sell_ok &= (1 - 2 * prob_up) * expected_move > cost
        out = pd.Series("HOLD", index=prob_up.index)
        out[buy_ok] = "BUY"
        out[sell_ok] = "SELL"
        return out
    if trending and prob_up >= buy and (not use_filter or (2 * prob_up - 1) * expected_move > cost):
        return "BUY"
    if trending and prob_up <= sell and (not use_filter or (1 - 2 * prob_up) * expected_move > cost):
        return "SELL"
    return "HOLD"


def validate(df, thresholds=DEFAULT_THRESHOLDS):
    """Return a list of problems; an empty list means the file is valid."""
    errors = []
    # 1. exactly the agreed columns (optionally followed by the filter columns)
    use_filter = list(df.columns) == COLUMNS + FILTER_COLUMNS
    if list(df.columns) != COLUMNS and not use_filter:
        return [f"columns are {list(df.columns)}, expected {COLUMNS} "
                f"(or with {FILTER_COLUMNS} after them)"]
    # 2. no missing values
    missing = df.isna().sum()
    errors += [f"{col}: {n} missing values" for col, n in missing.items() if n]
    if errors:
        return errors
    # 3. allowed values only
    for col, allowed in [("signal", SIGNALS), ("pair", PAIRS), ("regime", REGIMES)]:
        bad = set(df[col]) - allowed
        if bad:
            errors.append(f"{col}: values not allowed {sorted(bad)}")
    # 4. probabilities between 0 and 1
    prob = pd.to_numeric(df["prob_up"], errors="coerce")
    if prob.isna().any() or not prob.between(0, 1).all():
        errors.append("prob_up: values outside 0..1 or not numbers")
    # 4b. filter columns are non-negative numbers
    filt = {}
    if use_filter:
        for col in FILTER_COLUMNS:
            filt[col] = pd.to_numeric(df[col], errors="coerce")
            if filt[col].isna().any() or (filt[col] < 0).any():
                errors.append(f"{col}: values below 0 or not numbers")
    # 5. one row per date and pair
    dup = df.duplicated(["date", "pair"]).sum()
    if dup:
        errors.append(f"{dup} duplicate (date, pair) rows")
    # 6. every signal follows the rule
    if not errors:
        expected = rule(prob, df["regime"], thresholds["buy"], thresholds["sell"],
                        filt.get("expected_move"), filt.get("cost"))
        wrong = (expected != df["signal"]).sum()
        if wrong:
            errors.append(f"{wrong} signals do not follow the rule {thresholds}")
    # 7. weekdays only, sorted by date then pair
    dates = pd.to_datetime(df["date"], format="%Y-%m-%d", errors="coerce")
    if dates.isna().any():
        errors.append("date: not all in YYYY-MM-DD format")
    else:
        if (dates.dt.day_of_week >= 5).any():
            errors.append("date: weekend dates present")
        order = pd.DataFrame({"d": dates, "p": df["pair"]})
        if not order.equals(order.sort_values(["d", "p"])):
            errors.append("rows are not sorted by date, then pair")
    return errors
