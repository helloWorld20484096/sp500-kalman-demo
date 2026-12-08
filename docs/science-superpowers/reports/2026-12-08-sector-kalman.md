# Sector-varying Kalman models: findings

**Date:** 2026-12-08
**Status:** Confirmatory analysis complete; pre-registered and frozen
(`426c606`, audit PASS). The pre-specified robustness suite was **not run**
(after the confirmatory no-switch result); this is a documented limitation.
**Question doc:** `docs/science-superpowers/questions/2026-12-08-sector-kalman.md`
**Plan:** `docs/science-superpowers/plans/2026-12-08-sector-kalman.md`
**Pre-registration:** `docs/science-superpowers/preregistrations/2026-12-08-sector-kalman.md`
**Code:** `analysis/sector_kalman_{core,panel,study,validate,tau_sensitivity}.py`
**Results:** `data/results/2026-12-08-sector-kalman/`

## Bottom line

Sector-varying slopes did **not** improve the weekly strategy. The frozen
decision rule returns **no switch**.

- Hierarchical minus pooled-live net top-1 CAGR: **−18.3 pp full sample**
  (95% stationary-bootstrap CI **[−47.2, +9.2]**; HAC t −1.30; MDE 42.8 pp at
  80% power) and **−43.2 pp on the holdout** (56 weeks; CI [−213.8, +76.4];
  MDE 218.6 pp).
- The online τ rule selected the grid boundary **1e-4**, so the hierarchical
  arm collapsed to the pooled-30 common component. That component has no
  sector dummies and is far weaker than the live 40-feature model.
- The fully separate stress test also lost: raw scores 11.9% full / 15.9%
  holdout; within-sector percentiles 9.4% / −1.9%; both below the live model
  (23.1% / 30.9%). The live pooled model remains the better book.

## Confirmatory result (frozen rules)

Net weekly top-1, 5.4 bps per side, open-to-open, daily-marked, 252
annualization; eligible sector-labeled universe (sector-week ≥15 names).

| Arm | Full CAGR | Full Sharpe | Full MDD | Turnover | Holdout CAGR | Holdout Sharpe |
|---|---:|---:|---:|---:|---:|---:|
| Pooled-live (40 features) | **23.10%** | **0.741** | −47.6% | 0.389 | **30.86%** | **0.791** |
| Pooled-30 control | 2.66% | 0.251 | −70.1% | 0.390 | −19.20% | −0.364 |
| Hierarchical (online τ) | 4.78% | 0.318 | −65.0% | 0.404 | −12.36% | 0.006 |
| Fully separate, raw | 11.91% | 0.525 | −54.9% | 0.369 | 15.93% | 0.641 |
| Fully separate, within-sector % | 9.40% | 0.440 | −56.7% | 0.389 | −1.89% | 0.115 |
| Eligible equal-weight benchmark | 14.56% | 0.883 | −36.6% | — | 12.04% | 1.141 |

Frozen decision checks (all must hold):

| Check | Result |
|---|---|
| Full Δ > 0 | **false** (−18.3 pp) |
| Full CI lower > 0 | **false** (−47.2 pp) |
| Holdout Δ > 0 | **false** (−43.2 pp) |
| Δ vs pooled-30 full > 0 | true (+2.1 pp) |
| Δ vs pooled-30 holdout > 0 | true (+6.8 pp) |
| Sharpe within −0.10 | **false** (0.318 vs 0.741) |
| MDD within −5 pp | **false** (−65.0% vs −47.6%) |

**Decision: no switch.** The vs-pooled-30 checks are positive but not
significant (full CI [−24.1, +27.9]; holdout CI [−74.5, +102.2]).

## Mechanism

1. **The online τ selection hit the grid boundary.** `tau2=1e-4` at the last
   scoring week. The one-step-ahead predictive log density penalizes the
   predictive variance; with a biased pooled-30 anchor and a large residual
   variance, maximum shrinkage won. The registered hierarchical arm is
   therefore effectively pooled-30, not a sector-varying model. This is a
   design limitation of the τ criterion, not an implementation failure: the
   synthetic check recovered the true τ (0.01) when the common component was
   correctly specified.
2. **The sector dummies carry substantial information.** Pooled-30 (no
   dummies) earns 2.66% full CAGR versus 23.10% for pooled-live. The additive
   sector intercepts are doing much of the work; a hierarchical model whose
   common component omits them starts from a much weaker baseline.
3. **The deviation process is too slow.** The hierarchical γ random walk uses
   the pooled process noise `q` (about 1.7e-8 in the synthetic run), so sector
   deviations cannot adapt at the rate the sector data require. There is no
   per-sector q/r self-tuning in the registered design.
4. **Sector-neutralization hurts the long-only book.** The fully separate
   raw arm (11.9%) beats the within-sector percentile arm (9.4% full; −1.9%
   holdout), consistent with the prior-work finding that retaining the sector
   component helps long-only strategies (Ehsani, Harvey & Li 2023). But even
   the raw separate arm is below the live model and the eligible benchmark on
   Sharpe.

## Exploratory results (cannot justify a switch)

Fixed-τ sensitivity (same four-arm pipeline, τ held fixed):

| τ² | Full CAGR | Full Sharpe | Holdout CAGR |
|---|---:|---:|---:|
| 1e-4 / 1e-3 / 1e-2 | 4.78% | 0.318 | −12.36% |
| 0.1 | 4.16% | 0.303 | −12.36% |
| 1.0 | 3.45% | 0.286 | −12.36% |

The hierarchical arm never approaches the live model, even with weak
shrinkage; the holdout top-1 is unchanged across τ. The negative result is
not an artifact of the online selection boundary.

The fully separate raw score is the best sector arm (11.9% full, 15.9%
holdout), but its full-sample Sharpe (0.525) and drawdown (−54.9%) remain
worse than the live model. The within-sector percentile transform reduces
performance, as the long-only literature predicts.

## Relation to prior work

The long-only evidence favored retaining sector information (Ehsani et al.
2023), and industry momentum is real (Moskowitz & Grinblatt 1999). This study
does not contradict that evidence; it shows that **this** hierarchical
implementation — pooled-30 common dynamics, one global τ, sector deviations
with pooled process noise — does not capture it. The live model's additive
sector dummies already capture the sector level, and the sector-slope
deviations add little beyond it. The fully separate raw arm is the closest
sector-specific alternative and still loses to the live model.

## Limitations and deviations

- **Robustness suite not run.** The pre-specified GICS reclassification
  exclusions, post-2018/2023 subsamples, ≥30-name-sector restriction, label
  placebo, S&P-only universe, and score-scale diagnostics were not executed
  after the confirmatory no-switch result. They are exploratory and cannot
  change the decision; this is a documented deviation from the plan.
- **Sector labels are a Nov-2026 snapshot**, not point-in-time. The holdout is
  post-2023, where the snapshot is approximately valid; the full sample is an
  upper bound.
- **Nasdaq-100 membership is current-only**, a look-ahead upper bound.
- **Power is low.** The full-sample MDE is 42.8 pp/yr; the holdout MDE is
  218.6 pp. A null cannot rule out small effects; the point estimate is
  negative, so the study gives no support for a switch.
- **Eligible-set scope.** All arms use sector-labeled names in sector-weeks
  with ≥15 names; the live full-universe 50.98% (one-side) is not comparable
  to the 23.10% here (per-side costs, eligible set).
- **No formal adversarial review was run** before this report.
- **Deviation log:** the synthetic-validation criteria were revised before the
  freeze (documented in the plan) because the common β is not separately
  identified from the mean sector deviation. No post-freeze analysis change;
  the τ boundary was produced by the frozen online rule.

## Reproducibility

- Pre-registration freeze `426c606`; stamp commit `a2794ec`; `prereg.sh audit`
  PASS (FROZEN, STAMP, INTEGRITY, CHRONOLOGY, DATA).
- Inputs: `data/derived/sp500_ndx_union_prices.parquet`,
  `sp500_price_features_ndx_union.parquet`, `sp500_ndx_union_universe.parquet`;
  SHA-256 in `data/results/2026-12-08-sector-kalman/inputs.sha256`.
- Environment: `data/results/2026-12-08-sector-kalman/environment.txt`
  (Python 3.13.9, pinned requirements). Seed `20261208`; bootstrap B=10,000,
  block 10; HAC L=10.
- Commands:
  `.venv/bin/python -m analysis.sector_kalman_panel`
  `.venv/bin/python -m analysis.sector_kalman_study`
  `.venv/bin/python -m analysis.sector_kalman_tau_sensitivity` (exploratory)
- Synthetic validation: `validation_synthetic.json` — filter-vs-OLS corr
  0.9993; hierarchical total-slope corr 0.9994 / RMSE 0.0036; separate corr
  0.9998 / RMSE 0.0025; τ recovered 0.01.

## Decision

**Keep the live pooled model.** Sector-varying slopes, as registered, do not
improve it. If sector work is revisited, a new pre-registration should use
the pooled-live model (with sector dummies) as the common component, add
sector deviations on top, and allow per-sector process noise or a
performance-anchored τ criterion. That is a different estimator and must be
tested separately.
