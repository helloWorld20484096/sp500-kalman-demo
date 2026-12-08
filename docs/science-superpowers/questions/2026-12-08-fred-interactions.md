# FRED macro interactions in the weekly cross-sectional Kalman

**Research question:** Does the pooled weekly Kalman top-1 with all 80 FRED ×
stock interactions (16 macro series × 5 stock characteristics) beat the fixed
weekly 41-feature model on net CAGR at 5.4 bps per side, on both the full
sample and the holdout?

**Background / motivation:** Macro series are identical across stocks within
a week, so raw macro columns shift every prediction equally and cannot change
the top-1 ranking. The macro has to enter through interactions with stock
characteristics. The in-house precedent (`analysis/kalman_macro_study.py`)
used 10 macro × 5 stock = 50 interactions on the S&P past-members panel,
holdout-only, and underperformed the equal-weight benchmark (−7.4% vs +14.7%
fees-only). That study did not compare against the weekly top-1 or run the
full sample. The FRED data is final-vintage with approximated publication lags
(daily 1 day, weekly 7, monthly 45), so a positive result is an upper bound
until ALFRED vintages are used.

**Hypotheses:**

- **H0:** the 80-interaction model's net top-1 CAGR minus the fixed weekly
  benchmark's is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0 on both the full
  sample and the holdout, because macro-conditioned slopes capture
  state-dependent cross-sectional predictability.
- **Secondary:** net Sharpe, max drawdown, turnover, the q/r path.

**Population & unit of analysis:**

- **Unit:** one weekly top-1 position, selected by the 121-feature Kalman;
  weekly rebalance.
- **Universe:** S&P 500 PIT + Nasdaq-100 current membership (NDX is a
  look-ahead upper bound), the same union panel as the prior weekly study.
- **Period:** weekly entries 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.

**Key variables (operationalized):**

- **Macro:** the 16 series in `data/derived/fred_weekly.parquet`:
  `term_spread`, `term_3m`, `credit_baa`, `vix_log`, `nfci`, `dff_chg`,
  `dgs10_chg`, `dollar_ret`, `oil_ret`, `cpi_yoy`, `unrate`, `indpro_yoy`,
  `umich`, `claims_chg`, `walcl_yoy`, `payrolls_yoy`; the builder's
  publication lags (daily 1 day, weekly 7, monthly 45) are used; the values
  are final-vintage.
- **Stock characteristics:** `mom_63`, `mom_252`, `vol_60`, `beta_252`,
  `dist_high_252`.
- **Interactions:** `macro_z × (stock_feature − 0.5)`, with each macro series
  z-scored on an **expanding window** using data through the prior week
  (minimum 52 weeks of history) to keep the construction causal and the
  interactions on a common scale. The raw-macro version is a sensitivity.
- **Model:** the pooled adaptive Kalman with 121 coefficients (intercept + 40
  `MODEL_FEATURES` + 80 interactions); the same self-tuning q/r, target
  `fwd5`, audited open-time timing, weekly rebalance, and 5.4 bps per side.
- **Outcome (primary):** net CAGR at 5.4 bps; the benchmark is the fixed
  weekly 41-feature arm. Sharpe and max drawdown are secondary.
- **Covariates / controls:** identical universe, target, timing, execution
  and costs; the only change is the added interaction features.
- **Pre-specified sensitivities (reported, not decision-driving):** the prior
  50-interaction set; a 9-interaction small set (credit_baa, vix_log,
  term_spread × beta_252, vol_60, mom_12_1); the raw-macro version; costs
  0/10/20 bps.

**What counts as an answer:** The 80-interaction model is adoptable only if
it beats the fixed weekly benchmark on net CAGR on **both** the full sample
and the holdout, with the full-sample paired stationary-bootstrap 95% CI
lower bound > 0. A risk improvement alone does not satisfy this bar. Exact
rules are frozen in pre-registration.

**Scope & exclusions:**

- Out of scope: macro regime/exposure timing; joint macro state variables;
  shorting; changes to the base features, target, timing, costs, or universe.
- Risks: 80 interactions on 620 weekly cross-sections is parameter-hungry;
  the 121-dimensional Kalman state is a large model; final-vintage FRED
  revisions are look-ahead, so the result is an upper bound; the prior
  in-house macro study was negative; the publication lags are approximated.

**Open questions for prior-work survey:** macro-return predictability
interactions (credit spread × beta, VIX × momentum, term spread ×
value/volatility); vintage look-ahead and ALFRED; high-dimensional
Kalman/state-space overfitting; prior effect sizes.
