"""Task 1: point-in-time universe and sector table from fja05680 membership spells."""
import json

import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256


def build_universe() -> pd.DataFrame:
    spells = pd.read_csv(config.SPELLS_CSV)
    spells["ticker"] = spells["ticker"].str.replace(".", "-", regex=False)
    spells["start_date"] = pd.to_datetime(spells["start_date"], errors="coerce")
    spells["end_date"] = pd.to_datetime(spells["end_date"], errors="coerce")

    prices = pd.read_parquet(config.PRICES, columns=["date", "ticker"])
    trading_dates = pd.DatetimeIndex(sorted(prices["date"].unique()))
    tickers = sorted(prices["ticker"].unique())

    rows = []
    date_frame = pd.DataFrame({"date": trading_dates})
    for _, sp in spells.dropna(subset=["start_date"]).iterrows():
        if sp["ticker"] not in tickers:
            continue
        end = sp["end_date"] if pd.notna(sp["end_date"]) else trading_dates.max() + pd.Timedelta(days=1)
        mask = (trading_dates >= sp["start_date"]) & (trading_dates < end)
        sub = date_frame.loc[mask, ["date"]].copy()
        sub["ticker"] = sp["ticker"]
        rows.append(sub)

    universe = pd.concat(rows, ignore_index=True).drop_duplicates(["date", "ticker"])
    universe["in_universe"] = True

    sectors = pd.read_csv(config.SP500_CSV, usecols=["Symbol", "GICS Sector"])
    sectors["ticker"] = sectors["Symbol"].str.replace(".", "-", regex=False)
    sectors = sectors.rename(columns={"GICS Sector": "sector"})[["ticker", "sector"]]
    universe = universe.merge(sectors, on="ticker", how="left")

    # Diagnostics: members with no price history in the window
    price_tickers = set(prices["ticker"].unique())
    window = (pd.Timestamp("2022-04-01"), pd.Timestamp("2026-11-27"))
    removed = spells[(spells["end_date"] >= window[0]) & (spells["end_date"] <= window[1])
                     & (~spells["ticker"].isin(price_tickers))]
    missing = sorted(removed["ticker"].unique().tolist())
    config.DERIVED.mkdir(parents=True, exist_ok=True)
    (config.DERIVED / "removed_missing_prices.json").write_text(json.dumps(missing, indent=2))

    # Validation
    counts = universe.groupby("date").size()
    window_counts = counts.loc[(counts.index >= window[0]) & (counts.index <= window[1])]
    assert window_counts.between(300, 520).all(), (
        f"universe size out of bounds: min={window_counts.min()}, max={window_counts.max()}")
    last_date = trading_dates.max()
    current = set(pd.read_csv(config.SP500_CSV)["Symbol"].str.replace(".", "-", regex=False))
    members_last = set(universe.loc[universe["date"] == last_date, "ticker"])
    assert current.issubset(members_last), (
        f"current tickers missing on {last_date}: {sorted(current - members_last)[:10]}")
    print(f"universe: {len(universe):,} rows, {universe['ticker'].nunique()} tickers, "
          f"daily members {window_counts.min()}-{window_counts.max()}, "
          f"removed-without-prices={len(missing)}")
    return universe


def main() -> None:
    universe = build_universe()
    save_parquet(config.UNIVERSE_PARQUET, universe)
    print("sha256:", sha256(config.UNIVERSE_PARQUET))


if __name__ == "__main__":
    main()
