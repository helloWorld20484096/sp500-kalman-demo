# Pre-registration: stocks + multi-asset ETFs in the weekly top-1

**Frozen at commit:** f4035b4324ed2b5d375bdf1b87674dda40f65dc1
**Question doc:** `docs/science-superpowers/questions/2026-12-08-etf-universe.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-08-etf-universe.md`

## Hypotheses

- **H0:** the pooled stocks+ETFs top-1's net CAGR minus the stock-only
  benchmark's is ≤ 0.
- **H1 (directional):** the difference is > 0 on both the full sample and the
  holdout, because cross-asset trends add eligible high-score names in
  equity-weak periods.
- **Secondary:** Sharpe, max drawdown, turnover, the ETF share of top-1
  picks, the top-k (3/5/10) returns, the per-ETF costs.

## Primary analysis (exact)

- **Universe:** the union stock panel plus the 25 ETFs SPY, QQQ, IWM, DIA,
  EFA, EEM; TLT, IEF, SHY, LQD, HYG, TIP, BND, EMB; GLD, SLV, USO, DBC, DBA,
  GSG; VNQ, IYR; UUP, FXE, FXY. The stock panel's GLD row is excluded to avoid
  duplicating the ETF.
- **Features:** the 30 `PRICE_FEATURES` computed on the ETF adjusted prices
  with the stock formulas; each ETF feature winsorized/ranked against the
  stock cross-section at the same date; `beta_252`/`corr_252` use the
  equal-weight stock market; the 10 stock sector dummies are 0 for ETFs; the
  4 asset-class dummies (`class_bond`, `class_commodity`,
  `class_real_estate`, `class_currency`; equity baseline) are 0 for stocks.
  44 features + intercept = 45.
- **Target:** the ETF `fwd5` from the adjusted open (`open × Adj Close /
  Close`) over the same weekly entry/exit; the stock `fwd5` from the prior
  panel.
- **Model:** the audited pooled adaptive Kalman; random-walk coefficients;
  self-tuning q/r; `Q0=1e-6`, `R0=0.0025`, `P0=10`; state dimension 45.
- **Timing:** the audited open-time replay — apply prior labels whose exit is
  at or before the entry open, then score; record from 2015-01-02; entry at
  the next open; exit at `pos+6`.
- **Costs/metrics:** 5.4 bps per side; daily-marked open-to-open returns;
  252 annualization; full 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.
- **Benchmark:** the fixed weekly stock-only top-1 (`weekly_returns.parquet`).
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
  `20261208`; HAC `L=10`.

## Prediction

The prior-work survey puts a low prior on the concentrated top-1: cross-asset
trend is a diversified strategy; asset-level trend is weak (Huang et al.
2020); the current 25-name list is a survivorship upper bound; 5.4 bps
understates several ETF spreads. A full-sample beat driven by 2008/2022 would
be concentration risk.

## Decision rule

The pooled arm is adoptable only if:
1. its net CAGR at 5.4 bps exceeds the stock-only benchmark's on **both** the
   full sample and the holdout, and
2. the full-sample paired stationary-bootstrap 95% CI lower bound for the
   CAGR difference is > 0.

Otherwise no adoption. Any beat is explicitly a survivor-set upper bound; the
top-k/cost diagnostics are reported alongside.

## Validation (before the real run)

- **Data:** 1,612 signal dates; 620 recorded weeks; 45 features; 391–539
  names per week; all 25 ETFs present from 2010-11-26; all design matrices
  finite.
- **Known-signal filter:** the 45-feature adaptive Kalman recovers a
  synthetic signal (Spearman 0.9923; top-1 match).
- **ETF placebo:** the synthetic placebo does **not** discriminate (the
  synthetic ETF signal is shared with the stock features, so the one-week
  shift is masked); this is documented as a validation limitation, not a
  gate. The real-data placebo is a post-freeze diagnostic.

## Sample size and stopping

- N fixed: 620 recorded weekly signals; holdout fixed. No optional stopping.
- Power: the in-house MDE is about 60 pp/yr; the CAGR contrast is the test.

## Multiplicity

- One confirmatory analysis (the pooled top-1 at 5.4 bps). The top-k (3/5/10),
  per-ETF costs, ETF share, common sample, and any sensitivity are
  exploratory and reported, not selected.

## Secondary and exploratory (labeled)

- Top-k (3/5/10) pooled vs stock-only; per-ETF class costs; the ETF share of
  top-1 picks; the common sample (2010-11-26 for all 25); costs 0/10/20 bps.
- The minimal 10-ETF list, the ETF-proxy-feature variant, and the
  vol-normalized score were specified in the plan but are not run in the
  primary execution; if run later they are exploratory.

## Planned deviations handling

- Any deviation is documented and renders the affected analysis exploratory.
  The 25 ETFs, feature construction, 45-feature model, timing, costs,
  benchmark, bootstrap, and decision rule are frozen.

## Frozen data checksums

(recorded by `prereg.sh freeze`)

## Frozen data checksums

- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_panel.parquet ffd29af89fe204398e3d4cb13e47c62f0f4ad670
- data/raw/prices/etf_universe_daily.parquet 14b88f4488358549e513c7b2aa9fc9a9872f02ba
- data/derived/etf_universe/etf_weekly.parquet 843be729268bc3ff646b1016d69d03efc1410c47
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_signal_dates.parquet b82d508bf2b9e4e9b0a862bd0a24e80843178252
- data/results/2026-12-07-daily-vs-weekly-kalman/calendar.parquet 3c5686d41048532383e409354ed809bc4bd12603
- data/results/2026-12-07-daily-vs-weekly-kalman/adj_open.parquet c4702f68eebda2213bb957ccc32c3c8796b63fa9
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_returns.parquet f2ffff9b9ed1dcf20e888d588522610c683dd2a5
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_predictions.parquet 0ebe9b743f7743e6a7c2e3d5a580640eef59ec92
- data/derived/sp500_ndx_union_universe.parquet 0b7d69e496ebcc957521d0d99835a0a7306d7295
