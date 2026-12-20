# Direction model report - Sprint 3

Owner: Khatab. Input: the paid data built by `python src/build_all.py --source paid --signals`
(`data/paid/clean/features_v2.parquet`, `regimes_v0.csv` and `features_hourly_v2.parquet`,
16,443 rows from 2005-10-07 to 2026-11-16). Every number below is printed by the
scripts in `src/models/`. The paid result files themselves stay out of git, as
the data licence is not confirmed; only the summary numbers are copied here.

## Split

| Period | Dates | Rows | Use |
|---|---|---|---|
| Training | 2005-10-07 to 2019-12-31 | 11,091 | tuning, walk-forward training |
| Evaluation | 2020-01-01 to 2022-12-31 | 2,337 | walk-forward, ablation, model choice |
| Test | 2023-01-02 to 2026-11-16 | 3,015 | scored once with the frozen model |

The paid data starts in 2005 because its hourly bars (and so the hourly
features) start on 2005-10-07.

## 1. yfinance vs paid data (evaluation period)

Same scripts, same walk-forward blocks, calibrated probabilities. The paid
model also has the two hourly features, which cover the whole history only on
this source.

| Model | yfinance AUC | paid AUC | yfinance log loss | paid log loss |
|---|---|---|---|---|
| base rate | | | 0.6932 | 0.6931 |
| logistic_regression | 0.496 | 0.484 | 0.6943 | 0.6937 |
| random_forest | 0.487 | 0.492 | 0.6940 | 0.6935 |
| lightgbm | 0.483 | 0.490 | 0.6933 | 0.6935 |

On the paid data the baselines score 0.511 (always up), 0.509 (repeat
yesterday) and 0.507 (coin flip). The models score 0.478 to 0.490 accuracy. The
switch to paid data did not change the conclusion: no model beats the base rate.
Source: `reports/walk_forward_results_paid.csv`.

## 2. Ablation on paid data, hourly features included

The hourly ablation could not run in Sprint 2 because Yahoo only keeps two
years of hourly bars. The paid data has them from 2005, so it runs here.

| Model | Variant | Inputs | AUC | Log loss | Change in AUC | Effect |
|---|---|---|---|---|---|---|
| logistic_regression | all inputs | 35 | 0.484 | 0.6937 | | |
| | without regime | 33 | 0.491 | 0.6946 | +0.007 | no clear difference |
| | without event flags | 30 | 0.480 | 0.6936 | -0.004 | no clear difference |
| | without hourly | 33 | 0.484 | 0.6938 | +0.000 | no clear difference |
| lightgbm | all inputs | 35 | 0.490 | 0.6935 | | |
| | without regime | 33 | 0.483 | 0.6936 | -0.007 | no clear difference |
| | without event flags | 30 | 0.486 | 0.6934 | -0.005 | no clear difference |
| | without hourly | 33 | 0.505 | 0.6932 | +0.014 | no clear difference |

A change counts only if it is larger than 0.024 AUC (two standard errors for
2,337 predictions). None of the input groups helps. Sentiment is still missing,
since the news trial has not delivered a file. Sources:
`reports/ablation_logistic_regression_paid.csv`, `reports/ablation_lightgbm_paid.csv`.

## 3. Frozen model

Nothing beat the base rate in the evaluation period, so the rule from Sprint 2
keeps the simplest model. These settings were fixed before the test period was
read and are written in `FROZEN` at the top of `src/models/final_test.py`:

| Setting | Value |
|---|---|
| Model | logistic regression with scaling |
| C | 0.001, chosen by time-ordered cross-validation on data before 2020 |
| Inputs | 35: features v2, regime flag and trend strength, two hourly features |
| Calibration | sigmoid fitted on the latest 20% of the training dates; a zero or negative slope returns the share of UP days |
| Training data | everything up to 2022-12-31 |
| Version | v3.0 |
| Saved model | `data/paid/models/direction_v3.0.joblib`, loaded by `predict.py` |

## 4. Test period (2023-01-02 to 2026-11-16, run once)

| Model | Probabilities | Accuracy | Balanced acc | AUC | Brier | Log loss |
|---|---|---|---|---|---|---|
| always_up | baseline | 0.521 | 0.500 | | | |
| repeat_yesterday | baseline | 0.488 | 0.487 | | | |
| coin_flip | baseline | 0.480 | 0.480 | | | |
| base_rate | baseline | | | | 0.2499 | 0.6930 |
| logistic_regression | calibrated (frozen) | 0.521 | 0.500 | 0.500 | 0.2497 | 0.6925 |
| logistic_regression | raw | 0.529 | 0.526 | 0.536 | 0.2493 | 0.6916 |

By pair (frozen model):

| Pair | Rows | Share of UP days | Accuracy | Log loss |
|---|---|---|---|---|
| EURUSD | 1,005 | 0.487 | 0.487 | 0.6939 |
| GBPUSD | 1,005 | 0.515 | 0.515 | 0.6927 |
| USDJPY | 1,005 | 0.561 | 0.561 | 0.6910 |

**Reading.** The calibrator found a negative slope on its slice of 2019 to 2022,
so by the frozen rule it gave every test day the same probability, 0.510 (the
share of UP days in that calibration slice). The frozen model therefore says "slightly more
UP than DOWN" every day. Its accuracy equals always-up, its AUC is exactly 0.5
and every signal is HOLD at the 0.55 / 0.45 thresholds. Its log loss is a
little below the base rate only because the UP share in the calibration slice
(0.510) is close to the UP share in the test period (0.521).

The raw, uncalibrated scores did better in the test period: AUC 0.536, which
is outside the noise band of 0.021 for 3,015 rows, and a log loss of 0.6916.
This is reported as an observation only. The raw scores were not chosen in
advance, and picking them now, after seeing the test results, would be tuning
on the test set. It is also likely that part of it comes from USDJPY, which
went up on 56% of test days. One shared model can learn that one pair drifts
up more often without learning anything about day-to-day direction.

Sources: `reports/final_test_results_paid.csv`, `reports/final_test_by_pair_paid.csv`.

## Problems found and decisions

**Running the test period twice.** `final_test.py` refuses to run if its results
file already exists. `--force` is only for reproducing the same run, for example
after a fresh clone. Tested in `tests/test_final_test.py`.

**Calibration turned the model into a constant.** The rule that a negative
calibration slope returns the UP share was added in Sprint 2 so that noise could
not flip the model. In the final run it made every prediction the same. The
rule was kept as frozen and not changed after the test results were seen.

**Saved model and predict().** `final_test.py` saves the fitted model, its
calibrator and its input columns in one file. `src/models/predict.py` loads it
and gives `prob_up` for any rows (by default the latest day of each pair)
without retraining. Its predictions for the test period are identical to
`predictions_final_paid.csv`. The file is under `data/paid/`, so it stays out
of git with the paid data.

**Builds rewrote the report files.** Every model script used to add rows to
`reports/experiment_log.csv` and overwrite its results table each time it ran,
including inside `build_all.py`. Now they only do this with `--log`. A normal
build leaves the committed reports unchanged; predictions files are still
written, because the signal step needs them.

**The test period is longer on paid data.** It ends on 2026-11-16, the last day
with a next-day label in the paid files, so it has 3,015 rows (yfinance: 2,982).

## Known limitations

- One model is shared by all pairs; a per-pair model was never tested.
- The final signals are all HOLD, so the backtest on the test period will show
  no trades for this model.
- Sentiment could not be tested.
- The paid data licence is not confirmed, so the paid predictions are not in git.
  Anyone with the data can rebuild them with the commands below.

## Output files

| File | Content |
|---|---|
| `src/models/final_test.py` | frozen model, single run on the test period, saves the model |
| `src/models/predict.py` | loads the saved model; `predict()` and a command for the latest day |
| `data/paid/models/direction_v3.0.joblib` | the fitted frozen model (not in git) |
| `tests/test_final_test.py` | 5 tests: split, no test rows in training, baselines on the same rows, pairs, refuses a second run |
| `tests/test_predict.py` | 4 tests: saved model gives the same predictions, bad inputs refused, wrong file refused, nothing written without `--log` |
| `predictions/predictions_final_paid.csv` | `date, pair, prob_up, model_version` for 2023-01-02 to 2026-11-16 (not in git) |
| `reports/final_test_results_paid.csv`, `reports/final_test_by_pair_paid.csv` | test-period scores (not in git) |
| `reports/walk_forward_results_paid.csv`, `reports/ablation_*_paid.csv` | evaluation-period scores on paid data (not in git) |

## How to rerun

```
python src/build_all.py --source paid --signals
python src/models/ablation.py --model logistic_regression --features data/paid/clean/features_v2.parquet --regimes data/paid/clean/regimes_v0.csv --hourly data/paid/clean/features_hourly_v2.parquet --label paid --log
python src/models/ablation.py --model lightgbm --features data/paid/clean/features_v2.parquet --regimes data/paid/clean/regimes_v0.csv --hourly data/paid/clean/features_hourly_v2.parquet --label paid --log
python src/models/final_test.py --source paid
python src/models/predict.py --source paid
python src/signals.py --source paid --predictions predictions/predictions_final_paid.csv
python -m pytest
```
