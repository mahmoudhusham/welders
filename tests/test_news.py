"""Sentiment file: contract and the news cut-off (golden rule)."""
import numpy as np
import pandas as pd

from src.news.gdelt import build_sentiment, coverage


def raw(n=90, seed=0):
    rng = np.random.default_rng(seed)
    days = pd.date_range("2020-01-01", periods=n)          # every calendar day
    return pd.DataFrame({"news_date": days, "pair": "EURUSD",
                         "articles": rng.integers(1, 50, n), "tone": rng.normal(-1, 1, n)})


TRADING = pd.bdate_range("2020-01-02", periods=60)


def test_columns():
    s = build_sentiment(raw(), TRADING)
    assert list(s.columns) == ["date", "pair", "sent_mean", "sent_count", "sent_change"]
    assert s.notna().all().all() and not s.duplicated(["date", "pair"]).any()


def test_news_of_day_d_never_reaches_row_d():
    r = raw()
    day = TRADING[40]
    changed = r.copy()
    changed.loc[changed["news_date"] >= day, ["tone", "articles"]] = [50.0, 999]
    a, b = build_sentiment(r, TRADING), build_sentiment(changed, TRADING)
    upto = a["date"] <= day
    pd.testing.assert_frame_equal(a[upto], b[b["date"] <= day])
    nxt = TRADING[41]                                      # but D+1 does see it
    assert a.loc[a["date"] == nxt, "sent_mean"].iloc[0] != b.loc[b["date"] == nxt, "sent_mean"].iloc[0]


def test_monday_collects_friday_saturday_and_sunday():
    r = raw()
    monday = next(d for d in TRADING[30:] if d.day_of_week == 0)
    s = build_sentiment(r, TRADING).set_index("date")
    w = r[(r["news_date"] >= monday - pd.Timedelta(days=3)) & (r["news_date"] < monday)]
    assert len(w) == 3
    assert s.loc[monday, "sent_count"] == w["articles"].sum()
    assert np.isclose(s.loc[monday, "sent_mean"], np.average(w["tone"], weights=w["articles"]), atol=1e-4)


def test_coverage_counts_weekdays_with_enough_news():
    r = raw(14)
    r["articles"] = [0, 1, 9, 9, 9, 5, 4] * 2
    c = coverage(r).iloc[0]
    week = r[r["news_date"].dt.day_of_week < 5]
    assert c["weekdays"] == len(week)
    assert c["share_days_5plus"] == round((week["articles"] >= 5).mean(), 3)
