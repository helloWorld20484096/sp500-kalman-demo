# Online Adam network for the weekly top-1: findings

**Date:** 2026-12-08
**Status:** Confirmatory analysis complete; pre-registered and frozen
(`8519261`, audit PASS).
**Question doc:** `docs/science-superpowers/questions/2026-12-08-online-adam.md`
**Plan:** `docs/science-superpowers/plans/2026-12-08-online-adam.md`
**Pre-registration:** `docs/science-superpowers/preregistrations/2026-12-08-online-adam.md`
**Code:** `analysis/online_adam_{core,validate,study}.py`
**Results:** `data/results/2026-12-08-online-adam/`

## Bottom line

The online Adam network **fails decisively**, and the failure is informative:
it found **no cross-sectional signal**. Net CAGR is **22.4% vs 43.1%**, Sharpe
**0.669 vs 1.032**, max drawdown **−88.0% vs −57.4%**; the holdout is 57.8%
vs 308.3%. The full-sample bootstrap ΔCAGR is **−20.7 pp**, CI
**[−68.0, +28.7]**. The 52-week rank IC is **~0.0007**; the label-shuffle
placebo still earns **17.3%**; and the variance head is **~40× too wide**
(NIS 0.024). The frozen rule returns **no adoption**.

## Confirmatory result (μ/σ², 5.4 bps/side)

| Arm | Net CAGR | Net Sharpe | Net MDD |
|---|---:|---:|---:|
| Online Adam (full) | **22.4%** | 0.669 | −88.0% |
| Fixed weekly Kalman (full) | **43.1%** | 1.032 | −57.4% |
| Online Adam holdout | 57.8% | 1.077 | −43.3% |
| Weekly holdout | 308.3% | 3.049 | −16.3% |

Frozen checks: full CAGR **fail**, holdout CAGR **fail**, bootstrap CI lower
**fail**. **Decision: no adoption.**

## Mechanism

- **No cross-sectional signal.** The mean rank IC is 0.0007 and the 52-week
  rolling IC is −0.008. The online network's score does not rank the weekly
  returns.
- **The placebo is close to the primary.** Shuffling the labels within each
  date still earns 17.3% full (the primary 22.4%): most of the top-1 return is
  long-only price drift/beta, not the learned signal. The time-shuffle
  placebo test the survey recommended is therefore a fail.
- **The variance head is badly calibrated.** The NIS is 0.024, i.e. the
  predicted σ² is ~40× the realized squared residual; the kelly, μ, and μ/√σ
  rankings are identical, so the μ/σ² score collapses to μ. The
  inverse-variance ranking alone earns 14.3% (MDD −43.9%).
- **The learning-rate/pass/seed diagnostics** all stay far below the Kalman:
  state-reset 16.3%, LR 1e-4 −3.1%, LR 1e-2 16.9%, 3 passes 10.3%, alternate
  seed 25.3%, placebo 17.3%. The result is not one unlucky configuration; the
  online learner simply does not extract the weekly cross-sectional signal at
  this pass count.
- **The fixed weekly Kalman is already adaptive.** The comparison was
  gradient nonlinear adaptation vs recursive Bayesian adaptation; the
  Kalman's random-walk q/r is the stronger adaptation here.

## Validation (before the run)

- Analytic gradients vs finite differences: 3.2e-7 (pass).
- Adam on the quadratic synthetic: 98% loss reduction (pass).
- Synthetic nonlinear mean/variance: rank 0.971, NIS 0.55 (pass).
- Data: 620 recorded dates, 40 features, finite X/y.

The implementation is correct; the synthetic learner works when the signal
is strong. The real cross-section is the failure.

## Limitations

- The online Adam's single pass and lr 1e-3 may under-train; the LR/pass
  ablations confirm the range is not the issue (the best, 1e-2, is 16.9%).
- The heteroscedastic head's calibration is poor on the real data; a fixed or
  shrinkage variance could change the score but not the underlying IC.
- The fixed weekly Kalman is already adaptive; the survey's direct
  online-Adam-vs-adaptive-filter evidence was thin and this result is
  consistent with it.
- The 5-10 pp CAGR beat is ~one SE over 620 weeks; the observed −20.7 pp is
  several SE below; the CI's upper bound excludes a large beat.
- NDX current membership and survivorship remain; the top-1 winner's curse.

## Reproducibility

- Pre-registration freeze `8519261`; audit PASS (FROZEN, STAMP, INTEGRITY,
  CHRONOLOGY, DATA). Seven frozen input checksums verified.
- Seed `20261208`; bootstrap B=10,000, mean block 10; 5.4 bps primary.
- Commands:
  `.venv/bin/python -m analysis.online_adam_validate`
  `.venv/bin/python -m analysis.online_adam_study --diagnostics`

## Decision

**No adoption. The fixed weekly Kalman remains the default.** Online Adam
does not extract the weekly cross-sectional signal: the rank IC is zero, the
placebo is close to the primary, and the variance head is miscalibrated. The
fixed weekly Kalman's recursive Bayesian adaptation is the stronger
nonstationarity response in this panel.
