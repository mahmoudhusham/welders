# Signal file schema - DRAFT for sign-off

Owner: Mahmoud. Status: **implemented in Sprint 3** (`src/signals.py`,
checked by `src/signal_schema.py`, read by `src/mock_bot.py`). Still needs
sign-off from Khatab (predictions) and Kur (regimes, thresholds, backtester). The trading bot and
Kur's backtester both read this file, so after sign-off a column only changes
with all three of us agreeing.

## Files

- `signals/signals.csv` and `signals/signals.json`, same content (yfinance,
  in git). The paid version is written to `data/paid/signals/` (not in git).
- One row per date and pair. Rows sorted by date, then pair.

## Columns

| Column | Type | Allowed values | Meaning |
|---|---|---|---|
| `date` | string `YYYY-MM-DD` | trading days only | The day the signal is made, at that day's close |
| `pair` | string | `EURUSD`, `GBPUSD`, `USDJPY` | Currency pair |
| `signal` | string | `BUY`, `SELL`, `HOLD` | What to hold from this close to the next close |
| `prob_up` | number | 0.0 to 1.0, 4 decimals | Khatab's probability that the next close is higher |
| `regime` | string | `TRENDING`, `RANGING` | Kur's regime on this date |
| `model_version` | string | e.g. `v1.0` | Which direction model produced `prob_up` |
| `sentiment` | number | -1.0 to 1.0 | **Only if** the news trial is a "go" (decision mid-Sprint 2) |

**Timing.** A row dated D uses only information available at D's daily close
(17:00 New York for the paid data, about 00:00 London for yfinance). The signal is for the move from
D's close to D+1's close, the same period as `next_day_up`.

## Rule (starting version, thresholds to come from Kur)

```
BUY   if prob_up >= 0.55 and regime == TRENDING
SELL  if prob_up <= 0.45 and regime == TRENDING
HOLD  otherwise, including when the regime is missing
```

## JSON layout

```json
{
  "generated_at": "2026-12-17T10:00:00Z",
  "source": "paid",
  "model_version": "v1.0",
  "regime_version": "v0",
  "thresholds": {"buy": 0.55, "sell": 0.45},
  "signals": [
    {"date": "2026-10-29", "pair": "EURUSD", "signal": "HOLD",
     "prob_up": 0.5123, "regime": "RANGING", "model_version": "v1.0"}
  ]
}
```

The CSV has only the `signals` rows; the header block exists in the JSON only.
`source` (paid or yfinance) was added to the header in Sprint 3; the row
columns did not change.

A prediction without a regime on its date is left out of the file (the
generator prints how many), so the file never has missing values.

Optional, not adopted: `python src/signals.py --hold-before-events` turns the
day before a scheduled rate decision for either currency into HOLD (question 4).

## Validation rules (the mock bot and the tests check these)

1. All required columns present, no extra columns.
2. No missing values.
3. `signal`, `pair` and `regime` only take the allowed values.
4. `prob_up` between 0 and 1.
5. No duplicate (`date`, `pair`).
6. `signal` agrees with the rule for its `prob_up`, `regime` and thresholds.
7. Dates are weekdays and sorted.

## Questions for sign-off

| # | Question | Who |
|---|---|---|
| 1 | Final BUY/SELL thresholds | Kur |
| 2 | Which predictions file and model version feeds the final file | Khatab |
| 3 | Regime version and whether ADX keeps same-day high/low (see `reports/data_validation_v2.md`) | Kur |
| 4 | Should an event flag (for example "rate decision tomorrow") force HOLD? | all |
| 5 | Is `sentiment` added (news go/no-go) | Kur |
| 6 | One file per run, or one growing file | all |

Sign-off: Khatab [ ]  Kur [ ]  Mahmoud [ ]
