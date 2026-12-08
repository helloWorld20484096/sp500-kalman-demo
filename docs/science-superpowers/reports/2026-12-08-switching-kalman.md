# 3-state switching Kalman on the weekly top-1: findings

**Date:** 2026-12-08
**Status:** Confirmatory analysis complete; pre-registered and frozen
(`1a88217`, audit PASS).
**Question doc:** `docs/science-superpowers/questions/2026-12-08-switching-kalman.md`
**Plan:** `docs/science-superpowers/plans/2026-12-08-switching-kalman.md`
**Pre-registration:** `docs/science-superpowers/preregistrations/2026-12-08-switching-kalman.md`
**Code:** `analysis/switching_kalman_{core,data,study,validate}.py`
**Results:** `data/results/2026-12-08-switching-kalman/`

## Bottom line

The 3-state switching Kalman filter **does not beat the fixed weekly top-1**;
it is substantially worse. Full-sample net CAGR is **19.8% vs 43.1%**, Sharpe
**0.608 vs 1.032**, and max drawdown **−64.6% vs −57.4%**. The holdout is
43.0% vs 308.3%. The full-sample bootstrap ΔCAGR is **−23.3 pp**, CI
**[−53.4, +6.4]**. The frozen decision rule returns **no adoption**.

## Confirmatory result (3-state IMM, 5.4 bps per side)

| Arm | Net CAGR | Net Sharpe | Net MDD | Turnover | Switch rate |
|---|---:|---:|---:|---:|---:|
| Switching IMM | **19.8%** | 0.608 | **−64.6%** | 89.5× | 0.178 |
| Fixed weekly | **43.1%** | 1.032 | −57.4% | 93.5× | 0.186 |
| Switching holdout | 43.0% | 0.924 | −32.6% | 94.7× | 0.188 |
| Weekly holdout | 308.3% | 3.049 | −16.3% | 96.6× | 0.192 |

Frozen checks: full CAGR **fail**, holdout CAGR **fail**, full bootstrap CI
lower **fail**. **Decision: no adoption.**

## Mechanism

- **The regime posterior collapses.** The mean max regime probability is
  **0.984**; the average probabilities are **regime 0 79%, regime 2 15%,
  regime 1 6%**, and at the end regime 0 is ≈1.0. The three states do not
  behave as three regimes; the filter locks onto the lowest-noise regime
  (r = 0.75·R0). The survey's warning about likelihood saturation with a
  large weekly cross-section is exactly what the real data show.
- **The extra states add complexity, not information.** The low-noise regime
  dominates the μ/σ² score; the regime-specific coefficient states and the
  mixture variance do not improve the top-1 ranking.
- **The synthetic calibration checks predicted this.** The 90% coefficient
  coverage was 0.785 (threshold 0.85), and on a single-regime null the mean
  max regime probability was 0.986 — the fixed spreads always select a
  regime. The real-data 0.984 matches the null. The PIT KS was over-powered
  at ~3.6M observations and is reported as a limitation.
- **The model also failed the risk side**: max drawdown worsened (−64.6% vs
  −57.4%), so it is not a risk-reduction substitute either.

## Validation (before the real-data run)

| Check | Result | Verdict |
|---|---|---|
| Exact enumeration T=10 | IMM ΔlogL 5e-4 nats; GPB2 2e-4; posterior diff 2e-4 | pass |
| Regime recovery (100 reps) | mean P(true) 0.868; argmax 0.874 | pass |
| Forecast vs single Kalman | paired log-score gain, p≈0 | pass |
| 90% β coverage | 0.785 | limitation |
| PIT KS | p≈0 (3.6M obs) | over-powered; limitation |
| Single-regime null | loss 8e-5; max regime prob 0.986 | limitation |

The implementation is correct (exactness), and the model forecasts latent
regimes well in simulation; the fixed q/r spread model is miscalibrated and
overconfident on the real cross-section.

## Baselines and sensitivities

All switching variants lose to the fixed weekly benchmark; none passes the
bar. The GPB2 is numerically equivalent to the IMM by the exactness check,
and the GPB1 and 2-state variants are no better.

| Variant | Full CAGR | Full Sharpe | Holdout CAGR | Holdout Sharpe | Mean max regime prob |
|---|---:|---:|---:|---:|---:|
| IMM 3-state (primary) | 19.8% | 0.608 | 43.0% | 0.924 | 0.984 |
| GPB2 3-state | 20.9% | 0.627 | 65.2% | 1.183 | 0.985 |
| GPB1 3-state | 30.6% | 0.785 | 47.5% | 0.979 | 0.985 |
| IMM 2-state | 24.8% | 0.697 | 102.4% | 1.513 | 0.997 |
| Fixed weekly | 43.1% | 1.032 | 308.3% | 3.049 | — |

The regime posterior is near-degenerate in every variant (max probability
0.984–0.997), confirming the collapse is structural to the fixed-spread
design, not an IMM artifact. The exact cross-sectional Hamilton baseline was
not run: `statsmodels.MarkovRegression` is a univariate time-series filter,
not a cross-sectional regime regression; a custom Hamilton filter is future
work.

## Limitations

- The fixed q/r spreads and no likelihood tempering (primary c=1) produced
  the degenerate regime posterior; a tempered (c=0.3) or estimated-q/r
  variant could behave differently. It is exploratory and not
  decision-driving.
- The real-data regime probabilities are not evidence of true regimes; the
  synthetic null shows the filter always selects a regime.
- NDX current membership and survivorship remain as in the prior weekly
  study; low power (~60 pp/yr MDE).
- The 620 weekly signals and 3×41 coefficients are parameter-hungry; the
  survey's low prior on a CAGR gain was borne out.

## Reproducibility

- Pre-registration freeze `1a88217`; audit PASS (FROZEN, STAMP, INTEGRITY,
  CHRONOLOGY, DATA). Nine frozen input checksums verified.
- Inputs: the prior weekly panel/signal dates/calendar/prices/returns/
  predictions and the union universe.
- Seed `20261208`; bootstrap B=10,000, mean block 10; 5.4 bps primary.
- Commands:
  `.venv/bin/python -m analysis.switching_kalman_validate --quick`
  `.venv/bin/python -m analysis.switching_kalman_validate --only mc`
  `.venv/bin/python -m analysis.switching_kalman_study --primary`

## Decision

**No adoption. The fixed weekly model remains the default.** The switching
Kalman filter was correctly implemented and validated on synthetic regimes,
but on the real cross-section it collapses to a single low-noise regime and
loses 23 pp of net CAGR with worse drawdown. The regime-switching model class
does not add return here; any future attempt should pre-register likelihood
tempering or estimated regime parameters as the primary, not a sensitivity.
