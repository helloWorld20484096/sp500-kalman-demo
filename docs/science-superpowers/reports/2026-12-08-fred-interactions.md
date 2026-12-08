# FRED macro interactions in the weekly Kalman: findings

**Date:** 2026-12-08
**Status:** Confirmatory analysis complete; pre-registered and frozen
(`7b20296`, audit PASS).
**Question doc:** `docs/science-superpowers/questions/2026-12-08-fred-interactions.md`
**Plan:** `docs/science-superpowers/plans/2026-12-08-fred-interactions.md`
**Pre-registration:** `docs/science-superpowers/preregistrations/2026-12-08-fred-interactions.md`
**Code:** `analysis/fred_interaction_{data,study,validate}.py`
**Results:** `data/results/2026-12-08-fred-interactions/`

## Bottom line

The 80-interaction / 121-feature model **fails decisively**: full-sample net
CAGR **8.96% vs 43.11%**, Sharpe **0.414 vs 1.032**, max drawdown
**−61.1% vs −57.4%**. The holdout is 116.7% vs 308.3%. The full-sample
bootstrap ΔCAGR is **−34.2 pp**, CI **[−68.2, −5.8]**, significantly negative.
The frozen rule returns **no adoption**.

The **9-interaction small set** is the one notable lead: 44.7% full and 346.3%
holdout, both above the weekly benchmark (43.1%, 308.3%), with better Sharpe
(1.086 vs 1.032; 3.278 vs 3.049) but slightly worse full-sample drawdown
(−59.1% vs −57.4%). Its point estimates clear the full and holdout CAGR bar, but its bootstrap CI
was not computed because it is exploratory; it is not the primary and is not
adopted.

## Confirmatory result (80 interactions, 5.4 bps/side)

| Arm | Net CAGR | Net Sharpe | Net MDD |
|---|---:|---:|---:|
| FRED 80-interaction (full) | **8.96%** | 0.414 | −61.1% |
| Fixed weekly (full) | **43.11%** | 1.032 | −57.4% |
| FRED 80 holdout | 116.7% | 1.895 | −19.5% |
| Weekly holdout | 308.3% | 3.049 | −16.3% |

Frozen checks: full CAGR **fail**, holdout CAGR **fail**, bootstrap CI lower
**fail**. **Decision: no adoption.**

## Sensitivities (exploratory, not adopted)

| Interaction set | Features | Full CAGR | Full Sharpe | Holdout CAGR | Holdout Sharpe |
|---|---:|---:|---:|---:|---:|
| Full 80 (primary) | 121 | 8.96% | 0.414 | 116.7% | 1.895 |
| Prior 50 (in-house) | 91 | 24.5% | 0.725 | 55.7% | 1.130 |
| **Small 9** | 50 | **44.7%** | **1.086** | **346.3%** | **3.278** |
| Market-priced 40 | 81 | 11.5% | 0.469 | 109.1% | 1.893 |
| Revised 40 | 81 | 42.6% | 1.027 | 199.3% | 2.433 |
| Fixed weekly | 41 | 43.1% | 1.032 | 308.3% | 3.049 |

- **The 80 interactions dilute the signal.** The 121-dimension filter
  underperforms the 41-feature base; the prior 50 is also well below. The
  survey's overfitting warning is realized.
- **The small 9 is the exception**: credit spread, VIX, and term spread
  interacted with beta, volatility, and 63-day momentum. It would meet the
  CAGR bar on both periods, but it is one of five pre-specified sensitivity
  sets, seen on the same data; the multiple-testing/winner's-curse caveat
  applies. It is a lead, not a confirmatory result.
- The market-priced block alone is bad; the revised block alone is near the
  weekly full-sample but collapses on the holdout.

## Mechanism

- The full 80-interaction q/r path: `q` rose from 9.5e-7 to 1.55e-5, `r`
  from 2.38e-3 to 2.82e-3; the filter's adaptation could not rescue the
  121-dimensional state.
- The documented macro channels are short-leg, market-neutral, or
  announcement-window effects; a long-only weekly top-1 cannot harvest them
  directly (Stambaugh–Yu–Yuan; Daniel–Moskowitz; Haddad–Kozak–Santosh).
- The final-vintage FRED revisions are look-ahead; the negative full-80
  result is therefore not attributable to stale data.

## Validation (before the run)

- No-look-ahead expanding z: 0.0 difference before the cut.
- Known-signal 121-feature filter: Spearman 0.9944; top-1 match.
- Alignment placebo: aligned 0.9993 vs date-permuted 0.0028.
- Data: 1,611 cross-sections, 620 recorded weeks, 121 features, 80
  interactions, 172–514 names, all finite.

## Limitations

- The final-vintage FRED revisions are look-ahead; a positive result would
  be an upper bound. The negative primary is not explained by stale data.
- The 121 coefficients on 620 weeks are parameter-hungry; the effective
  time-series sample is small. The small-9 lead must be pre-registered on new
  data before any claim; the same 2015–2026 sample has been seen.
- The small set uses `mom_63` rather than the plan's `mom_12_1` (which was
  not in the 80-interaction grid); documented deviation.
- NDX current membership and survivorship remain; low power (~60 pp/yr MDE).

## Reproducibility

- Pre-registration freeze `7b20296`; audit PASS (FROZEN, STAMP, INTEGRITY,
  CHRONOLOGY, DATA). Eight frozen input checksums verified.
- Seed `20261208`; bootstrap B=10,000, mean block 10; 5.4 bps primary.
- Commands:
  `.venv/bin/python -m analysis.fred_interaction_data`
  `.venv/bin/python -m analysis.fred_interaction_validate`
  `.venv/bin/python -m analysis.fred_interaction_study`

## Decision

**No adoption. The fixed weekly model remains the default.** The full 80
FRED interactions overfit and lose 34 pp of net CAGR; the parsimonious
9-interaction set is a promising lead (44.7% full, 346.3% holdout) but is an
exploratory sensitivity on the same data and must be pre-registered on new
data before any adoption. The broader lesson matches the survey: macro
conditioning is not a long-only weekly top-1 return channel.
