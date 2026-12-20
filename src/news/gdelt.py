"""News trial: GDELT coverage per year, and a daily sentiment file.

    python -m src.news.gdelt --download     fetch daily counts and tone (6 slow calls)
    python -m src.news.gdelt                rebuild both outputs from the saved raw file

Raw      data/raw/news/gdelt_daily.csv      news_date, pair, articles, tone
Outputs  reports/news_coverage.csv          is there enough news, for enough years?
         data/paid/clean/sentiment_v1.csv   date, pair, sent_mean, sent_count, sent_change

Source: the free GDELT DOC API (no key), English articles since 2017-01-01.
"tone" is GDELT's own word-count score (negative = gloomy wording, positive =
upbeat). It is NOT FinBERT and not about one currency: a stand-in that makes a
cheap first test possible. No article text is stored.

Timing (golden rule): GDELT days are UTC calendar days, so day D's news ends
2-3 hours AFTER our close (17:00 New York = 21:00 or 22:00 UTC). Row D
therefore uses news days up to D-1 only: every day since the previous trading
date, so Monday gets Friday, Saturday and Sunday. Paid data only: Yahoo's close
(00:00 London) comes one hour before the UTC day ends in summer.
"""
import argparse
import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

API = "https://api.gdeltproject.org/api/v2/doc/doc"
RAW = Path("data/raw/news/gdelt_daily.csv")
COVERAGE = Path("reports/news_coverage.csv")
PRICES = Path("data/paid/clean/prices.parquet")
OUT = Path("data/paid/clean/sentiment_v1.csv")
START, END = "20170101000000", "20261130000000"
WAIT = 45   # seconds between calls; the API's limit is one every 5 seconds
QUERIES = {
    "EURUSD": '(EURUSD OR "euro dollar" OR "EUR/USD") sourcelang:english',
    "GBPUSD": '(GBPUSD OR "pound dollar" OR "GBP/USD") sourcelang:english',
    "USDJPY": '(USDJPY OR "dollar yen" OR "USD/JPY") sourcelang:english',
}


# ------------------------------------------------------------- download
def fetch(query, mode):
    """One timeline as a Series by day. Raises ValueError with GDELT's message."""
    params = urllib.parse.urlencode({"query": query, "mode": mode, "format": "json",
                                     "startdatetime": START, "enddatetime": END})
    try:
        with urllib.request.urlopen(f"{API}?{params}", timeout=90) as r:
            text = r.read().decode("utf-8", "replace")
    except (urllib.error.HTTPError, OSError) as e:
        raise ValueError(str(e)) from e
    try:
        data = json.loads(text)["timeline"][0]["data"]
    except (ValueError, KeyError, IndexError):
        raise ValueError(text.strip()[:120]) from None
    df = pd.DataFrame(data)
    return pd.Series(df["value"].to_numpy(), index=pd.to_datetime(df["date"].str[:8]))


def download(tries=4):
    """Fetch what is missing: counts first, then tone. Each series is saved at once,
    so after a refusal the next run continues where this one stopped."""
    RAW.parent.mkdir(parents=True, exist_ok=True)
    raw = (pd.read_csv(RAW, parse_dates=["news_date"]) if RAW.exists()
           else pd.DataFrame(columns=["news_date", "pair", "articles", "tone"]))
    todo = [(name, mode, pair) for name, mode in [("articles", "timelinevolraw"), ("tone", "timelinetone")]
            for pair in QUERIES if raw.loc[raw["pair"] == pair, name].notna().sum() == 0]
    for name, mode, pair in todo:
        for i in range(tries):
            time.sleep(WAIT * (i + 1))
            try:
                new = fetch(QUERIES[pair], mode).rename(name).rename_axis("news_date").reset_index()
            except ValueError as e:
                print(f"{pair} {name}: {e}", flush=True)
                continue
            one = raw[raw["pair"] == pair].drop(columns=[name, "pair"])
            one = new.merge(one, on="news_date", how="outer").assign(pair=pair)
            raw = pd.concat([raw[raw["pair"] != pair], one], ignore_index=True)
            raw = raw[["news_date", "pair", "articles", "tone"]].sort_values(["pair", "news_date"])
            raw.to_csv(RAW, index=False)
            print(f"{pair} {name}: {len(new)} days", flush=True)
            break
        else:
            print(f"{pair} {name}: gave up, run --download again later", flush=True)
    return pd.read_csv(RAW, parse_dates=["news_date"])


# ------------------------------------------------------------- outputs
def coverage(raw):
    """Per pair and year: articles, and the share of weekdays with at least 1 and 5."""
    week = raw[raw["news_date"].dt.day_of_week < 5].fillna({"articles": 0})
    g = week.groupby(["pair", week["news_date"].dt.year.rename("year")])
    return pd.DataFrame({
        "articles": g["articles"].sum().astype(int), "weekdays": g.size(),
        "share_days_1plus": g["articles"].apply(lambda s: (s >= 1).mean()).round(3),
        "share_days_5plus": g["articles"].apply(lambda s: (s >= 5).mean()).round(3),
        "mean_tone": g["tone"].mean().round(3)}).reset_index()


def build_sentiment(raw, trading_dates, window=20):
    """raw news days -> one row per trading date and pair, using news up to D-1.

    sent_mean: article-weighted tone; sent_count: number of articles;
    sent_change: sent_mean minus its average over the previous `window` trading days.
    Trading dates without any news in their window are left out.
    """
    dates = pd.DatetimeIndex(sorted(pd.to_datetime(pd.Series(trading_dates)).unique()))
    out = []
    for pair, one in raw.groupby("pair"):
        one = one[(one["articles"] > 0) & one["tone"].notna()]
        # The first trading date strictly AFTER the news day: news of D counts for D+1.
        pos = dates.searchsorted(one["news_date"], side="right")
        one = one[pos < len(dates)].assign(date=dates[pos[pos < len(dates)]])
        one = one.assign(weighted=one["tone"] * one["articles"])
        g = one.groupby("date")[["weighted", "articles"]].sum()
        s = pd.DataFrame({"date": g.index, "pair": pair,
                          "sent_mean": (g["weighted"] / g["articles"]).to_numpy(),
                          "sent_count": g["articles"].astype(int).to_numpy()})
        s["sent_change"] = s["sent_mean"] - s["sent_mean"].shift(1).rolling(window).mean()
        out.append(s)
    res = pd.concat(out, ignore_index=True).dropna()
    return res.round({"sent_mean": 4, "sent_change": 4}).reset_index(drop=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--download", action="store_true", help="fetch the raw counts and tone again")
    a = ap.parse_args()
    if not a.download and not RAW.exists():
        raise SystemExit(f"no {RAW} yet: run with --download first")
    raw = download() if a.download else pd.read_csv(RAW, parse_dates=["news_date"])
    table = coverage(raw)
    table.to_csv(COVERAGE, index=False)
    print(table.to_string(index=False))
    if not PRICES.exists() or raw.groupby("pair")["tone"].count().min() == 0:
        print("no paid prices, or tone still missing: coverage only, no sentiment file")
        return
    prices = pd.read_parquet(PRICES)
    first = raw["news_date"].min()
    sent = build_sentiment(raw, prices.loc[prices["date"] > first, "date"])
    sent.to_csv(OUT, index=False)
    print(f"wrote {OUT}: {len(sent)} rows, {sent['date'].min().date()} to {sent['date'].max().date()}")


if __name__ == "__main__":
    main()
