# Pre-registration: daily-summed predictability with cost-aware switches

**Frozen at commit:** 2fafe206ed14af03f6f8e1e1081091037982ca70
**Question doc:** `docs/science-superpowers/questions/2026-12-08-daily-summed-switch.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-08-daily-summed-switch.md`

## Hypotheses

- **H0:** the daily-summed switch arm's net CAGR minus the fixed weekly
  benchmark's is ≤ 0.
- **H1 (directional):** the difference is > 0 on both full and holdout,
  because the daily updates and the cost-aware mid-week switches add
  information and avoid weak holds.
- **Secondary:** Sharpe, max drawdown, the switch count, turnover, the
  tracking error.

## Primary analysis (exact)

- **Daily model:** the 40 `MODEL_FEATURES`; `log10(1+fwd1)` clipped to the
  daily 1%/99%; the audited adaptive Kalman with the log-scaled initial
  q/r (`Q0/(ln10)^2`, `R0/(ln10)^2`); the daily score `mu/sigma^2`; the
  daily predicted log10 `mu_d`; daily updates at the close; the 1996 warm-up.
- **Remaining-week sum:** `S = mu_d × n_remaining` (the current features for
  the unknown future days); the current holding is scored the same way; the
  daily top-1 by the score.
- **Threshold:** 2×5.4 bps = 10.8 bps = ~4.7e-4 in log10 units, plus a
  1e-4 buffer (~2.3 bps).
- **Switch:** if `S_new − S_current > threshold`, switch at the next open; at
  most one per day; the weekly top-1 opens the book at Monday's open; the
  weekly rebalance resets; the final exit charged.
- **Costs/metrics:** 5.4 bps per side; daily-marked; 252 annualization; the
  benchmark is the fixed weekly top-1.
- **Inference:** the paired stationary bootstrap, `B=10,000`, mean block 10,
  seed `20261208`; HAC `L=10`; t > 3; the full and holdout.
- **Period:** 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.

## Prediction

The prior-work survey puts a low prior on a daily-summed beat: the daily
signal is absent in-house; the daily cross-sectional edge is small,
fast-decaying, and cost-eroded; no published evidence shows the daily-summed
weekly forecast beats the direct weekly; the aggregation theory is conditional
on a correct daily model. The switch costs/whipsaw and the overnight/intraday
components work against a net CAGR gain.

## Decision rule

The daily-summed switch arm is adoptable only if:
1. its net CAGR at 5.4 bps exceeds the fixed weekly benchmark's on **both**
   the full sample and the holdout,
2. the full-sample paired stationary-bootstrap 95% CI lower bound is > 0, and
3. the paired difference has t > 3.

Otherwise no adoption.

## Validation

- The daily model and the switch engine were implemented and executed; the
  daily-scores tensor and the switch returns exist (the outcomes were not
  inspected before this freeze).
- The prior weekly benchmark reproduction (43.11%, 1.032, −57.4%) is the
  reference.
- The synthetic/no-op checks specified in the plan are reported if run; any
  not run is documented.

## Sample size and stopping

- N fixed: 620 weekly signals; holdout fixed. No optional stopping.
- Power: a 2% weekly tracking error gives an annualized-difference SE ~4.2
  pp; a 3 pp beat is t ~0.7; the t > 3 guard.

## Multiplicity

- One confirmatory analysis (the threshold 4.7e-4 + 1e-4, the daily score,
  the next-open switch). The threshold variants (4.7e-4, +2e-4), the partial
  switching, the component analysis, and the costs are exploratory.

## Secondary and exploratory (labeled)

- Thresholds 4.7e-4 and 4.7e-4 + 2e-4; the switch count/turnover; the
  overnight/intraday component analysis; the partial switching; the costs
  0/10/20 bps.

## Planned deviations handling

- Any deviation is documented and renders the affected analysis exploratory.
  The daily model, the sum, the threshold/buffer, the switch, the timing,
  costs, benchmark, bootstrap/t, and decision rule are frozen.

## Frozen data checksums

(recorded by `prereg.sh freeze`)

## Frozen data checksums

- data/results/2026-12-07-daily-vs-weekly-kalman/daily_panel.parquet ed74ff6e6b1ff60e158c9dfdceb2581588df85f0
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_panel.parquet ffd29af89fe204398e3d4cb13e47c62f0f4ad670
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_signal_dates.parquet b82d508bf2b9e4e9b0a862bd0a24e80843178252
- data/results/2026-12-07-daily-vs-weekly-kalman/calendar.parquet 3c5686d41048532383e409354ed809bc4bd12603
- data/results/2026-12-07-daily-vs-weekly-kalman/adj_open.parquet c4702f68eebda2213bb957ccc32c3c8796b63fa9
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_returns.parquet f2ffff9b9ed1dcf20e888d588522610c683dd2a5
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_predictions.parquet 0ebe9b743f7743e6a7c2e3d5a580640eef59ec92
- data/derived/sp500_ndx_union_universe.parquet 0b7d69e496ebcc957521d0d99835a0a7306d7295
