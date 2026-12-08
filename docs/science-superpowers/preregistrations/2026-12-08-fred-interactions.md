# Pre-registration: FRED macro interactions in the weekly Kalman

**Frozen at commit:** 7b202966fa99a1474b64e90282546badb22f53b8
**Question doc:** `docs/science-superpowers/questions/2026-12-08-fred-interactions.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-08-fred-interactions.md`

## Hypotheses

- **H0:** the 80-interaction model's net top-1 CAGR minus the fixed weekly
  41-feature benchmark's is ≤ 0.
- **H1 (directional):** the difference is > 0 on both the full sample and the
  holdout, because macro-conditioned slopes capture state-dependent
  cross-sectional predictability.
- **Secondary:** net Sharpe, max drawdown, turnover, the q/r path.

## Primary analysis (exact)

- **Macro:** the 16 series in `data/derived/fred_weekly.parquet`
  (`term_spread`, `term_3m`, `credit_baa`, `vix_log`, `nfci`, `dff_chg`,
  `dgs10_chg`, `dollar_ret`, `oil_ret`, `cpi_yoy`, `unrate`, `indpro_yoy`,
  `umich`, `claims_chg`, `walcl_yoy`, `payrolls_yoy`); final-vintage with the
  builder's publication lags (daily 1, weekly 7, monthly 45).
- **Stock characteristics:** `mom_63`, `mom_252`, `vol_60`, `beta_252`,
  `dist_high_252`.
- **Interactions:** `macro_z × (stock_feature − 0.5)`, with each macro
  z-scored on an expanding window through the prior week (minimum 52 weeks);
  the 80 columns are added to the 40 `MODEL_FEATURES`; base filled 0.5,
  interactions filled 0.0; `min_names = 50`.
- **Model:** the audited pooled adaptive Kalman; random-walk coefficients;
  self-tuning q/r; target `fwd5`; `Q0 = 1e-6`, `R0 = 0.0025`, `P0 = 10`;
  state dimension 121.
- **Timing:** audited open-time replay — apply prior labels whose exit is at
  or before the entry open, then score; record from 2015-01-02; entry at the
  next open; exit at `pos+6`.
- **Costs/metrics:** 5.4 bps per side; daily-marked open-to-open returns;
  252 annualization; full 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.
- **Benchmark:** the audited fixed weekly 41-feature daily-marked arm.
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
  `20261208`; HAC `L=10`; MDE from the realized difference.

## Prediction

The prior-work survey puts a low prior on a long-only top-1 CAGR gain: the
documented macro interactions are concentrated in short legs, market-neutral
factor timing, and announcement windows (Stambaugh-Yu-Yuan 2012; Daniel &
Moskowitz 2016; Haddad-Kozak-Santosh 2020), and the in-house 50-interaction
holdout was −7.4%. The final-vintage FRED revisions are look-ahead, so a
positive result is an upper bound.

## Decision rule

The 80-interaction arm is adoptable only if:
1. its net CAGR at 5.4 bps exceeds the fixed weekly benchmark's on **both**
   the full sample and the holdout, and
2. the full-sample paired stationary-bootstrap 95% CI lower bound for the
   CAGR difference is > 0.

Otherwise no adoption. No post-hoc threshold or period changes.

## Validation (before the real run)

- **No-look-ahead z:** perturbing future FRED values leaves the earlier
  z-scores unchanged (max abs diff 0.0).
- **Known-signal filter:** the 121-feature adaptive Kalman recovers a
  synthetic signal (Spearman 0.9944; top-1 match).
- **Alignment placebo:** aligned interactions rank-recover 0.9993; the
  date-permuted macro ranks 0.0028.
- **Data:** 1,611 cross-sections (1996 → 2026), 620 recorded dates, 121
  features, 80 interactions, 172–514 names, all finite.

## Sample size and stopping

- N fixed: 620 recorded weekly signals; holdout fixed. No optional stopping.
- Power: the in-house MDE is about 60 pp/yr; the CAGR contrast is the test.

## Multiplicity

- One confirmatory analysis (full 80 interactions). The prior-50, small-9,
  market-40, and revised-40 interaction sets, and the cost levels, are
  exploratory and reported, not selected. No data-driven selection of the
  primary.

## Secondary and exploratory (labeled)

- Prior-50, small-9, market-priced-40, revised-40 interaction sets; costs
  0/10/20 bps; the q/r path.
- The PCA macro block and the raw-macro versions were specified in the plan
  but are not run in the primary execution; if run later they are
  exploratory.

## Planned deviations handling

- Any deviation is documented and renders the affected analysis exploratory.
  The 80 interactions, the expanding z, the 121-feature model, timing, costs,
  benchmark, bootstrap, and decision rule are frozen.

## Frozen data checksums

(recorded by `prereg.sh freeze`)

## Frozen data checksums

- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_panel.parquet ffd29af89fe204398e3d4cb13e47c62f0f4ad670
- data/derived/fred_weekly.parquet e118d9a30f26b7735dc3492ac5618b9416f9216e
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_signal_dates.parquet b82d508bf2b9e4e9b0a862bd0a24e80843178252
- data/results/2026-12-07-daily-vs-weekly-kalman/calendar.parquet 3c5686d41048532383e409354ed809bc4bd12603
- data/results/2026-12-07-daily-vs-weekly-kalman/adj_open.parquet c4702f68eebda2213bb957ccc32c3c8796b63fa9
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_returns.parquet f2ffff9b9ed1dcf20e888d588522610c683dd2a5
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_predictions.parquet 0ebe9b743f7743e6a7c2e3d5a580640eef59ec92
- data/derived/sp500_ndx_union_universe.parquet 0b7d69e496ebcc957521d0d99835a0a7306d7295
