# News coverage test and go / no-go (Sprint 2, task 1)

Owner: Kur. **Drafted by Mahmoud's side with Claude Code; Kur to check and the
team to decide (open decision 6).**

**Recommendation: NO-GO.** Do not add sentiment to the final system.

## The question

To test sentiment fairly we need headlines about our three pairs, with exact
times, for the years the model learns from (2005 on) and the years we compare
models on (2020-2022).

## What each source offers

| Source | How checked | History | Our pairs | Timestamps | Verdict |
|---|---|---|---|---|---|
| GDELT DOC API | Queried (no key) | From 2017-01-01; earlier dates are refused [1] | Yes, by keyword | Daily totals per UTC day | Enough per day, too few years, often refuses requests |
| Zenodo 7976208 | Record page read, file not downloaded | 86 days, Jan to May 2023, 2,291 headlines [2] | Yes, with labels | Yes | Far too short, and inside our test period |
| Alpha Vantage | Documentation only | Not stated [3] | By currency (`FOREX:USD`), not by pair | Yes | Labelled premium; free keys allow 25 requests a day [4]; also built on GDELT |
| Alpaca / Benzinga | Documentation only | From 2015 [5] | Stocks and crypto; forex not mentioned | Yes | Not aimed at currencies |

We did not test the last two: they need an account and a key, which only a team
member should create.

## Headlines per year (GDELT, English, by keyword)

| Year | EURUSD | USDJPY |
|---|---|---|
| 2017 | 15,073 | 11,871 |
| 2018 | 13,416 | 9,798 |
| 2019 | 12,329 | 10,446 |
| 2020 | 11,450 | 9,669 |
| 2021 | 8,834 | 6,505 |
| 2022 | 9,561 | 7,145 |
| 2023 | 8,608 | 8,058 |
| 2024 | 7,271 | 7,606 |
| 2025 | 6,665 | 5,688 |
| 2026 (to Nov) | 3,491 | 3,664 |

From 2017 to 2025 almost every weekday has at least five articles, so the daily
amount is fine. The count halves over the years, so "more news" partly means
"GDELT collected more". Table: `news_coverage.csv`, saved from one successful
run on 2026-12-20.

**Not measured: GBPUSD, and the tone score.** GDELT answered "too many requests"
(HTTP 429) on every later try, even with minutes between calls, so we stopped.
This does not change the advice: the 2017 start applies to every pair.

## Why no-go

1. **Too few years.** Only 2017-2019 could be used for learning: 3 years instead
   of 15.
2. **Timing.** GDELT days end at 00:00 UTC, two or three hours after our close
   (17:00 New York). To keep the golden rule, news of day D may only count for
   day D+1, so the freshest news is lost.
3. **Too late.** The model is frozen and the test period is used. A new input
   could not get a fair final score.
4. **Quality.** A keyword search also finds adverts, repeats and automatic price
   reports. Nobody has checked how many.

FinBERT was therefore not run, and there is no `sentiment_v1.csv` in the final
system. As the plan says, the time went into the regime detector.

## If the team still wants to try

`src/news/gdelt.py` downloads daily counts and GDELT's own tone score and
builds `sentiment_v1.csv` in the agreed columns, with the D+1 rule. The building
part is tested on made-up data (`tests/test_news.py`); the full download has not
yet succeeded. Run it with `--download`; it continues where it stopped. Tone is a simple word count, not FinBERT.

Sources: [1] blog.gdeltproject.org (DOC API full-text search from January 1, 2017),
[2] zenodo.org/records/7976208, [3] alphavantage.co/documentation,
[4] alphavantage.co/support, [5] alpaca.markets/docs/news-api. Read 2026-12-20.
