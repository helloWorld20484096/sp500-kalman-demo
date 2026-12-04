"""Fetch current Nasdaq-100 constituents and prices for names not already in the S&P 500.

Writes data/raw/ndx100_holdings.csv (ticker, company, sector) and
data/raw/prices/ndx_extras_daily.parquet. Current membership only; no historical NDX spells.
"""
import time
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

from analysis import config

HOLDINGS = config.RAW / "ndx100_holdings.csv"
PRICES = config.RAW / "prices" / "ndx_extras_daily.parquet"
SECTOR_MAP = {
    "ALAB": "Information Technology", "ALNY": "Health Care", "ARM": "Information Technology",
    "ASML": "Information Technology", "CCEP": "Consumer Staples", "CRWV": "Information Technology",
    "FER": "Industrials", "MELI": "Consumer Discretionary", "MSTR": "Information Technology",
    "NBIS": "Information Technology", "PDD": "Consumer Discretionary", "RKLB": "Industrials",
    "SHOP": "Information Technology", "SPCX": "Industrials", "TRI": "Industrials",
}
YF_TO_GICS = {
    "Technology": "Information Technology", "Healthcare": "Health Care",
    "Financial Services": "Financials", "Consumer Cyclical": "Consumer Discretionary",
    "Consumer Defensive": "Consumer Staples", "Industrials": "Industrials",
    "Communication Services": "Communication Services", "Energy": "Energy",
    "Basic Materials": "Materials", "Real Estate": "Real Estate", "Utilities": "Utilities",
}


def main():
    h = {"User-Agent": "Mozilla/5.0", "Accept": "application/json"}
    r = requests.get("https://api.nasdaq.com/api/quote/list-type/nasdaq100?assetclass=stocks",
                     headers=h, timeout=30)
    r.raise_for_status()
    rows = r.json()["data"]["data"]["rows"]
    ndx = pd.DataFrame(rows)
    ndx["ticker"] = ndx["symbol"].str.replace(".", "-", regex=False)
    ndx["company"] = ndx["companyName"]

    sp = pd.read_csv(config.SP500_CSV, usecols=["Symbol"])
    sp_set = set(sp["Symbol"].str.replace(".", "-", regex=False))
    ndx["in_sp500"] = ndx["ticker"].isin(sp_set)

    def sector(tk):
        if tk in SECTOR_MAP:
            return SECTOR_MAP[tk]
        try:
            info = yf.Ticker(tk).info
            return YF_TO_GICS.get(info.get("sector"), "Information Technology")
        except Exception:
            return "Information Technology"

    ndx["sector"] = ""
    extra_mask = ~ndx["in_sp500"]
    ndx.loc[extra_mask, "sector"] = [sector(t) for t in ndx.loc[extra_mask, "ticker"]]
    ndx[["ticker", "company", "sector", "in_sp500"]].to_csv(HOLDINGS, index=False)
    extras = ndx[~ndx["in_sp500"]]["ticker"].tolist()
    print(f"NDX {len(ndx)}, in S&P {int(ndx['in_sp500'].sum())}, extras {len(extras)}: {extras}")

    out = []
    for tk in extras:
        try:
            hist = yf.Ticker(tk).history(period="max", auto_adjust=False, actions=False)
            if hist is None or hist.empty:
                print(tk, "EMPTY")
                continue
            hist = hist.reset_index()
            hist.columns = [str(c).lower().replace(" ", "_") for c in hist.columns]
            hist["ticker"] = tk
            hist["source"] = "ndx_extra"
            out.append(hist[["date", "open", "high", "low", "close", "adj_close",
                             "volume", "ticker", "source"]])
            print(tk, len(hist), hist["date"].min().date(), hist["date"].max().date())
        except Exception as e:
            print(tk, "ERR", type(e).__name__, str(e)[:100])
        time.sleep(0.4)
    if out:
        df = pd.concat(out, ignore_index=True)
        df["date"] = pd.to_datetime(df["date"])
        if getattr(df["date"].dt, "tz", None) is not None:
            df["date"] = df["date"].dt.tz_localize(None)
        PRICES.parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(PRICES, index=False)
        print("saved", PRICES, df.shape, "tickers", df["ticker"].nunique())


if __name__ == "__main__":
    main()
