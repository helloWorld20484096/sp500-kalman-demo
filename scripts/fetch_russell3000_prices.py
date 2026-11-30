"""Exploratory Russell 3000 price fetch: current iShares IWV holdings -> yfinance OHLCV.

Free-data limitation: only CURRENT members; delisted names unavailable -> survivorship-biased.
Writes data/raw/prices/russell3000_daily.parquet (long format) + metadata.

Usage:
    python scripts/fetch_russell3000_prices.py            # initial fetch (current members)
    python scripts/fetch_russell3000_prices.py --resume   # fetch only tickers still missing
"""
import argparse
import json
import re
import time
import urllib.request
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
RAW = REPO / "data" / "raw"
HOLD_DIR = RAW / "russell"
HOLD_CSV = HOLD_DIR / "iwv_holdings_latest.csv"
OUT = RAW / "prices" / "russell3000_daily.parquet"
META = RAW / "prices" / "russell3000_daily.metadata.json"
URL = "https://www.ishares.com/us/products/239714/ishares-russell-3000-etf/latest-holdings.csv"
CHUNK = 100
SLEEP_BETWEEN = 10
RETRY_SLEEP = 60


def fetch_holdings() -> pd.DataFrame:
    HOLD_DIR.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=120) as r:
        HOLD_CSV.write_bytes(r.read())
    lines = HOLD_CSV.read_text(errors="replace").splitlines()
    idx = next(i for i, line in enumerate(lines) if line.startswith("Ticker,"))
    df = pd.read_csv(HOLD_CSV, skiprows=idx, dtype=str)
    df = df[df["Asset Class"].str.strip().str.lower() == "equity"]
    df = df[df["Ticker"].notna()]
    df["ticker"] = df["Ticker"].str.strip().str.replace(".", "-", regex=False)
    df = df[df["ticker"].str.match(r"^[A-Z0-9][A-Z0-9\-]{0,9}$")]
    return df


def _download_chunk(tickers: list[str]):
    import yfinance as yf

    try:
        return yf.download(tickers=tickers, period="max", auto_adjust=False,
                           group_by="ticker", threads=True, progress=False)
    except Exception as e:
        print(f"chunk failed ({len(tickers)} tickers): {type(e).__name__}: {e}", flush=True)
        return None


def _frames_from(df, tickers):
    frames, missing = [], []
    for tkr in tickers:
        try:
            sub = df[tkr].dropna(how="all").copy()
        except KeyError:
            missing.append(tkr)
            continue
        if sub.empty:
            missing.append(tkr)
            continue
        sub = sub.rename_axis("date").reset_index()
        sub.columns = [str(c).strip().lower().replace(" ", "_") for c in sub.columns]
        sub["ticker"] = tkr
        frames.append(sub)
    return frames, missing


def fetch_prices(tickers: list[str], append: bool) -> None:
    base = pd.read_parquet(OUT) if (append and OUT.exists()) else None
    have = set(base["ticker"].unique()) if base is not None else set()
    tickers = [t for t in tickers if t not in have]
    if not tickers:
        print("nothing missing; nothing to do")
        return
    print(f"Downloading {len(tickers)} tickers in chunks of {CHUNK} ...", flush=True)

    frames = []
    missing = []
    for start in range(0, len(tickers), CHUNK):
        chunk = tickers[start:start + CHUNK]
        df = _download_chunk(chunk)
        got, miss = _frames_from(df, chunk) if df is not None else ([], chunk)
        retry_missing = miss
        if miss:
            time.sleep(RETRY_SLEEP)
            df2 = _download_chunk(miss)
            got2, retry_missing = _frames_from(df2, miss) if df2 is not None else ([], miss)
            got.extend(got2)
        missing.extend(retry_missing)
        frames.extend(got)
        print(f"  chunk {start // CHUNK + 1}: got {len(got)}, still missing {len(retry_missing)} "
              f"(total collected {sum(len(f) for f in frames)})", flush=True)
        time.sleep(SLEEP_BETWEEN)

    long = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if base is not None and not long.empty:
        long = pd.concat([base, long], ignore_index=True)
    elif base is not None and long.empty:
        long = base
    if long.empty:
        raise SystemExit("no price data collected")
    long["date"] = pd.to_datetime(long["date"]).dt.tz_localize(None)
    long = long.drop_duplicates(["ticker", "date"]).sort_values(["ticker", "date"]).reset_index(drop=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    long.to_parquet(OUT, index=False)

    meta = {
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "tickers_requested": len(tickers),
        "tickers_total_with_data": int(long["ticker"].nunique()),
        "missing_this_run": missing[:100],
        "n_missing_this_run": len(missing),
        "rows": int(len(long)),
        "date_min": str(long["date"].min().date()),
        "date_max": str(long["date"].max().date()),
        "source": "iShares IWV current holdings (free) + yfinance; CURRENT MEMBERS ONLY, survivorship-biased",
    }
    META.write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()
    hold = fetch_holdings()
    tickers = sorted(hold["ticker"].dropna().unique().tolist())
    print(f"holdings rows: {len(hold)}, unique equity tickers: {len(tickers)}")
    fetch_prices(tickers, append=args.resume)


if __name__ == "__main__":
    main()
