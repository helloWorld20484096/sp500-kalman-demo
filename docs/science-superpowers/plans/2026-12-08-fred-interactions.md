# FRED macro interactions in the weekly cross-sectional Kalman: analysis plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with
> `science-superpowers:preregistering-analysis` BEFORE execution. Then use
> `science-superpowers:subagent-driven-analysis` (recommended) or
> `science-superpowers:executing-analysis` to run it step-by-step. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Question:** Does the pooled weekly Kalman top-1 with all 80 FRED × stock
interactions (16 macro series × 5 stock characteristics) beat the fixed weekly
41-feature model on net CAGR at 5.4 bps per side, on both the full sample and
the holdout?

**Design:** Observational, longitudinal; the 121-feature arm and the fixed
weekly 41-feature benchmark use the same target, universe, timing, execution,
costs and rebalance. The only change is the added interaction features.

**Data:** `weekly_panel.parquet` (40 features + `fwd5`),
`data/derived/fred_weekly.parquet` (16 macro series, final-vintage),
`weekly_signal_dates.parquet`, `calendar.parquet`, `adj_open.parquet`,
`weekly_returns.parquet`, `weekly_predictions.parquet`, the union universe.
Period 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.

**Primary analysis:** the pooled adaptive Kalman with 121 coefficients
(intercept + 40 base + 80 interactions), the same self-tuning q/r and target
`fwd5`, weekly top-1, versus the fixed weekly 41-feature arm; net daily-marked
CAGR at 5.4 bps.

**Decision rule:** the 80-interaction arm is adoptable only if it beats the
fixed weekly benchmark on net CAGR on **both** the full sample and the
holdout, and the full-sample paired stationary-bootstrap 95% CI lower bound
is > 0. Otherwise no adoption.

---

## 0. Fixed conventions

- **Macro:** the 16 series in `fred_weekly.parquet` with the builder's
  publication lags (daily 1, weekly 7, monthly 45); final-vintage.
- **Stock characteristics:** `mom_63`, `mom_252`, `vol_60`, `beta_252`,
  `dist_high_252`.
- **Interactions:** `macro_z × (stock_feature − 0.5)`, where each macro series
  is z-scored on an **expanding window through the prior week**, minimum 52
  weeks of history (causal). The 80 columns are added to the 40
  `MODEL_FEATURES`; base features filled 0.5; interactions filled 0.0 if
  missing; `min_names = 50`.
- **Model:** the audited pooled adaptive Kalman (`adaptive_kalman.KFState`);
  random-walk coefficients; self-tuning q/r; target `fwd5`; initial `Q0`,
  `R0`, `P0 = 10`; state dimension 121.
- **Timing:** the audited open-time replay — apply prior labels whose exit is
  at or before the entry open, then score; record from 2015-01-02; entry at
  the next open; exit at `pos+6`.
- **Execution/metrics:** 5.4 bps per side; daily-marked open-to-open returns;
  252 annualization; full 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.
- **Benchmark:** the audited fixed weekly 41-feature daily-marked arm.
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
  `20261208`; HAC `L=10`; MDE from the realized difference.

---

## Task 1: Build and validate the interaction tensor

**Artifacts:**
- Create: `analysis/fred_interaction_data.py`
- Reads: the weekly panel, `fred_weekly`, the signal dates/calendar
- Writes: `data/derived/fred_interaction/tensor.pkl`

- [ ] **Step 1: Build**

Merge `fred_weekly` on the signal date; compute each macro's expanding
mean/std through the prior week (minimum 52 weeks) and the z-score; build the
80 interactions `macro_z × (stock − 0.5)`; append to the 40 base features.
Build the cross-sections with a feature-list-aware version of
`build_cross_sections` (base fill 0.5, interactions fill 0.0, finite labels,
≥50 names).

- [ ] **Step 2: Validate**

Assert 1,611 cross-sections (1996 → 2026), 620 recorded dates, 121 features,
`50 <= n_t <= 1200`, no NaN/inf in the design matrix, and 80 interaction
columns. Expected: `620 recorded, 121 columns, 0 NaN`.

- [ ] **Step 3: No-look-ahead check**

Perturb the future macro values and confirm the interactions at earlier
dates are unchanged (the expanding z uses only data through the prior week).

- [ ] **Step 4: Commit**

---

## Task 2: Implement the 121-feature replay

**Artifacts:**
- Create: `analysis/fred_interaction_study.py`
- Reads: the tensor, prices, returns
- Writes: `.../predictions.parquet`, `metrics.json`

- [ ] **Step 1: Replay**

Copy the audited `replay_weekly` timing. State
`KFState(beta=zeros(121), P=eye(121)*10, q=Q0, r=R0)`. At each signal date,
apply the prior labels whose exit is at or before the entry open (clip `y` at
the cross-sectional 1%/99%); score the current cross-section; take the
top-1; record signal date, ticker, `mu`, `var`, `score`, `fwd`, entry/exit.

- [ ] **Step 2: Validate the pipeline**

The 41-feature replay (without interactions) must reproduce the prior weekly
top-1 and the benchmark metrics (43.11%, 1.032, −57.4% daily-marked); this
proves the timing/features are audited. The 121-feature design matrix has the
expected 80 interaction columns.

- [ ] **Step 3: Commit**

---

## Task 3: Synthetic validation

**Artifacts:**
- Create: `analysis/fred_interaction_validate.py`
- Writes: `.../synthetic.json`

- [ ] **Step 1: Known-signal filter**

Synthetic weekly cross-sections with 121 features and a known signal; the
audited adaptive Kalman must recover the ranking (Spearman ≥ 0.9) and the
top-1 match. This validates the high-dimensional filter.

- [ ] **Step 2: Interaction placebo**

Permute the macro series across dates (destroying the timing but preserving
the marginal distribution) and confirm the in-sample fit does not improve
beyond the base model; report.

- [ ] **Step 3: Commit**

---

## Task 4: Real-data metrics (after pre-registration)

- [ ] **Step 1: Run the 121-feature replay**

Build the records; run `weekly_daily_returns`; the benchmark is
`weekly_returns.parquet`; align on common dates.

- [ ] **Step 2: Metrics**

Net CAGR, Sharpe, max drawdown, turnover, full and holdout; the paired
bootstrap; MDE; the q/r path.

- [ ] **Step 3: Validate**

The benchmark metrics match the prior weekly arm; the 121-feature arm one row
per trading day; costs correct.

- [ ] **Step 4: Commit**

---

## Task 5: Sensitivities (reported, not decision-driving)

- [ ] **Step 1: Macro-block reductions**

The 2-4 macro principal components × 5 characteristics (10-20 interactions);
the 9-interaction small set (credit_baa, vix_log, term_spread × beta_252,
vol_60, mom_12_1); the prior 50-interaction set; the raw-macro (unstandardized)
version.

- [ ] **Step 2: Vintage split and costs**

The market-priced series (term_spread, term_3m, credit_baa, vix_log, dff_chg,
dgs10_chg, dollar_ret, oil_ret) versus the revised statistical-agency series
(nfci, cpi_yoy, unrate, indpro_yoy, umich, claims_chg, walcl_yoy,
payrolls_yoy); costs 0/10/20 bps.

- [ ] **Step 3: Commit**

---

## Task 6: Pre-registration gate and report

- [ ] **Step 1: Freeze**

Invoke `science-superpowers:preregistering-analysis`; freeze the 80
interactions, the expanding z-score, the 121-feature Kalman, timing, costs,
benchmark, decision rule, bootstrap, and sensitivity set. Execute only after
the freeze.

- [ ] **Step 2: Report**

Bottom line, confirmatory result, mechanism (which interactions load), the
sensitivities, the vintage limitation, reproducibility, decision.

---

## Researcher degrees of freedom closed

- The 16 macro series, the 5 stock characteristics, the 80 interactions.
- The expanding z-score (prior week, min 52) and fills.
- The 121-feature Kalman, timing, execution, costs, benchmark.
- The decision rule and bootstrap.
- The sensitivity set; no data-driven selection of the primary.

## Known limitations accepted

- Final-vintage FRED revisions are look-ahead; the result is an upper bound.
- 121 coefficients on 620 weeks; the interaction coefficients are identified
  from time-series variation; the effective sample is smaller than 620.
- The documented macro channels are short-leg/market-neutral; a long-only
  top-1 may show risk/regime effects but not a CAGR gain.
- The publication lags are approximated; release-date alignment would be
  better.
- NDX current membership and survivorship remain; low power (~60 pp/yr MDE).
