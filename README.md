# Welders - FX Market Direction & Regime Predictor

A university project that predicts the next-day direction of three currency
pairs (EURUSD, GBPUSD, USDJPY) from daily prices, detects whether the market
is trending or ranging, and combines both into BUY / SELL / HOLD signals in a
file that a trading bot could read.

Educational only. Nothing here places trades.

## Pipeline

```
paid or yfinance prices -> clean + features + event flags -> direction model --\
                                                          -> regime detector ---+-> signal generator -> signals file -> (mock) bot
```

| Part                                   | Owner   |
| -------------------------------------- | ------- |
| Data pipeline, features, signal export | Mahmoud |
| Direction models                       | Khatab  |
| Regime detection, backtesting          | Kur     |

## Setup

Requires Python 3.12.

```powershell
git clone https://github.com/mahmoudhusham/ai-application
cd ai-application
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-deep.txt   # optional: GRU and Chronos models
```

Your prompt should start with `(.venv)` after activating. On macOS or Linux,
activate with `source .venv/bin/activate` instead.

## Where files live

| Folder              | Contents                                                      |
| ------------------- | ------------------------------------------------------------- |
| `data/raw/`         | yfinance prices and the economic calendar as downloaded.      |
| `data/clean/`       | Files built from yfinance: prices, events, features, regimes. |
| `data/paid/`        | The paid data and everything built from it. **Not in git.**   |
| `predictions/`      | model outputs.                                                |
| `signals/`          | The signals file (yfinance). Paid: `data/paid/signals/`.      |
| `src/`              | Pipeline code.                                                |
| `tests/`            | pytest tests.                                                 |
| `reports/`, `docs/` | Data dictionary, validation reports, data card, schemas.      |

## How to run

Run every command from the repository root with the environment activated.
Run the steps in this order: each one reads files made by earlier steps.

| Step | Command                                                                                              | Owner   | Writes                                                                                                                                  |
| ---- | ---------------------------------------------------------------------------------------------------- | ------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| 0    | `python src/build_all.py --signals`                                                                  | Mahmoud | **everything**: data, regimes, predictions, signals file, mock bot check. With `--source paid` the signals come from the frozen model (2023 on) |
| 1    | `python src/build_all.py`                                                                            | Mahmoud | all data: prices, hourly prices, events, features v1, v2 and v3, validation tables                                                          |
| 1b   | `python src/signals.py` then `python src/mock_bot.py`                                                | Mahmoud | `signals/signals.csv`, `signals/signals.json`; the bot prints its orders                                                                |
| 2    | `python src/models/direction.py --log`                                                                | Khatab  | `predictions/predictions_v1.csv`, `reports/validation_table.csv`                                                                        |
| 2b   | `python src/models/walk_forward.py --regimes data/clean/regimes_v1.csv --log`                         | Khatab  | `predictions/predictions_v2.csv`, `reports/walk_forward_results.csv`                                                                    |
| 2c   | `python src/models/ablation.py --model logistic_regression --regimes data/clean/regimes_v0.csv --log` | Khatab  | `reports/ablation_logistic_regression.csv`                                                                                              |
| 2d   | `python src/models/zero_shot.py --log`                                                                | Khatab  | `reports/zero_shot_results.csv` (needs `requirements-deep.txt`, downloads the model once)                                               |
| 2e   | `python src/models/final_test.py --source paid`                                                      | Khatab  | frozen model, run once on 2023+: `predictions/predictions_final_paid.csv`, `reports/final_test_results_paid.csv`, the model file `data/paid/models/direction_v3.0.joblib` (refuses a second run) |
| 2f   | `python src/models/predict.py --source paid`                                                         | Khatab  | prints `prob_up` for the latest day from the saved model; `--all --out file.csv` for every day |
| 3    | `python -m src.regime.rule_based` (add `--lag-high-low --out data/clean/regimes_v1.csv` for v1)      | Kur     | `data/clean/regimes_v0.csv`; v1 = previous-day high/low, used for yfinance (v0 stays for the paid data and the frozen model)          |
| 4    | `python -m src.backtest.run --regimes data/clean/regimes_v1.csv --start 2020-01-01 --end 2022-12-31` | Kur     | `reports/backtest_results.csv`, `reports/figures/equity_curves.png`                                                                     |
| 5    | `python -m src.regime.plot_regime --pair EURUSD`                                                     | Kur     | `reports/figures/regime_EURUSD.png`                                                                                                     |
| -    | `python -m pytest`                                                                                   | all     | runs all tests                                                                                                                          |

The model scripts only add to `reports/experiment_log.csv` and save their
result tables when run with `--log`, so `build_all.py` leaves the committed
reports unchanged.

**Signals for the newest day** (paid data, after `build_all.py --source paid --signals`):

```powershell
python src/models/predict.py --source paid --out predictions/latest_paid.csv
python src/signals.py --source paid --vol-filter --predictions predictions/latest_paid.csv --out data/paid/signals/latest
python src/mock_bot.py data/paid/signals/latest/signals.json
```

Always backtest with `--start 2020-01-01`: earlier predictions are on the
model's own training data and look better than they are.

**Paid data.** Add `--source paid` to `build_all.py`, `signals.py`,
`features.py`, `events.py`, `features_v2.py`, `features_v3.py` and `validate.py`. The first time,
copy it from the team USB stick:

```powershell
python src/build_all.py --source paid --import-from D:/Forex_11_pairs --signals
```

`python src/build_all.py --download` downloads fresh raw prices and the
economic calendar first. It is not needed: the raw files are in the repo so
everyone uses identical data. Data sources are described in
`docs/data_sources.md`, every source, time zone and gap in `docs/data_card.md`,
and the signal file format in `docs/signal_schema.md`.

To load the features in Python:

```python
import pandas as pd
features = pd.read_parquet("data/clean/features_v2.parquet")
```

`features_v3.parquet` has the same rows (minus a longer warm-up) and 14 extra
columns: rolling z-scores, moving-average crosses, distance from the yearly
high/low, a 5-day dollar index and month effects. Use it for new experiments
only; the frozen v3.0 model stays on v2. With the paid data,
`features_pairs_v3.parquet` adds the moves of the 8 other pairs on the stick
(inputs only; we still trade EURUSD, GBPUSD, USDJPY).

**Volatility filter.** `build_all` writes the signals with `--vol-filter`: a
BUY or SELL is kept only if (2 x prob - 1) x expected move beats the spread,
so the file has two extra columns, `expected_move` and `cost`
(`docs/signal_schema.md`). `python src/check_vol_filter.py` backtests
2020-2022 with and without it (`reports/vol_filter_check.csv`).

Column meanings are in `reports/data_dictionary.md`. Known data problems are
in `reports/data_quality_report.md`, `reports/data_validation_v2.md` (yfinance)
and `reports/data_validation_paid.md` (paid). The model results are in
`reports/direction_report.md` (Sprint 1), `reports/direction_report_sprint2.md`
(Sprint 2) and `reports/direction_report_sprint3.md` (Sprint 3), the model shortlist in `reports/model_shortlist.md`, and the regime
rule in `docs/regime_definition.md`.

The walk-forward scripts only read data up to 2022-12-31. The test period
(2023-01-01 onward) is read only by `src/models/final_test.py`, which scores it
once with the frozen model.

## Status

- Sprint 1: done.
- Sprint 2 data: done on both sources. The paid data is validated (clean once
  filler years are removed; true 17:00 New York close, no same-day leak),
  features v1 and v2 are rebuilt on it, hourly features cover 2005 onward.
- Sprint 2 models: walk-forward benchmark and ablation; no model beats
  the base rate on either source.
- Sprint 3 signal side: signal generator, mock bot, schema tests, data card,
  and one command from raw prices to the signals file. With `--source paid`
  it runs the frozen model once on the test period (later runs reuse its
  predictions) and builds the final signals file from it. The yfinance build
  still uses `predictions_v2` (2020-2022). Rule: 0.55 / 0.45 + TRENDING until
  Kur's final thresholds.
- Sprint 3 models: paid-data rerun and hourly ablation (no change),
  frozen logistic regression v3.0 scored once on 2023-01-02 to 2026-11-16 on
  paid data. No edge: the calibrated model gives the same probability every day,
  so all final signals are HOLD.
- Kur's Sprint 2 and 3 parts: drafted by Mahmoud's side, waiting for Kur's
  review. News trial (`reports/news_coverage_report.md`), clustering regimes v2,
  thresholds, final backtest and robustness (`reports/backtest_report.md`), RL
  note (`docs/rl_note.md`). All recommendations are "keep what we have": no
  sentiment, no RL, ADX regimes, 0.55 / 0.45.
- Open: Kur's review of those drafts, schema sign-off, paid data licence.
