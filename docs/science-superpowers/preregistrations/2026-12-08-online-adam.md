# Pre-registration: online Adam network for the weekly top-1

**Frozen at commit:** 8519261312e29504d397c8443a89764b02f1469d
**Question doc:** `docs/science-superpowers/questions/2026-12-08-online-adam.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-08-online-adam.md`

## Hypotheses

- **H0:** the online Adam network's net top-1 CAGR minus the fixed weekly
  Kalman's is ≤ 0.
- **H1 (directional):** the difference is > 0 on both full and holdout,
  because the online nonlinear learner tracks the drift and captures
  interactions the linear filter cannot.
- **Secondary:** Sharpe, max drawdown, turnover, the 52-week rolling rank IC,
  the NIS.

## Primary analysis (exact)

- **Network:** 40 `MODEL_FEATURES` → 8 tanh → 2 outputs (mu, log sigma^2);
  346 weights. Init `W1 ~ N(0,1/40)`, `W2 ~ N(0,1/8)`, biases 0; seed
  `20261208`; `sigma^2 = exp(clip(logvar, log 1e-6, log 0.25))`.
- **Loss:** the Gaussian NLL `0.5*[log sigma^2 + (y-mu)^2/sigma^2]`, mean over
  the cross-section.
- **Training:** online weekly Adam, **1 pass**, the full cross-section, the
  audited open-time timing, learning rate **1e-3**, beta1 0.9, beta2 0.999,
  eps 1e-8; the moment state persists across weeks; the warm-up from 1996.
- **Score:** `mu/sigma^2`; top-1; weekly execution, 5.4 bps per side;
  daily-marked; 252 annualization.
- **Benchmark:** the fixed weekly Kalman top-1.
- **Period:** 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10,
  seed `20261208`; HAC `L=10`.

## Prediction

The prior-work survey puts a low prior on a net-CAGR beat: direct
online-Adam-vs-adaptive-filter evidence is thin; GXK's best monthly R^2 is
~0.40%; costs erode it; a 5-10 pp CAGR beat is about one SE over 620 weeks;
the top-1 is a winner's curse. The fixed weekly Kalman is already adaptive
(the q/r random walk).

## Decision rule

The online Adam arm is adoptable only if:
1. its net CAGR at 5.4 bps exceeds the fixed weekly benchmark's on **both**
   the full sample and the holdout, and
2. the full-sample paired stationary-bootstrap 95% CI lower bound for the
   CAGR difference is > 0.

Otherwise no adoption.

## Validation (before the real run)

- Analytic gradients vs central finite differences: max relative error
  3.2e-7 (pass).
- Adam on a quadratic synthetic objective: 98% loss reduction over 2,000
  steps (pass).
- Synthetic nonlinear mean/variance recovery: rank 0.971; NIS 0.55 (pass).
- Data: 620 recorded dates, 40 features, finite X/y.

## Sample size and stopping

- N fixed: 620 recorded weekly signals; holdout fixed. No optional stopping.
- Power: a 5-10 pp CAGR beat or a 0.3-0.4 Sharpe difference is about one SE;
  the holdout and CI are the guard; t > 3 is reported.

## Multiplicity

- One confirmatory analysis (the mu/sigma^2 score at 5.4 bps). The score
  decomposition (mu, 1/sigma^2, mu/sigma), the state-reset, the placebo, the
  LR/pass/seed variants, and the cost levels are exploratory and reported,
  not selected.

## Secondary and exploratory (labeled)

- Score decomposition: mu, 1/sigma^2, mu/sigma, mu/sigma^2 top-1 metrics.
- State-reset (weekly Adam state reset), the within-date label-shuffle
  placebo, the LR grid 1e-4/1e-3/1e-2, passes 1/3, an alternate seed, and
  costs 0/10/20 bps.
- The rolling/expanding batch baselines and the vol/BAB-neutral alphas were
  specified in the plan; if not run they are documented as not run.

## Planned deviations handling

- Any deviation is documented and renders the affected analysis exploratory.
  The network, init, NLL, online Adam (LR 1e-3, 1 pass, persistent state),
  score, timing, costs, benchmark, bootstrap, and decision rule are frozen.

## Frozen data checksums

(recorded by `prereg.sh freeze`)

## Frozen data checksums

- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_panel.parquet ffd29af89fe204398e3d4cb13e47c62f0f4ad670
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_signal_dates.parquet b82d508bf2b9e4e9b0a862bd0a24e80843178252
- data/results/2026-12-07-daily-vs-weekly-kalman/calendar.parquet 3c5686d41048532383e409354ed809bc4bd12603
- data/results/2026-12-07-daily-vs-weekly-kalman/adj_open.parquet c4702f68eebda2213bb957ccc32c3c8796b63fa9
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_returns.parquet f2ffff9b9ed1dcf20e888d588522610c683dd2a5
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_predictions.parquet 0ebe9b743f7743e6a7c2e3d5a580640eef59ec92
- data/derived/sp500_ndx_union_universe.parquet 0b7d69e496ebcc957521d0d99835a0a7306d7295
