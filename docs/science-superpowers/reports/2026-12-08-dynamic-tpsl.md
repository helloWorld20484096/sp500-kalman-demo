# Close-based stop-loss on the weekly Kalman top-1: findings

**Date:** 2026-12-08
**Status:** Confirmatory analysis complete; pre-registered and frozen
(`d0944d2`, audit PASS).
**Question doc:** `docs/science-superpowers/questions/2026-12-08-dynamic-tpsl-weekly.md`
**Plan:** `docs/science-superpowers/plans/2026-12-08-dynamic-tpsl-weekly.md`
**Pre-registration:** `docs/science-superpowers/preregistrations/2026-12-08-dynamic-tpsl.md`
**Code:** `analysis/weekly_tpsl_study.py`
**Results:** `data/results/2026-12-08-dynamic-tpsl/`

## Bottom line

The close-based stop is a **risk tool but too costly**: it reduced full-sample
max drawdown from −57.4% to −51.7% but cut net CAGR from 43.1% to 29.0% and
Sharpe from 1.032 to 0.875. The frozen decision rule returns **no adoption**:
the MDD improvement passes the full-sample risk condition, but the 14.1 pp
CAGR loss exceeds the 5 pp non-inferiority margin, and the holdout fails both
the risk and CAGR conditions. The gross gap (35.9% vs 50.5%) shows the loss is
the holding path, not costs.

## Confirmatory result (z_sl = 1.5, close-based, no take-profit)

Daily-marked open-to-open, 5.4 bps per side, 252 annualization.

| Arm | Gross 0 bps | Net CAGR | Net Sharpe | Net MDD | Turnover |
|---|---:|---:|---:|---:|---:|
| Stop (z=1.5) | 35.9% | **29.0%** | 0.875 | **−51.7%** | 96.8× |
| Fixed weekly | 50.5% | **43.1%** | 1.032 | −57.4% | 93.5× |
| Stop holdout | 199.6% | 184.1% | 2.675 | −13.5% | — |
| Weekly holdout | 330.2% | 308.3% | 3.049 | −16.3% | — |

Frozen checks (both full sample and holdout required):

| Check | Full | Holdout |
|---|---|---|
| Sharpe +0.05 or MDD +5 pp | true (MDD +5.7 pp) | false (−0.068 Sharpe; +2.8 pp MDD) |
| CAGR ≥ weekly −5 pp | false (29.0% vs 38.1%) | false (184.1% vs 303.3%) |

**Decision: no adoption.** The stop cuts drawdown, but the return cost is far
outside the pre-registered tolerance.

## Mechanism

- **The stop has information, but the exit path realizes it badly.** The 122
  stopped weeks (19.7% of 620) had a realized 5-day top-1 return of **−2.07%**
  on average (27.9% positive), versus **+1.76%** (63.3% positive) in
  non-stopped weeks. The stop identifies bad weeks, yet the close trigger
  exits one day late at the next open, locks the loss, and forgoes rebounds;
  the gross CAGR falls 14.6 pp.
- **Cash drag.** 122 weeks (z=1.5), 59 weeks (z=2.0), and 261 weeks (z=1.0)
  spend time in cash after a stop. The wider stop trades less and converges
  toward the benchmark.
- **Costs are not the driver.** Turnover is 96.8× versus 93.5× weekly; the
  0-cost decomposition shows almost the entire gap is gross return, not
  trading costs.
- **The stop level is mostly below entry.** μ − 1.5σ is below the entry in
  95.6% of weeks (median −3.8%); in 4.4% of weeks it sits above entry and acts
  as a profit-protection barrier. This was not the driver.

## Exploratory: z surface (pre-specified, not decision-driving)

| z_sl | Full CAGR | Full Sharpe | Full MDD | Holdout CAGR | Holdout Sharpe | Holdout MDD | Weeks with cash |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1.0 | 17.0% | 0.650 | −58.0% | 121.8% | 2.270 | −12.4% | 261 |
| **1.5** | **29.0%** | 0.875 | −51.7% | 184.1% | 2.675 | −13.5% | 122 |
| 2.0 | 40.1% | 1.034 | −51.7% | 259.9% | 2.981 | −14.0% | 59 |

The wider stop (z=2.0) nearly matches the weekly full sample (Sharpe 1.034,
MDD +5.7 pp, CAGR within 5 pp) but fails the holdout (Sharpe 2.981 vs 3.049;
CAGR 259.9% vs 308.3%). No pre-specified z passes both periods; the
no-adoption decision is robust across the surface. No post-hoc z selection is
made.

## Limitations and deviations

- **Close trigger acts one day late.** The primary was close-based to avoid
  daily-OHLC path ambiguity. The intraday-high/low variant (higher whipsaw)
  was specified as a robustness note but **not run**; the close-based variant
  is the conservative choice.
- **Predictive σ is not realized volatility.** The stop uses the model's
  return uncertainty; the trigger rate and the above-entry cases reflect that.
- **Cash drag and the one-week maximum hold** mean the strategy is out of the
  market after a stop; the design holds cash to the next weekly rebalance.
- **Holdout is 56 weeks**, so the risk metrics are noisy; the full-sample
  CAGR failure is decisive.
- **NDX current membership and sector labels** remain look-ahead upper bounds;
  low power (~60 pp/yr MDE) applies to the CAGR contrast.
- **Not run:** the intraday-touch variant, a formal σ-calibration curve, and a
  gap/slippage decomposition. These are exploratory and cannot change the
  no-adoption decision.
- **Deviation log:** the stop engine charges the final exit on the last held
  interval (to avoid a dropped turnover); the synthetic validation covers
  entry/switch cost, cash after a stop, a gap below the stop, and same-name
  hold-through.

## Reproducibility

- Pre-registration freeze `d0944d2`; audit PASS (FROZEN, STAMP, INTEGRITY,
  CHRONOLOGY, DATA). Seven frozen input checksums verified.
- Inputs: the prior study's `weekly_predictions.parquet`, `weekly_panel.parquet`,
  `adj_open.parquet`, `adj_close.parquet`, `calendar.parquet`,
  `weekly_returns.parquet`, and the union universe.
- Environment: `data/results/2026-12-08-dynamic-tpsl/environment.txt`; seed
  `20261208`; bootstrap B=10,000, block 10; HAC L=10.
- Commands:
  `.venv/bin/python -m analysis.weekly_tpsl_study --synthetic`
  `.venv/bin/python -m analysis.weekly_tpsl_study`

## Decision

**No adoption. The fixed weekly model remains the default.** The stop is a
real drawdown-reduction tool, but at z_sl=1.5 it gives up 14.1 pp of net CAGR
for 5.7 pp of MDD; even the widest pre-specified stop does not pass the
holdout. If risk-managed weekly holding is revisited, the next levers are an
earlier trigger (intraday), a partial position rather than full liquidation, or
a shorter cash cooldown — each a separate pre-registered study.
