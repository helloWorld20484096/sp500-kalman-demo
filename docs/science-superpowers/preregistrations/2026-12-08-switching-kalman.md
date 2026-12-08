# Pre-registration: 3-state switching Kalman on the weekly top-1

**Frozen at commit:** 1a88217d7807601dbdb646c1e1273104635dfc61
**Question doc:** `docs/science-superpowers/questions/2026-12-08-switching-kalman.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-08-switching-kalman.md`

## Hypotheses

- **H0:** the 3-state switching arm's net top-1 CAGR minus the fixed weekly
  benchmark's is ≤ 0.
- **H1 (directional):** the difference is > 0 on both the full sample and the
  holdout, because regime-specific coefficient dynamics capture changing
  cross-sectional relationships.
- **Secondary:** net Sharpe, max drawdown, turnover, regime diagnostics.

## Primary analysis (exact)

- **Model:** 3-state IMM; each regime has a 41-dimensional coefficient vector
  (intercept + 40 `MODEL_FEATURES`), `Q_j = q_j·I` with
  `q_j ∈ {0.25, 1, 4} × 1e-6`, and `r_j ∈ {0.75, 1, 1.33} × 0.0025`.
- **Transition:** 3×3 with diagonal 0.98, off-diagonal 0.01.
- **Initial state:** all regimes `β=0`, `P=10·I`, regime probabilities 1/3.
- **Filter:** IMM (GPB2 as the exactness reference; GPB1 and a 2-state IMM as
  baselines). The regime evidence is the **joint** weekly cross-sectional
  likelihood (Woodbury); one regime update per week; **filtered**
  probabilities only; no smoothing, no look-ahead.
- **Data:** the audited weekly cross-sections; `y = fwd5` clipped to the
  cross-sectional 1%/99% quantiles at each applied label; features filled
  with 0.5; `min_names = 50`; warm-up from 1996; scores recorded from
  2015-01-02.
- **Timing/execution:** at each signal date apply the prior labels whose
  `exit <= entry open`, then score; entry at the next open; exit at the next
  weekly entry (`pos+6`); identical to the audited weekly arm.
- **Costs/metrics:** 5.4 bps per side; daily-marked open-to-open returns;
  252-day annualization; full 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.
- **Benchmark:** the audited fixed weekly top-1 daily-marked returns
  (`weekly_returns.parquet`).

## Prediction

The prior-work survey puts a low prior on beating the 43.1% net CAGR on both
periods; the more likely effect is risk reduction. The beat-CAGR bar is kept
as the user's decision; Sharpe/MDD are reported as secondary.

## Decision rule

The switching arm is adoptable only if:
1. its net CAGR at 5.4 bps exceeds the fixed weekly benchmark's on **both**
   the full sample and the holdout, and
2. the full-sample paired stationary-bootstrap 95% CI lower bound for the
   CAGR difference is > 0 (`B=10,000`, mean block 10, seed `20261208`).

Otherwise no adoption. No post-hoc threshold or period changes.

## Validation gate (revised before freezing)

- **Exactness (pass):** T=10 exact enumeration; IMM ΔlogL 5e-4 nats, GPB2
  2e-4; regime posterior max difference 2e-4.
- **Recovery (pass):** 100-rep Monte Carlo, mean `P(true|y)=0.868`, argmax
  accuracy 0.874.
- **Forecast (pass):** paired out-of-sample log-score gain over a single
  Kalman, p≈0.
- **Documented calibration limitations (not gates):** 90% coefficient
  interval coverage 0.785; the PIT KS rejects at ~3.6M observations
  (over-powered); on a single-regime null the filter's mean max regime
  probability is 0.986 (the fixed spreads always select a regime), while its
  log-score loss is 8e-5.
- The objective outcome remains the real-data net-CAGR comparison.

## Sample size and stopping

- N fixed: 620 recorded weekly signals; holdout fixed. No optional stopping.
- Power: the in-house MDE is about 60 pp/yr; the CAGR contrast is the test.

## Multiplicity

- One confirmatory model (3-state IMM). The GPB2/GPB1/2-state/pooled
  baselines and any sensitivity are exploratory and reported, not selected.

## Secondary and exploratory (labeled)

- GPB2, GPB1, 2-state IMM; regime diagnostics (persistence, max probability,
  switch frequency); cost 0/10/20 bps.
- The exact cross-sectional Hamilton baseline is secondary: the
  `statsmodels.MarkovRegression` filter is univariate time-series, not a
  cross-sectional regime regression, so it is reported as not run unless a
  custom Hamilton filter is validated.

## Planned deviations handling

- Any deviation is documented and renders the affected analysis exploratory.
  The IMM, q/r spreads, transition, initial state, feature tensor, timing,
  costs, benchmark, bootstrap, and decision rule are frozen.

## Frozen data checksums

(recorded by `prereg.sh freeze`)

## Frozen data checksums

- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_panel.parquet ffd29af89fe204398e3d4cb13e47c62f0f4ad670
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_signal_dates.parquet b82d508bf2b9e4e9b0a862bd0a24e80843178252
- data/results/2026-12-07-daily-vs-weekly-kalman/calendar.parquet 3c5686d41048532383e409354ed809bc4bd12603
- data/results/2026-12-07-daily-vs-weekly-kalman/adj_open.parquet c4702f68eebda2213bb957ccc32c3c8796b63fa9
- data/results/2026-12-07-daily-vs-weekly-kalman/adj_close.parquet 4dba949c5296744683ef524115330b1fc93bea6e
- data/results/2026-12-07-daily-vs-weekly-kalman/daily_panel.parquet ed74ff6e6b1ff60e158c9dfdceb2581588df85f0
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_returns.parquet f2ffff9b9ed1dcf20e888d588522610c683dd2a5
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_predictions.parquet 0ebe9b743f7743e6a7c2e3d5a580640eef59ec92
- data/derived/sp500_ndx_union_universe.parquet 0b7d69e496ebcc957521d0d99835a0a7306d7295
