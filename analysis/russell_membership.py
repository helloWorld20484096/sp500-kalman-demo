"""Free PIT membership for Russell 3000 (annual snapshots 2010-2023, 2013 missing)."""
import glob
import os

import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256

MEMBERSHIP_DIR = config.RAW / "russell" / "membership"
OUT = config.DERIVED / "russell_membership_pit.parquet"


def build() -> pd.DataFrame:
    frames = []
    for f in sorted(glob.glob(str(MEMBERSHIP_DIR / "*.csv"))):
        snap_date = pd.Timestamp(os.path.basename(f)[:8])
        m = pd.read_csv(f, dtype=str)
        m["ticker"] = m["Ticker"].str.strip().str.replace(".", "-", regex=False)
        m = m.dropna(subset=["ticker"]).drop_duplicates("ticker")
        m["snapshot_date"] = snap_date
        frames.append(m[["snapshot_date", "ticker"]])
    snaps = pd.concat(frames, ignore_index=True).sort_values("snapshot_date")

    # daily grid over the trading dates present in Russell prices
    prices = pd.read_parquet(config.RAW / "prices" / "russell3000_daily.parquet",
                             columns=["date", "ticker"])
    dates = pd.DatetimeIndex(sorted(prices["date"].unique()))
    start, end = snaps["snapshot_date"].min(), pd.Timestamp("2023-06-23")
    dates = dates[(dates >= start) & (dates <= end)]

    out = []
    for d in dates:
        snap = snaps["snapshot_date"].unique()
        snap = snap[snap <= d].max()
        day = snaps[snaps["snapshot_date"] == snap][["ticker"]].copy()
        day["date"] = d
        day["in_universe"] = True
        out.append(day)
    uni = pd.concat(out, ignore_index=True)
    counts = uni.groupby("date").size()
    assert counts.between(2900, 3300).all(), (counts.min(), counts.max())
    print(f"PIT membership: {len(uni):,} rows, dates {dates.min().date()}->{dates.max().date()}, "
          f"daily members {counts.min()}-{counts.max()}")
    return uni


def main() -> None:
    uni = build()
    save_parquet(OUT, uni)
    print("sha256:", sha256(OUT))


if __name__ == "__main__":
    main()
