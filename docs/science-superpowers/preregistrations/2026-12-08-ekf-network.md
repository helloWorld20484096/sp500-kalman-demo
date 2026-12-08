# Pre-registration: small EKF-trained network for the weekly top-1

**Frozen at commit:** 880b963c78384a9c2f996a72bcfe366a30f0f856
**Question doc:** `docs/science-superpowers/questions/2026-12-08-ekf-network.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-08-ekf-network.md`

## Hypotheses

- **H0:** the EKF network's net top-1 CAGR minus the fixed weekly Kalman's
  is ≤ 0.
- **H1 (directional):** the difference is > 0 on both full and holdout,
  because the 8-unit nonlinearity captures interactions the linear filter
  cannot.
- **Secondary:** Sharpe, max drawdown, turnover, rank IC, the EKF q/r path.

## Primary analysis (exact)

- **Network:** the 40 `MODEL_FEATURES` → 8 tanh → 1 linear; 337 weights
  (W1 8×40, b1 8, w2 8, b2 1). `W1 ~ N(0, 1/40)`, `w2 ~ N(0, 1/8)`, the
  biases 0; the seed `20261208`; `P0 = 10`.
- **EKF:** the weights are the state, a random walk; the weekly cross-section
  is the observation. Analytic Jacobian; prior `P + qI`; `S = J P J' + rI`;
  `K = P J' S^{-1}`; Joseph-form P. The q/r self-tuned with the audited
  `ALPHA = 0.05` and the `Q_MIN/MAX`, `R_MIN/MAX` bounds.
- **Score:** `mu = yhat`, `var = diag(J P J') + r`, `mu/var`; top-1.
- **Timing/execution:** the audited open-time replay; entry next open; exit
  `pos+6`; 5.4 bps per side; daily-marked; 252 annualization.
- **Benchmark:** the fixed weekly Kalman top-1 (`weekly_returns.parquet`).
- **Period:** 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10,
  seed `20261208`; HAC `L=10`.

## Prediction

The prior-work survey puts a low prior on a net-CAGR beat: the EKF-training
evidence versus gradient is thin and dated; Gu–Kelly–Xiu find shallow-net
nonlinearity small (R² ~0.40% monthly; long–short Sharpe ~1.35 vs 0.61
linear) and costs erode it; a 43% net CAGR is already in the tail; the top-1
is a winner's curse.

## Decision rule

The EKF network is adoptable only if:
1. its net CAGR at 5.4 bps exceeds the fixed weekly benchmark's on **both**
   the full sample and the holdout, and
2. the full-sample paired stationary-bootstrap 95% CI lower bound for the
   CAGR difference is > 0.

Otherwise no adoption.

## Validation (before the real run)

- Jacobian vs central finite differences: max abs error 1.7e-10 (pass).
- Linear network vs the audited `update_week`: θ 7.4e-8, P 5.4e-6, q/r exact
  (pass); the EKF machinery reduces to the Kalman/RLS.
- Synthetic nonlinear recovery: rank 0.9993; top-1 match; NIS 1.19 (pass).
- The innovation mean autocorrelation is −0.46 (the adaptive q/r
  overreaction); documented diagnostic, not a gate.

## Sample size and stopping

- N fixed: 620 recorded weekly signals; holdout fixed. No optional stopping.
- Power: a 10 pp CAGR gain is ~0.13%/week, under one standard error of the
  620-week difference; the CI is the guard.

## Multiplicity

- One confirmatory analysis (the 40→8→1 EKF at 5.4 bps). The linear network,
  widths, seeds, and costs are exploratory and reported, not selected.

## Secondary and exploratory (labeled)

- Linear network (the EKF-Kalman equivalence); 4/16-unit widths; the init
  seeds 20261208/20261209/20261210; costs 0/10/20 bps; the fixed-r/tuned-q
  variant; the factor-R diagnostic.
- The primary execution runs the 8-unit network and the linear check; the
  other sensitivities are documented if not run.

## Planned deviations handling

- Any deviation is documented and renders the affected analysis exploratory.
  The 40→8→1 network, the 337 weights, the init/P0, the self-tuned q/r, the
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
