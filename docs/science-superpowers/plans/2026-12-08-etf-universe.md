# Stocks + multi-asset ETFs in the weekly Kalman top-1: analysis plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with
> `science-superpowers:preregistering-analysis` BEFORE execution. Then use
> `science-superpowers:subagent-driven-analysis` (recommended) or
> `science-superpowers:executing-analysis` to run it step-by-step. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Question:** Does the pooled weekly Kalman top-1 across US large-cap stocks
plus the 25-ETF multi-asset list, with asset-class dummies, beat the fixed
weekly stock-only top-1 on net CAGR at 5.4 bps per side, on both the full
sample and the holdout?

**Design:** Observational, longitudinal; the pooled arm and the stock-only
benchmark share the target, timing, execution and costs. The changes are the
ETF universe and the asset-class dummies. The current ETF list is a
survivorship look-ahead; any beat is an upper bound.

**Data:** the union weekly panel (40 features + `fwd5`); yfinance daily
adjusted OHLCV for the 25 ETFs; `weekly_signal_dates.parquet`,
`calendar.parquet`, the stock `adj_open`; `weekly_returns.parquet` (the
stock-only benchmark); the universe. Period 2015-01-01 → 2026-11-27; holdout
2025-11-01 → 2026-11-27.

**Primary analysis:** the pooled adaptive Kalman on 44 features plus intercept
(30 price/volume + 10 stock sector dummies + 4 asset-class dummies), the same
target `fwd5` and audited timing; the top-1 across stocks and ETFs; net
daily-marked CAGR vs the stock-only top-1.

**Decision rule:** the pooled arm is adoptable only if it beats the stock-only
benchmark on net CAGR on **both** the full sample and the holdout, and the
full-sample paired stationary-bootstrap 95% CI lower bound is > 0. The top-k,
per-ETF cost, optimizer's-curse and survivorship diagnostics are reported;
any beat is a survivor-set upper bound.

---

## 0. Fixed conventions

- **ETF list (25):** SPY, QQQ, IWM, DIA, EFA, EEM; TLT, IEF, SHY, LQD, HYG,
  TIP, BND, EMB; GLD, SLV, USO, DBC, DBA, GSG; VNQ, IYR; UUP, FXE, FXY.
- **Asset classes:** equity (SPY, QQQ, IWM, DIA, EFA, EEM), bond, commodity,
  real estate, currency; equity is the dropped baseline; the 4 class dummies.
- **Features:** the 30 `PRICE_FEATURES` computed on the ETF adjusted prices
  with the same formulas as the stock builder; `beta_252`/`corr_252` use the
  equal-weight **stock cross-section** return as the market proxy; each ETF
  feature is winsorized/ranked against the **stock cross-section** per date
  (the stocks' existing features stay unchanged); the stock sector dummies
  (10) are 0 for ETFs; the 4 asset-class dummies. 44 features + intercept
  = 45.
- **Target:** the ETF `fwd5` = adjusted open-to-open over the same weekly
  entry/exit as the stocks; the ETF adjusted open = raw open ×
  `Adj Close/Close`.
- **Model/timing:** the audited pooled adaptive Kalman; the same open-time
  timing, weekly rebalance, 5.4 bps per side; the stocks and ETFs share the
  cross-section.
- **Benchmark:** the fixed weekly stock-only top-1 (`weekly_returns.parquet`).
- **Period:** 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
  `20261208`; HAC `L=10`.

---

## Task 1: Download and validate the ETF data

**Artifacts:**
- Create: `analysis/etf_universe_data.py`
- Reads: yfinance; the stock panel/signal dates/calendar
- Writes: `data/raw/prices/etf_universe_daily.parquet` (immutable),
  `data/derived/etf_universe/etf_weekly.parquet`

- [ ] **Step 1: Download**

For the 25 tickers, download daily OHLCV plus `Adj Close` (`yfinance`,
`auto_adjust=False`, period max). Save the raw parquet with provenance
(source, date, tickers) and a checksum. The adjusted open = open ×
Adj Close / Close.

- [ ] **Step 2: Build the weekly ETF panel**

For each weekly signal date, compute the 30 features on the ETF adjusted
prices with the stock builder's formulas; rank/winsorize each feature
against the stock cross-section at that date; compute `fwd5` from the
adjusted opens (entry at `pos+1`, exit at `pos+6`); add the sector dummies
(0) and the asset-class dummies.

- [ ] **Step 3: Validate**

Assert 25 tickers; the inception coverage; the ETF count per date; the
feature ranges [0,1]; no NaN in the design matrix after fills; the weekly
dates align with the stock signal dates; the ETF `fwd5` matches the
adjusted-open ratio for a sample. Expected: `25 tickers, 620 recorded
weeks, 45 columns, 0 NaN`.

- [ ] **Step 4: Commit**

---

## Task 2: Build the pooled tensor and reproduce the stock baseline

**Artifacts:**
- Create: `analysis/etf_universe_study.py` (data section)
- Reads: the stock weekly panel, the ETF weekly panel
- Writes: `data/derived/etf_universe/tensor.pkl`

- [ ] **Step 1: Merge**

Stack the stock and ETF rows by signal date; the stocks' asset-class dummy =
equity; the ETFs' class dummies; the sector dummies 0 for ETFs; the 45-feature
design; `min_names = 50`.

- [ ] **Step 2: Validate**

The stock-only 41-feature replay (the prior audited arm) must reproduce the
weekly top-1 and the benchmark metrics (43.11%, 1.032, −57.4% daily-marked).
The pooled design has 45 columns; the ETF rows have the expected dummies.

- [ ] **Step 3: Commit**

---

## Task 3: Implement the pooled replay and the diagnostics

**Artifacts:**
- Create: `analysis/etf_universe_study.py` (replay/metrics)
- Writes: `.../predictions.parquet`, `metrics.json`

- [ ] **Step 1: Pooled replay**

The `KFState(zeros(45), eye(45)*P0, Q0, R0)`; the audited timing; the top-1;
the returns; the stock-only benchmark.

- [ ] **Step 2: Top-k and costs**

The equal-weight top-k (k=3/5/10) using the same scores; the stock-only top-k
from the audited prior replay as the same-k benchmark; the per-ETF costs by
asset class (US equity 3 bp, taxable bond 4 bp, commodity 6 bp, international
equity 7 bp, currency 11.5 bp, allocation 39.1 bp; the SEC/Marshall
estimates) versus the flat 5.4 bps; the 100%/50% weekly replacement cost.

- [ ] **Step 3: Diagnostics**

The ETF share of top-1 picks; the optimizer's-curse check (the top-1 score
versus the top-k mean); the vol-normalized score (`mu/sigma`) as a
sensitivity; the ETF count per week; the common sample (2007+).

- [ ] **Step 4: Commit**

---

## Task 4: Synthetic validation

**Artifacts:**
- Create: `analysis/etf_universe_validate.py`
- Writes: `.../synthetic.json`

- [ ] **Step 1: Mixed-asset known-signal**

A synthetic cross-section with stocks and ETFs, asset-class dummies and a
known signal; the 45-feature Kalman must recover the ranking (Spearman ≥0.9)
and the top-1 match.

- [ ] **Step 2: Synthetic ETF placebo**

On the synthetic cross-section, shift the ETF part of the signal by one
period (destroying alignment) and confirm the pooled in-sample top-1
performance falls to the base; report. The real-data placebo is a
post-freeze diagnostic only.

- [ ] **Step 3: Commit**

---

## Task 5: Pre-registration gate and real run

- [ ] **Step 1: Freeze**

Invoke `science-superpowers:preregistering-analysis`; freeze the 25 ETFs,
the asset-class dummies, the feature construction, the 45-feature Kalman,
timing, costs, benchmark, decision rule, bootstrap, and diagnostics.
Execute only after the freeze.

- [ ] **Step 2: Run the pooled arm**

The 620 recorded weeks; the top-1 and top-k; the metrics; the bootstrap; the
decision; the diagnostics.

- [ ] **Step 3: Commit**

---

## Task 6: Report

- [ ] **Step 1: Write**

Bottom line, confirmatory result, top-k/cost/survivorship diagnostics, the
ETF share, the vol-normalized sensitivity, limitations, reproducibility,
decision.

---

## Researcher degrees of freedom closed

- The 25 ETFs and the asset-class mapping; the 4 dummies.
- The ETF feature construction (stock-cross-section ranks; the market proxy);
  the 45-feature design.
- The top-1 primary; the top-k (3/5/10) diagnostics; the per-ETF costs; the
  vol-normalized sensitivity.
- The timing, costs, benchmark, decision rule, bootstrap.
- No PIT ETF universe; the current list is the upper bound.

## Known limitations accepted

- The current ETF list is survivorship-biased; the full-sample CAGR is an
  upper bound.
- Yahoo adjusted prices are current-vintage and carry no delisting return or
  NAV premium/discount.
- The thin ETF cross-section (25 vs ~500 stocks); the pooled coefficients are
  stock-dominated; the asset-class dummies are intercepts, not class-specific
  slopes.
- 5.4 bps understates several ETF spreads; the per-ETF cost sensitivity is
  reported.
- The top-1 is an optimizer's curse; the top-k is the evidence-aligned
  comparison and is reported.
- ETF inception dates (several 2004–2007); the common sample starts ~2007;
  one inflation shock (2022) in the sample.
- NDX current membership and survivorship remain; low power (~60 pp/yr MDE).
