# Raw data — S&P 500 sources

## `sp500_github/` — fja05680/sp500 (GitHub, `master`)
Fetched by `scripts/fetch_sp500_data.py constituents`.

| File | Contents | Notes |
|---|---|---|
| `sp500.csv` | Current constituents (503 names) + sector/sub-industry/CIK/date-added | Wikipedia list; tickers use `.` share-class separator (BRK.B) |
| `S&P 500 Historical Components & Changes (Updated).csv` | Point-in-time membership snapshots, 1996-01-02 → 2026-08-18, columns `date,tickers` (comma list) | Built from Wikipedia "Selected changes"; announcement vs. effective dates are not perfectly aligned; pre-2018 gaps possible |
| `sp500_ticker_start_end.csv` | Per-ticker membership spells `ticker,start_date,end_date` (1262 spells; 759 ended, 503 active) | Easier PIT join key than the changes file |
| `sp500_changes_since_2019.csv` | Additions/removals since 2019 | Small summary file |

**License/attribution:** Wikipedia-derived → CC BY-SA; repo MIT. Tickers in these files use `.` for share classes; yfinance needs `-` (`BRK.B` → `BRK-B`).

## `prices/` — yfinance (Yahoo Finance)
`sp500_daily.parquet` — long format `(date, ticker, open, high, low, close, volume, ...)`, one row per ticker-day, `auto_adjust=False`. Full history (`period="max"`) for the 503 current constituents.
`sp500_daily.metadata.json` — download timestamp, row/ticker counts, date range, source.

**Caveats**
- Prices cover **current constituents only** → survivorship bias if joined naively with today's list; join with `sp500_ticker_start_end.csv` for PIT membership.
- Unadjusted prices (`auto_adjust=False`); compute adjusted series explicitly, or accept drift if yfinance changes its defaults.
- Yahoo endpoint can break silently (yfinance is unofficial); cache raw downloads before overwriting; re-check `metadata.json` after each refresh.

## `fundamentals/` — yfinance financial statements + info snapshot
Fetched by `scripts/fetch_sp500_data.py fundamentals`.

| File | Contents |
|---|---|
| `sp500_statements_long.parquet` | Long-format statements: `ticker, statement, frequency, period_end, line_item, value`. Statements: `income_statement`, `balance_sheet`, `cash_flow`; frequencies: `annual`, `quarterly` |
| `sp500_info_snapshot_YYYYMMDD.parquet` | One row per ticker: valuation/profitability keys (market cap, P/E, margins, ...) + `raw_json` full info dict |
| `sp500_fundamentals.metadata.json` | Download stats, per-ticker errors, source notes |

**Caveats**
- **Not point-in-time.** Yahoo statements are restated; `period_end` is the fiscal period you report *as of today*, not what was knowable then — unsuitable for backtests without adjustment.
- Line-item names come straight from Yahoo (`Total Revenue`, `Gross Profit`, ...) — normalize before joining across tickers; some items are missing per company.
- `info` is a live snapshot, not a time series; each refresh is a different vintage.

## Refresh
```bash
.venv/bin/python scripts/fetch_sp500_data.py constituents
.venv/bin/python scripts/fetch_sp500_data.py prices         # add incremental last-date logic later
.venv/bin/python scripts/fetch_sp500_data.py fundamentals
.venv/bin/python scripts/fetch_sp500_data.py all
```
