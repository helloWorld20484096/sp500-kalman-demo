"""Minimal S&P 500 fetch pipeline: fja05680/sp500 constituents + yfinance prices/fundamentals.

Usage:
    python scripts/fetch_sp500_data.py constituents   # refresh GitHub constituent CSVs
    python scripts/fetch_sp500_data.py prices          # download full OHLCV history -> parquet
    python scripts/fetch_sp500_data.py fundamentals          # statements + info snapshot
    python scripts/fetch_sp500_data.py fundamentals-missing  # resume: fetch only missing tickers
    python scripts/fetch_sp500_data.py all

Data lands in data/raw/ (gitignored). yfinance symbols normalize "." -> "-" (BRK.B -> BRK-B).
"""

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
RAW = REPO / "data" / "raw"
REPO_URL = "https://raw.githubusercontent.com/fja05680/sp500/master"

CONSTITUENT_FILES = [
    "sp500.csv",
    "sp500_changes_since_2019.csv",
    "sp500_ticker_start_end.csv",
    "S&P 500 Historical Components & Changes (Updated).csv",
]


def fetch_constituents() -> None:
    dest = RAW / "sp500_github"
    dest.mkdir(parents=True, exist_ok=True)
    for name in CONSTITUENT_FILES:
        encoded = urllib.parse.quote(name)
        url = f"{REPO_URL}/{encoded}"
        target = dest / name
        print(f"GET {url}")
        payload = b""
        for attempt in range(1, 4):
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "sp500-fetch/0.1"})
                with urllib.request.urlopen(req, timeout=120) as resp:
                    payload = resp.read()
                break
            except Exception as e:
                print(f"  attempt {attempt} failed: {e}; retrying ...")
                time.sleep(5 * attempt)
        else:
            raise RuntimeError(f"Failed to download {name} after 3 attempts")
        target.write_bytes(payload)
        print(f"  -> {target} ({len(payload):,} bytes)")


def load_current_tickers() -> list[str]:
    import pandas as pd

    df = pd.read_csv(RAW / "sp500_github" / "sp500.csv")
    # Wikipedia uses BRK.B / BF.B; yfinance wants BRK-B / BF-B
    return [s.replace(".", "-") for s in df["Symbol"].tolist()]


def fetch_prices() -> None:
    import pandas as pd
    import yfinance as yf

    tickers = load_current_tickers()
    print(f"Downloading max-history daily bars for {len(tickers)} tickers ...")
    t0 = time.time()
    df = yf.download(
        tickers=tickers,
        period="max",
        auto_adjust=False,
        group_by="ticker",
        threads=True,
        progress=True,
    )
    print(f"download took {time.time() - t0:.1f}s; columns shape: {df.columns.shape if hasattr(df.columns, 'shape') else df.columns}")

    frames = []
    for ticker in tickers:
        try:
            sub = df[ticker].dropna(how="all").copy()
        except KeyError:
            print(f"  !! {ticker}: no data returned")
            continue
        if sub.empty:
            print(f"  !! {ticker}: empty frame")
            continue
        sub = sub.rename_axis("date").reset_index()
        sub.columns = [str(c).strip().lower().replace(" ", "_") for c in sub.columns]
        sub["ticker"] = ticker
        frames.append(sub)

    if not frames:
        sys.exit("No data downloaded; aborting without writing output.")

    long_df = pd.concat(frames, ignore_index=True)
    long_df["date"] = pd.to_datetime(long_df["date"]).dt.tz_localize(None)
    long_df = long_df.sort_values(["ticker", "date"]).reset_index(drop=True)

    out = RAW / "prices" / "sp500_daily.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    long_df.to_parquet(out, index=False)

    meta = {
        "downloaded_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "tickers_requested": len(tickers),
        "tickers_with_data": int(long_df["ticker"].nunique()),
        "rows": int(len(long_df)),
        "date_min": str(long_df["date"].min().date()),
        "date_max": str(long_df["date"].max().date()),
        "columns": list(long_df.columns),
        "source": "yfinance (Yahoo Finance), auto_adjust=False",
    }
    (out.parent / "sp500_daily.metadata.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


STATEMENT_ATTRS = {
    ("income_statement", "annual"): "financials",
    ("income_statement", "quarterly"): "quarterly_financials",
    ("balance_sheet", "annual"): "balance_sheet",
    ("balance_sheet", "quarterly"): "quarterly_balance_sheet",
    ("cash_flow", "annual"): "cashflow",
    ("cash_flow", "quarterly"): "quarterly_cashflow",
}

INFO_KEYS = [
    "symbol", "longName", "sector", "industry", "country", "currency",
    "marketCap", "enterpriseValue", "currentPrice", "trailingPE", "forwardPE",
    "priceToBook", "priceToSalesTrailing12Months", "dividendYield", "beta",
    "profitMargins", "revenueGrowth", "grossMargins", "operatingMargins",
    "totalRevenue", "totalCash", "totalDebt", "returnOnEquity", "returnOnAssets",
    "trailingEps", "bookValue", "sharesOutstanding", "floatShares",
]


def _melt_statement(ticker: str, df, stmt_type: str, freq: str):
    import pandas as pd

    if df is None or getattr(df, "empty", True):
        return None
    df = df.copy()
    df.index = [str(i).strip() for i in df.index]
    df = df.rename_axis("line_item").reset_index()
    period_cols = [c for c in df.columns if c != "line_item"]
    if not period_cols:
        return None
    long_df = df.melt(id_vars="line_item", value_vars=period_cols,
                      var_name="period_end", value_name="value")
    long_df["period_end"] = pd.to_datetime(long_df["period_end"], errors="coerce").dt.tz_localize(None)
    long_df = long_df.dropna(subset=["period_end", "value"])
    long_df["ticker"] = ticker
    long_df["statement"] = stmt_type
    long_df["frequency"] = freq
    return long_df[["ticker", "statement", "frequency", "period_end", "line_item", "value"]]


def _is_rate_limit(e: Exception) -> bool:
    return "RateLimit" in type(e).__name__ or "Too Many Requests" in str(e)


def _call_with_backoff(fn, attempts: int = 2, base_sleep: float = 8.0):
    for attempt in range(1, attempts + 1):
        try:
            return fn()
        except Exception as e:
            if _is_rate_limit(e) and attempt < attempts:
                time.sleep(base_sleep * attempt)
                continue
            raise


def _fetch_one(ticker: str):
    """Returns (statements_long: list[df], info_row: dict|None, errors: list[str])."""
    import json as _json

    import yfinance as yf

    t = yf.Ticker(ticker)
    frames, info_row, errors = [], None, []

    for (stmt_type, freq), attr in STATEMENT_ATTRS.items():
        try:
            frame = _melt_statement(
                ticker, _call_with_backoff(lambda: getattr(t, attr, None)), stmt_type, freq
            )
            if frame is not None and not frame.empty:
                frames.append(frame)
            time.sleep(0.2)
        except Exception as e:  # network / schema failures are per-ticker, not fatal
            errors.append(f"{attr}: {type(e).__name__}: {e}")

    try:
        info = _call_with_backoff(lambda: t.info or {}, attempts=3, base_sleep=15.0)
        info_row = {k: info.get(k) for k in INFO_KEYS}
        info_row["ticker"] = ticker
        info_row["raw_json"] = _json.dumps(info, default=str)
    except Exception as e:
        errors.append(f"info: {type(e).__name__}: {e}")

    return frames, info_row, errors


def _existing_coverage():
    import glob

    import pandas as pd

    out_dir = RAW / "fundamentals"
    have_stmt, have_info = set(), set()
    stmt_path = out_dir / "sp500_statements_long.parquet"
    existing_stmt = pd.read_parquet(stmt_path) if stmt_path.exists() else None
    if existing_stmt is not None:
        have_stmt = set(existing_stmt["ticker"].unique())
    snaps = sorted(glob.glob(str(out_dir / "sp500_info_snapshot_*.parquet")))
    existing_info = pd.read_parquet(snaps[-1]) if snaps else None
    if existing_info is not None:
        have_info = set(existing_info["ticker"].unique())
    return existing_stmt, existing_info, have_stmt, have_info


def fetch_fundamentals(missing_only: bool = False) -> None:
    from concurrent.futures import ThreadPoolExecutor, as_completed

    import pandas as pd

    tickers = load_current_tickers()
    out_dir = RAW / "fundamentals"
    out_dir.mkdir(parents=True, exist_ok=True)
    existing_stmt, existing_info, have_stmt, have_info = _existing_coverage()

    if missing_only:
        tickers = [t for t in tickers if t not in have_stmt or t not in have_info]
        print(f"Missing-only: {len(tickers)} tickers lack statements or info (have_stmt={len(have_stmt)}, have_info={len(have_info)})", flush=True)
        if not tickers:
            print("Nothing missing; outputs are already complete.", flush=True)
            return

    workers = 2 if missing_only else 6
    print(f"Fetching fundamentals for {len(tickers)} tickers ({workers} workers) ...", flush=True)
    t0 = time.time()
    all_frames, info_rows, failures = [], [], {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_fetch_one, t): t for t in tickers}
        done = 0
        for fut in as_completed(futures):
            ticker = futures[fut]
            done += 1
            try:
                frames, info_row, errors = fut.result()
            except Exception as e:
                frames, info_row, errors = [], None, [f"fatal: {type(e).__name__}: {e}"]
            all_frames.extend(frames)
            if info_row is not None:
                info_rows.append(info_row)
            if errors:
                failures[ticker] = errors
            if done % 25 == 0 or done == len(tickers):
                print(f"  {done}/{len(tickers)} done, {len(failures)} tickers with errors", flush=True)

    new_statements = (
        pd.concat(all_frames, ignore_index=True) if all_frames else pd.DataFrame(
            columns=["ticker", "statement", "frequency", "period_end", "line_item", "value"]
        )
    )
    new_info = pd.DataFrame(info_rows)

    if missing_only:
        statement_parts = [df for df in (existing_stmt, new_statements) if df is not None and not df.empty]
        info_parts = [df for df in (existing_info, new_info) if df is not None and not df.empty]
        statements = pd.concat(statement_parts, ignore_index=True) if statement_parts else new_statements
        info_df = pd.concat(info_parts, ignore_index=True) if info_parts else new_info
        if not info_df.empty:
            info_df = info_df.drop_duplicates(subset="ticker", keep="last")
    else:
        statements = new_statements
        info_df = new_info

    if not statements.empty:
        statements = statements.sort_values(
            ["statement", "frequency", "ticker", "period_end", "line_item"]
        ).reset_index(drop=True)
    if statements.empty:
        sys.exit("No fundamentals available; existing outputs left unchanged.")
    stmt_path = out_dir / "sp500_statements_long.parquet"
    statements.to_parquet(stmt_path, index=False)

    info_path = out_dir / f"sp500_info_snapshot_{time.strftime('%Y%m%d')}.parquet"
    if not info_df.empty:
        info_df = info_df.reset_index(drop=True)
        info_df.to_parquet(info_path, index=False)
        info_note = info_path.name
    else:
        info_note = "(skipped empty info snapshot; existing file kept)"

    meta = {
        "downloaded_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "missing_only": missing_only,
        "tickers_requested": len(tickers),
        "tickers_with_statements": int(statements["ticker"].nunique()),
        "tickers_with_info": int(info_df["ticker"].nunique()) if not info_df.empty else 0,
        "statement_rows": int(len(statements)),
        "statements": sorted(statements["statement"].unique().tolist()),
        "frequencies": sorted(statements["frequency"].unique().tolist()),
        "tickers_with_errors": failures,
        "elapsed_seconds": round(time.time() - t0, 1),
        "source": "yfinance (Yahoo Finance); statements restated, not point-in-time",
        "outputs": [stmt_path.name, info_note],
    }
    (out_dir / "sp500_fundamentals.metadata.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2, default=str))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("step", choices=["constituents", "prices", "fundamentals", "fundamentals-missing", "all"])
    args = ap.parse_args()
    if args.step in ("constituents", "all"):
        fetch_constituents()
    if args.step in ("prices", "all"):
        fetch_prices()
    if args.step == "fundamentals":
        fetch_fundamentals()
    elif args.step == "fundamentals-missing":
        fetch_fundamentals(missing_only=True)
    elif args.step == "all":
        fetch_fundamentals()


if __name__ == "__main__":
    main()
