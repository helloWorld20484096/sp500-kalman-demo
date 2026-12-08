# Overnight versus intraday daily Kalman signal: findings

**Date:** 2026-12-08
**Status:** Confirmatory analysis complete; pre-registered and frozen
(`3fa39d1`, audit PASS).
**Question doc:** `docs/science-superpowers/questions/2026-12-08-overnight-intraday-split.md`
**Plan:** `docs/science-superpowers/plans/2026-12-08-overnight-intraday-split.md`
**Pre-registration:** `docs/science-superpowers/preregistrations/2026-12-08-overnight-intraday-split.md`
**Code:** `analysis/overnight_intraday_{panel,core,study,validate}.py`
**Results:** `data/results/2026-12-08-overnight-intraday/`

## Bottom line

Splitting the daily signal into overnight and intraday components did **not**
produce a viable daily strategy. The frozen decision rule returns **no
adoption** for both components.

- **Overnight:** full net CAGR **−21.3%** (SR −0.649), holdout −38.7%
  (SR −1.161); rank IC **−0.0077** (HAC t −1.42), top-1 excess −0.84 bp/day
  (t −0.26).
- **Intraday:** full net CAGR **−32.2%** (SR −0.971), holdout −5.6%
  (SR 0.032); rank IC **−0.0032** (t −0.81), top-1 excess −3.64 bp/day
  (t −1.09).
- **Weekly benchmark:** full +43.1% (SR 1.032), holdout +308.3% (SR 3.049).
- The combined daily reference reproduces the prior daily arm: IC +0.0035
  (t 0.82) vs +0.0035 (t 0.80), top-1 excess +1.04 bp/day (t 0.24). The
  pipeline is validated; the split simply does not locate a positive
  component.

## Confirmatory result (frozen rules)

Component arms are flat outside their window, so each daily observation is a
round trip (2 sides = 10.8 bps at 5.4 bps/side). The combined reference uses
the audited continuous-hold engine. Net CAGR, weekly top-1, 252 annualization.

| Arm | Gross 0 bps | Net 5.4 bps | Net Sharpe | Net MDD | Holdout net |
|---|---:|---:|---:|---:|---:|
| Overnight | **+3.3%** | **−21.3%** | −0.649 | −94.7% | −38.7% |
| Intraday | −11.0% | −32.2% | −0.971 | −99.3% | −5.6% |
| Combined reference | +7.6% | −16.1% | −0.226 | −91.6% | −33.4% |
| Weekly benchmark | +50.5% | **+43.1%** | **1.032** | −57.4% | **+308.3%** |

Frozen decision checks (all required):

| Check | Overnight | Intraday |
|---|---|---|
| Δ full > 0 | false (−64.1 pp) | false (−75.6 pp) |
| One-sided 97.5% CI lower > 0 | false (−107.3 pp) | false (−118.3 pp) |
| Δ holdout > 0 | false (−343.6 pp) | false (−317.4 pp) |
| Sharpe within −0.10 of weekly | false | false |
| MDD within −5 pp of weekly | false | false |

**Decision: no adoption.** The result is not cost-driven: at **zero cost** the
overnight gross CAGR is +3.3% and the intraday gross is −11.0%, both below the
weekly gross +50.5%. The component signal itself is absent or negative.

## Mechanism

- The combined daily IC is a weak **+0.0035**, consistent with the prior daily
  study. The split shows this is not the sum of one strong positive component:
  the overnight IC is **negative** (−0.0077) and the intraday IC is negative
  (−0.0032). The prior prediction that overnight momentum would carry the
  daily signal did not replicate in this model/universe.
- The overnight top-1 excess is −0.84 bp/day and the intraday excess is
  −3.64 bp/day; both are inside or below the noise band of a large-cap spread.
  This is consistent with the prior-work warning that a 1-day close-to-close
  signal is dominated by reversal, bid-ask bounce and overnight/intraday sign
  offset.
- The component arms trade every day (round trip), so the 10.8 bps/day cost is
  ~27%/yr at full turnover; the gross overnight +3.3% cannot survive it. The
  weekly book trades far less (annual turnover 93.5× vs ~500× for the
  components).

## Robustness and diagnostics

- **MOC slippage (+5 bps per close-side execution):** overnight full net
  −30.6%, intraday −40.3%; both worse, neither changes the decision.
- **Holdout:** overnight IC −0.0273 (t −1.58), intraday +0.0053 (t 0.39),
  combined IC −0.0214 (t −1.42); no stable component edge.
- **Combined reproduction:** the combined gross/net and IC match the prior
  daily arm within the expected replay differences, validating the new panel
  and timing logic.
- **Synthetic validation:** overnight IC 0.972, intraday −0.001, null −0.009,
  no-lookahead true. The implementation recovers a known component signal.

## Limitations and deviations

- **Cost interpretation.** The component arms are flat outside their window,
  so a "hold" is still a round trip. We charged 2 sides per observation, per
  the question doc's "one round trip per daily component trade". The frozen
  turnover wording ("0 on a hold") was written for continuous-holding arms;
  applying it literally to the component arms would understate costs. The
  zero-cost comparison shows the sign is unchanged, so the decision does not
  depend on this interpretation. Documented as a deviation from the literal
  turnover wording.
- **q/r constants are fixed.** The daily filter inherits the ~5× calendar-time
  over-adaptation; this study did not calibrate it. A frequency-calibrated
  daily filter is a separate study.
- **MOC execution.** The overnight arm assumes market-on-close entry; the +5
  bps sensitivity is reported.
- **Microstructure.** No midquote/bid-ask data; the extreme 1% winsorization
  and the MOC sensitivity are partial checks.
- **NDX current membership** is a look-ahead upper bound; **power** is low
  (~60 pp/yr MDE), so the null bounds this signal, not every daily signal.
- **Combined reference** is slightly below the prior daily arm in net CAGR
  (−16.1% vs −15.1%) because of replay/timing differences; its IC matches.

## Reproducibility

- Pre-registration freeze `3fa39d1`; audit PASS (FROZEN, STAMP, INTEGRITY,
  CHRONOLOGY, DATA). No post-freeze edit to the registration.
- Inputs: `data/derived/sp500_ndx_union_prices.parquet`,
  `sp500_price_features_ndx_union.parquet`, `sp500_ndx_union_universe.parquet`;
  SHA-256 in the freeze.
- Environment: `data/results/2026-12-08-overnight-intraday/environment.txt`;
  seed `20261208`; bootstrap B=10,000, block 10; HAC L=10.
- Commands:
  `.venv/bin/python -m analysis.overnight_intraday_panel`
  `.venv/bin/python -m analysis.overnight_intraday_validate`
  `.venv/bin/python -m analysis.overnight_intraday_study`

## Decision

**No adoption. The weekly model remains the default decision frequency.** The
overnight/intraday split does not locate a positive daily component in this
40-feature Kalman model; both components have non-positive IC and fail the
net-performance bar even before costs. The next signal-level levers, if
pursued, are (1) frequency-calibrated q/r (`δ_daily = δ_weekly^(1/5)`,
process-noise scaling) and (2) label horizon/feature rebuilding — each a
separate pre-registered study.
