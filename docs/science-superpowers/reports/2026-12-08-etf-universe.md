# Stocks + multi-asset ETFs in the weekly top-1: findings

**Date:** 2026-12-08
**Status:** Confirmatory analysis complete; pre-registered and frozen
(`f4035b4`, audit PASS).
**Question doc:** `docs/science-superpowers/questions/2026-12-08-etf-universe.md`
**Plan:** `docs/science-superpowers/plans/2026-12-08-etf-universe.md`
**Pre-registration:** `docs/science-superpowers/preregistrations/2026-12-08-etf-universe.md`
**Code:** `analysis/etf_universe_{data,study,validate}.py`
**Results:** `data/results/2026-12-08-etf-universe/`

## Bottom line

The pooled stocks+ETFs top-1 **does not beat the stock-only benchmark**: full
net CAGR **36.3% vs 43.1%**, Sharpe **0.909 vs 1.032**, max drawdown
**−62.3% vs −57.4%**. The holdout is 143.7% vs 308.3%. The full-sample
bootstrap ΔCAGR is **−6.8 pp**, CI **[−30.2, +13.3]**. The frozen rule returns
**no adoption**.

The **diversified top-k** shows the evidence-aligned pattern: the pooled
top-10 earns 21.0% vs the stock-only top-10 17.7% with better Sharpe (0.903
vs 0.764) and drawdown (−27.6% vs −35.0%); the top-3/5 CAGRs are slightly
lower but the drawdowns are better. The top-k is exploratory, not the
confirmatory top-1.

## Confirmatory result (pooled top-1, 5.4 bps/side)

| Arm | Net CAGR | Net Sharpe | Net MDD | ETF share |
|---|---:|---:|---:|---:|
| Pooled stocks+ETFs (full) | **36.3%** | 0.909 | −62.3% | 7.9% |
| Stock-only (full) | **43.1%** | 1.032 | −57.4% | — |
| Pooled holdout | 143.7% | 2.009 | −21.9% | — |
| Stock-only holdout | 308.3% | 3.049 | −16.3% | — |

Frozen checks: full CAGR **fail**, holdout CAGR **fail**, bootstrap CI lower
**fail**. **Decision: no adoption.**

## Top-k diagnostics (exploratory)

| k | Pooled CAGR | Pooled Sharpe | Pooled MDD | Stock-only CAGR | Stock-only Sharpe | Stock-only MDD |
|---:|---:|---:|---:|---:|---:|---:|
| 3 | 31.7% | 1.028 | −37.1% | 35.1% | 1.069 | −46.3% |
| 5 | 26.1% | 0.975 | −35.0% | 26.7% | 0.956 | −40.9% |
| 10 | **21.0%** | **0.903** | **−27.6%** | 17.7% | 0.764 | −35.0% |

The pooled top-k reduces drawdown across k and improves the top-10's return
and Sharpe. This is the diversification benefit the survey predicted, not a
top-1 return gain. The top-k numbers are weekly-return, equal-weight,
exploratory; the multiple k values are not selected.

## Mechanism and diagnostics

- **The ETFs are picked 7.9% of the top-1 weeks**; they do not add enough
  high-score weeks to lift the concentrated top-1.
- **The per-ETF class-cost diagnostic** (bond/commodity/real-estate/currency
  spreads wider than 5.4 bps) is computed on the weekly simple-return basis,
  not directly comparable to the daily-marked CAGR; with a 7.9% ETF share the
  class-cost impact is small. The flat-5.4 primary is the reported result.
- **The all-25 common sample starts 2010-11-26**; the study period 2015+ has
  all 25.
- The current ETF list is the **survivor set**: one in four ETFs ever created
  has liquidated. The full-sample 36.3% is an upper bound; it is still below
  the stock-only benchmark, so survivorship does not rescue the top-1.
- The top-1's optimizer's curse: the top-k evidence shows the pooled universe
  is best used diversified, not concentrated.

## Validation (before the run)

- Data: 1,612 signal dates; 620 recorded weeks; 45 features; 391–539 names;
  all 25 ETFs from 2010-11-26; finite design matrices.
- Known-signal 45-feature filter: Spearman 0.9923; top-1 match.
- The synthetic ETF placebo did **not** discriminate (the synthetic ETF
  signal is shared with the stock features); documented limitation. The
  real-data placebo was not run.

## Limitations

- Current-list ETF survivorship; Yahoo adjusted prices are current-vintage
  and carry no delisting return or NAV premium/discount.
- The thin ETF cross-section (25 vs ~500 stocks); the pooled coefficients are
  stock-dominated; the asset-class dummies are intercepts, not class-specific
  slopes.
- 5.4 bps understates several ETF spreads; the per-ETF cost diagnostic is
  approximate.
- The top-1 is an optimizer's curse; the top-k is the evidence-aligned
  comparison and is exploratory.
- ETF inception dates; the common sample starts 2010-11-26; one inflation
  shock (2022).
- NDX current membership and survivorship remain; low power (~60 pp/yr MDE).

## Reproducibility

- Pre-registration freeze `f4035b4`; audit PASS (FROZEN, STAMP, INTEGRITY,
  CHRONOLOGY, DATA). Nine frozen input checksums verified.
- Seed `20261208`; bootstrap B=10,000, mean block 10; 5.4 bps primary.
- Commands:
  `.venv/bin/python -m analysis.etf_universe_data`
  `.venv/bin/python -m analysis.etf_universe_validate`
  `.venv/bin/python -m analysis.etf_universe_study`

## Decision

**No adoption. The fixed weekly stock-only model remains the default.** Adding
the 25 liquid ETFs does not lift the concentrated top-1; the diversified
pooled top-k shows the expected risk reduction and a top-10 return gain, but
it is exploratory and the current ETF list is survivorship-biased. A future
multi-asset study should pre-register a diversified top-k on a point-in-time
ETF universe before any adoption.
