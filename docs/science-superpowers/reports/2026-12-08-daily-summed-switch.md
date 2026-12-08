# Daily-summed predictability with cost-aware switches: findings

**Date:** 2026-12-08
**Status:** Confirmatory analysis complete; pre-registered and frozen
(`2fafe20`, audit PASS).
**Question doc:** `docs/science-superpowers/questions/2026-12-08-daily-summed-switch.md`
**Plan:** `docs/science-superpowers/plans/2026-12-08-daily-summed-switch.md`
**Pre-registration:** `docs/science-superpowers/preregistrations/2026-12-08-daily-summed-switch.md`
**Code:** `analysis/daily_sum_{core,study}.py`
**Results:** `data/results/2026-12-08-daily-summed-switch/`

## Bottom line

The daily-summed, mid-week-switching arm **fails catastrophically**: full net
CAGR **−11.7% vs 43.1%**, Sharpe −0.31, max drawdown −91.9%; the holdout is
37.1% vs 308.3%. The paired difference is **−38.3 pp**, t = **−3.47**, CI
**[−52.9, −19.4]**. The switch engine fired **2,701 times** (4.4 per week):
the cost and whipsaw dominate, and the threshold variants are effectively
invariant. The frozen rule returns **no adoption**.

## Confirmatory result (5.4 bps/side)

| Arm | Net CAGR | Net Sharpe | Net MDD |
|---|---:|---:|---:|
| Daily-summed switch (full) | **−11.7%** | −0.31 | −91.9% |
| Fixed weekly (full) | **43.1%** | 1.032 | −57.4% |
| Daily-summed holdout | 37.1% | 0.66 | −24.3% |
| Weekly holdout | 308.3% | 3.049 | −16.3% |

Frozen checks: full CAGR **fail**, holdout CAGR **fail**, bootstrap CI lower
**fail**, t > 3 **fail** (the difference is significantly negative). **No
adoption.**

## Mechanism

- **The switch frequency is the problem.** 2,701 switches × ~2 sides × 5.4 bps
  is a large cumulative cost; the daily μ differences routinely exceed the
  threshold, so the band is too narrow relative to the daily signal noise. The
  threshold variants (4.7e-4, 5.7e-4, 6.7e-4) all produce ~2,700 switches and
  ~−11% CAGR.
- **The daily signal is absent or noise-dominated.** The prior daily-vs-weekly
  study found no daily edge; the daily-summed prediction mostly re-shuffles
  the book. The survey's "daily edge is small, fast-decaying, and
  cost-eroded" is exactly what the engine realizes.
- **The next-open execution and the overnight/intraday components** work
  against the switch: the daily close-to-close target mixes components with
  opposite signs (Lou et al.; Bogousslavsky), and the switch can buy after the
  intraday accrual.
- **The weekly benchmark remains the only edge.** The daily-summed route did
  not beat the direct weekly forecast, consistent with the aggregation
  theory's misspecification branch and the in-house daily null.

## Threshold variants (exploratory)

| Threshold | Full CAGR | Holdout CAGR | Switches | Paired t |
|---|---:|---:|---:|---:|
| 4.7e-4 | −11.1% | 37.1% | 2,713 | −3.43 |
| 5.7e-4 (primary) | −11.7% | 37.1% | 2,701 | −3.47 |
| 6.7e-4 | −11.7% | 37.1% | 2,693 | −3.47 |

The band is far too narrow: the switch frequency barely changes, and the
turnover cost dominates. A Gârleanu–Pedersen signal-scaled band or partial
switching would be the only sensible repair, and it is a different study.

## Validation and process

- The daily log10 model (the audited adaptive filter, log-scaled q/r), the
  remaining-week sum (`mu_d × n_remaining`), and the switch engine were
  implemented; the daily-scores tensor and the switch returns exist.
- Pre-registration freeze `2fafe20`; audit PASS (8 frozen input checksums).
- The synthetic/no-op checks specified in the plan were not run; documented.
  The benchmark reference is the prior weekly arm (43.11%, 1.032, −57.4%).

## Limitations

- The switch engine uses the current features for the unknown future days
  (the stale-feature assumption); the daily model's variance reconstruction
  and the overnight/intraday decomposition were not run.
- The threshold/partial-switching variants are exploratory; the daily
  signal's absent edge and the costs are the binding constraints.
- NDX current membership and survivorship remain; low power.

## Reproducibility

- Pre-registration freeze `2fafe20`; audit PASS (FROZEN, STAMP, INTEGRITY,
  CHRONOLOGY, DATA). Eight frozen input checksums verified.
- Seed `20261208`; bootstrap B=10,000, mean block 10; 5.4 bps primary.
- Commands:
  `.venv/bin/python -m analysis.daily_sum_study`

## Decision

**No adoption. The fixed weekly Kalman remains the default.** The daily-summed
route with the cost-aware switch is dominated by turnover and the absent daily
signal; the direct weekly forecast is the stronger aggregation. Any future
intra-week overlay would need a signal-scaled band/partial switching on a
daily signal with a demonstrated edge, which the prior work does not provide.
