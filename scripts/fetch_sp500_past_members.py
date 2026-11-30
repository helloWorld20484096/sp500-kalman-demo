"""Fetch yfinance max-history prices for past S&P 500 members (free data attempt).

Caveats: Yahoo removes most delisted tickers; only still-listed or recent delistings are likely
available. Ticker reuse across history can map a historical symbol to a different company.
Writes data/raw/prices/sp500_past_members.parquet + metadata.
"""
import json
import re
import time
from pathlib import Path

import pandas as pd

REPO = Path(__file__).resolve().parent.parent
RAW = REPO / "data" / "raw"
SPELLS = RAW / "sp500_github" / "sp500_ticker_start_end.csv"
CURRENT = RAW / "sp500_github" / "sp500.csv"
OUT = RAW / "prices" / "sp500_past_members.parquet"
META = RAW / "prices" / "sp500_past_members.metadata.json"
CHUNK, SLEEP, RETRY = 100, 10, 60


def targets() -> list[str]:
    sp = pd.read_csv(SPELLS)
    sp["ticker"] = sp["ticker"].str.replace(".", "-", regex=False)
    cur = set(pd.read_csv(CURRENT)["Symbol"].str.replace(".", "-", regex=False))
    past = sorted(set(sp["ticker"].unique()) - cur)
    past = [t for t in past if re.match(r"^[A-Z0-9][A-Z0-9\-]{0,9}$", t)]
    return past


def _frames(df, tickers):
    frames, missing = [], []
    for t in tickers:
        try:
            sub = df[t].dropna(how="all").copy()
        except KeyError:
            missing.append(t); continue
        if sub.empty:
            missing.append(t); continue
        sub = sub.rename_axis("date").reset_index()
        sub.columns = [str(c).strip().lower().replace(" ", "_") for c in sub.columns]
        sub["ticker"] = t
        frames.append(sub)
    return frames, missing


def download(tickers):
    import yfinance as yf

    frames, missing = [], []
    for start in range(0, len(tickers), CHUNK):
        chunk = tickers[start:start + CHUNK]
        df = None
        try:
            df = yf.download(chunk, period="max", auto_adjust=False, group_by="ticker",
                             threads=True, progress=False)
        except Exception as e:
            print("chunk error:", type(e).__name__, e, flush=True)
        got, miss = _frames(df, chunk) if df is not None else ([], chunk)
        if miss:
            time.sleep(RETRY)
            try:
                df2 = yf.download(miss, period="max", auto_adjust=False, group_by="ticker",
                                  threads=True, progress=False)
            except Exception:
                df2 = None
            got2, miss = _frames(df2, miss) if df2 is not None else ([], miss)
            got.extend(got2)
        frames.extend(got)
        missing.extend(miss)
        print(f"chunk {start//CHUNK+1}: got {len(got)}, missing so far {len(missing)}", flush=True)
        time.sleep(SLEEP)

    long = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if long.empty:
        raise SystemExit("no past-member data retrieved")
    long["date"] = pd.to_datetime(long["date"]).dt.tz_localize(None)
    long = long.drop_duplicates(["ticker", "date"]).sort_values(["ticker", "date"]).reset_index(drop=True)
    long.to_parquet(OUT, index=False)
    meta = {
        "downloaded_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "tickers_requested": len(tickers),
        "tickers_with_data": int(long["ticker"].nunique()),
        "n_missing": len(missing),
        "missing_sample": missing[:100],
        "rows": int(len(long)),
        "date_min": str(long["date"].min().date()),
        "date_max": str(long["date"].max().date()),
        "source": "yfinance; past members recovered opportunistically; delisted names largely unavailable",
    }
    META.write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


def main():
    t = targets()
    print(f"past-member tickers: {len(t)}")
    download(t)


if __name__ == "__main__":
    main()
