"""Copy the paid daily and hourly CSVs from the USB stick into data/paid/raw/.

    python src/import_paid.py --from D:/Forex_11_pairs

The 3 traded pairs get their 1d and 1h folders; the 8 other pairs only their
1d folder (they are model inputs, see src/features_pairs.py). Minute bars are
not needed by any feature. data/paid/ is in .gitignore: the licence has not
confirmed that this data may be shared, so it never goes into the repository.
Teammates copy it from the USB stick the same way.
"""
import argparse
import shutil
from pathlib import Path

from clean_paid import EXTRA_PAIRS, PAIRS

DEST = Path("data/paid/raw")


def import_paid(src, dest=DEST, pairs=PAIRS, extra_pairs=EXTRA_PAIRS):
    src = Path(src)
    copied = 0
    jobs = [("1d", pairs + extra_pairs), ("1h", pairs)]
    for res, res_pairs in jobs:
        for pair in res_pairs:
            files = sorted((src / res / pair).glob(f"{pair}_*_{res}.csv"))
            if not files:
                raise SystemExit(f"no {res} files for {pair} in {src / res / pair}")
            target = dest / res / pair
            target.mkdir(parents=True, exist_ok=True)
            for f in files:
                shutil.copy2(f, target / f.name)
                copied += 1
    return copied


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", required=True, help="folder that holds 1d/ and 1h/")
    a = ap.parse_args()
    print(f"copied {import_paid(a.src)} files into {DEST}/")
