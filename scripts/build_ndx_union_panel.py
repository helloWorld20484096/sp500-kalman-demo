"""Build the S&P 500 + non-overlapping Nasdaq-100 union price/universe/feature panel.

S&P side: PIT membership. Nasdaq-100 side: current members only (look-ahead upper bound),
eligible only after 260 trading days of history. Outputs feature/label parquet with suffix
`_ndx_union` for the Kalman study.
"""
import os

import pandas as pd

from analysis import config

DEFAULT_EXTRAS = {
    "ALAB": "Information Technology", "ALNY": "Health Care", "ARM": "Information Technology",
    "ASML": "Information Technology", "CCEP": "Consumer Staples", "CRWV": "Information Technology",
    "FER": "Industrials", "MELI": "Consumer Discretionary", "MSTR": "Information Technology",
    "NBIS": "Information Technology", "PDD": "Consumer Discretionary", "RKLB": "Industrials",
    "SHOP": "Information Technology", "SPCX": "Industrials", "TRI": "Industrials",
}
HOLDINGS = config.RAW / "ndx100_holdings.csv"
PRICES_OUT = config.DERIVED / "sp500_ndx_union_prices.parquet"
UNIVERSE_OUT = config.DERIVED / "sp500_ndx_union_universe.parquet"
SECTOR_CSV = config.RAW / "sp500_github" / "sp500_plus_ndx.csv"


def _extras():
    if not HOLDINGS.exists():
        return dict(DEFAULT_EXTRAS)
    ex = set(pd.read_parquet(config.RAW / "prices" / "ndx_extras_daily.parquet")["ticker"].unique())
    h = pd.read_csv(HOLDINGS)
    h = h[h["ticker"].isin(ex)]
    return dict(zip(h["ticker"], h["sector"].fillna("Information Technology")))


def _naive(s):
    s = pd.to_datetime(s)
    if getattr(s.dt, "tz", None) is not None:
        s = s.dt.tz_localize(None)
    return s


def main():
    sp = pd.read_parquet(config.DERIVED / "sp500_combined_prices.parquet")
    ex = pd.read_parquet(config.RAW / "prices" / "ndx_extras_daily.parquet")
    sp["date"], ex["date"] = _naive(sp["date"]), _naive(ex["date"])
    prices = pd.concat([sp, ex], ignore_index=True)
    prices = prices.drop_duplicates(["date", "ticker"]).sort_values(["date", "ticker"])
    prices.to_parquet(PRICES_OUT, index=False)

    sp_uni = pd.read_parquet(config.DERIVED / "sp500_universe_all_pit.parquet")
    sp_uni["date"] = _naive(sp_uni["date"])
    grid = pd.DatetimeIndex(sorted(sp_uni["date"].unique()))
    rows = [sp_uni[["date", "ticker", "in_universe", "sector"]]]
    extras = _extras()
    for tk, sector in extras.items():
        d = pd.DatetimeIndex(sorted(ex.loc[ex["ticker"] == tk, "date"].unique()))
        if len(d) <= 260:
            print(f"skip {tk}: only {len(d)} price days")
            continue
        first = max(d[260], grid.min())
        dates = grid[grid >= first]
        rows.append(pd.DataFrame({"date": dates, "ticker": tk,
                                  "in_universe": True, "sector": sector}))
        print(f"{tk}: eligible from {first.date()} ({len(d)} days)")
    uni = pd.concat(rows, ignore_index=True).drop_duplicates(["date", "ticker"])
    uni.to_parquet(UNIVERSE_OUT, index=False)

    src = pd.read_csv(config.SP500_CSV, usecols=["Symbol", "GICS Sector"])
    add = pd.DataFrame({"Symbol": list(extras), "GICS Sector": list(extras.values())})
    pd.concat([src, add], ignore_index=True).to_csv(SECTOR_CSV, index=False)

    os.environ["SP500_PRICE_FILE"] = str(PRICES_OUT)
    os.environ["SP500_UNIVERSE_FILE"] = str(UNIVERSE_OUT)
    os.environ["SP500_FEATURE_SUFFIX"] = "_ndx_union"
    import analysis.sp500_price_features as spf
    from analysis.io import save_parquet
    spf.config.SP500_CSV = SECTOR_CSV
    feat, lab = spf.build()
    save_parquet(config.DERIVED / "sp500_price_features_ndx_union.parquet", feat)
    save_parquet(config.DERIVED / "sp500_price_labels_ndx_union.parquet", lab)
    print("done:", PRICES_OUT, UNIVERSE_OUT)


if __name__ == "__main__":
    main()
