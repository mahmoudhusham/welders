"""Where each price source lives and when its trading day closes.

Every build script takes --source yfinance|paid and reads its paths from here,
so the same code runs on both sources.

- yfinance: free Yahoo data, committed to git (Sprint 1 and 2 baseline).
- paid:     the professor's paid data (Finnhub / OANDA quotes). Kept OUT of git
            (data/paid/ is in .gitignore) until the licence says it may be shared.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SOURCES = {
    "yfinance": {
        "raw": "data/raw",
        "clean": "data/clean",
        # Yahoo's daily close is a snapshot at about 00:00 London (see
        # reports/data_validation_v2.md), so day D "closes" at D 00:00 London.
        "close_tz": "Europe/London",
        "close_hour": 0,
        "predictions": "predictions/predictions_v2.csv",
        # v1 = ADX with previous-day high/low: Yahoo's same-day high/low leak.
        "regimes": "regimes_v1.csv",
        "signals": "signals",
        "reports": "reports/validation_v2",
    },
    "paid": {
        "raw": "data/paid/raw",
        "clean": "data/paid/clean",
        # Standard FX day: 17:00 New York to 17:00 New York.
        "close_tz": "America/New_York",
        "close_hour": 17,
        "predictions": "predictions/predictions_v2_paid.csv",
        # v0 is fine here (bars end at the close) and the frozen model was built on it.
        "regimes": "regimes_v0.csv",
        "signals": "data/paid/signals",
        "reports": "data/paid/reports",
    },
}


def get(source):
    if source not in SOURCES:
        raise SystemExit(f"unknown source {source!r}; use one of {list(SOURCES)}")
    return SOURCES[source]


def clean_path(source, name):
    """Path of a clean file, e.g. clean_path('paid', 'prices.parquet')."""
    return Path(get(source)["clean"]) / name


def add_source_arg(parser):
    parser.add_argument("--source", default="yfinance", choices=list(SOURCES),
                        help="price source to build from (default: yfinance)")
    return parser
