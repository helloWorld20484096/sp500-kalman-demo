"""Combine current + recovered past-member prices, build PIT universe over all tickers with data.

Free-data caveats: recovered past members are biased toward still-listed/recently delisted names;
delisted failures mostly absent; ticker reuse can mismatch historical symbols. Coverage vs the
true spell-defined membership is reported so residual survivorship bias is quantified.
"""
import json

import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256

COMBINED_PRICES = config.DERIVED / "sp500_combined_prices.parquet"
UNIVERSE_OUT = config.DERIVED / "sp500_universe_all_pit.parquet"
COVERAGE_OUT = config.DERIVED / "sp500_member_coverage.json"
PAST = config.RAW / "prices" / "sp500_past_members.parquet"


def merge_prices() -> pd.DataFrame:
    cur = pd.read_parquet(config.PRICES)
    cur["source"] = "current"
    if PAST.exists():
        past = pd.read_parquet(PAST)
        past["source"] = "past_member"
        df = pd.concat([cur, past], ignore_index=True)
    else:
        df = cur.copy()
    df = df.drop_duplicates(["ticker", "date"], keep="first").sort_values(["ticker", "date"])
    save_parquet(COMBINED_PRICES, df)
    print(f"combined prices: {df.shape}, tickers {df.ticker.nunique()}, "
          f"dates {df.date.min().date()}->{df.date.max().date()}")
    return df


def build_universe(prices: pd.DataFrame) -> pd.DataFrame:
    spells = pd.read_csv(config.SPELLS_CSV)
    spells["ticker"] = spells["ticker"].str.replace(".", "-", regex=False)
    spells["start_date"] = pd.to_datetime(spells["start_date"], errors="coerce")
    spells["end_date"] = pd.to_datetime(spells["end_date"], errors="coerce")
    dates = pd.DatetimeIndex(sorted(prices["date"].unique()))
    tickers_with_prices = set(prices["ticker"].unique())

    covered_rows, true_counts = [], []
    for _, sp in spells.dropna(subset=["start_date"]).iterrows():
        end = sp["end_date"] if pd.notna(sp["end_date"]) else dates.max() + pd.Timedelta(days=1)
        mask = (dates >= sp["start_date"]) & (dates < end)
        d = dates[mask]
        if not len(d):
            continue
        true_counts.append(pd.Series(d))
        if sp["ticker"] in tickers_with_prices:
            covered_rows.append(pd.DataFrame({"date": d, "ticker": sp["ticker"]}))

    true_members = pd.Series(pd.concat(true_counts, ignore_index=True)).value_counts().sort_index()
    uni = pd.concat(covered_rows, ignore_index=True).drop_duplicates(["date", "ticker"])
    uni["in_universe"] = True

    sec = pd.read_csv(config.SP500_CSV, usecols=["Symbol", "GICS Sector"])
    sec["ticker"] = sec["Symbol"].str.replace(".", "-", regex=False)
    uni = uni.merge(sec.rename(columns={"GICS Sector": "sector"})[["ticker", "sector"]],
                    on="ticker", how="left")

    covered = uni.groupby("date").size()
    cov = pd.DataFrame({"true_members": true_members, "covered": covered}).fillna(0)
    cov["coverage_frac"] = cov["covered"] / cov["true_members"]
    yearly = cov.groupby(cov.index.year).agg(
        avg_true=("true_members", "mean"), avg_covered=("covered", "mean"),
        coverage=("coverage_frac", "mean")).round(3)
    print(yearly.loc[[y for y in yearly.index if y in (1996, 2000, 2005, 2010, 2015, 2020, 2025, 2026)]].to_string())
    COVERAGE_OUT.write_text(json.dumps({
        "yearly": {int(y): row.to_dict() for y, row in yearly.iterrows()},
        "tickers_with_prices": len(tickers_with_prices),
        "note": "covered = PIT members with any price history in our free data; true = spell-defined membership",
    }, indent=2, default=str))
    return uni


def main():
    prices = merge_prices()
    uni = build_universe(prices)
    save_parquet(UNIVERSE_OUT, uni)
    print("universe sha256:", sha256(UNIVERSE_OUT))


if __name__ == "__main__":
    main()
