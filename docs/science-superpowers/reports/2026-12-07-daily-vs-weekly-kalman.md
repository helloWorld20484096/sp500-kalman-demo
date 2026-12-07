# Daily vs weekly union Kalman top-1: findings

**Date:** 2026-12-07
**Status:** Complete; pre-registered analysis plus a documented execution-timing deviation.
**Question doc:** `docs/science-superpowers/questions/2026-12-07-daily-vs-weekly-kalman.md`
**Plan:** `docs/science-superpowers/plans/2026-12-07-daily-vs-weekly-kalman.md`
**Pre-registration:** `docs/science-superpowers/preregistrations/2026-12-07-daily-vs-weekly-kalman.md`, freeze `f9c1cf7` (audit PASS).
**Code:** `analysis/daily_vs_weekly_kalman_{panel,study,validate,figures}.py`
**Results:** `data/results/2026-12-07-daily-vs-weekly-kalman/`
**Branch:** `research/daily-vs-weekly-kalman`

## Bottom line

For the tested daily-updated, one-day-hold implementation of the union Kalman
μ/σ² top-1 model, daily trading is materially worse than the weekly
five-day-hold strategy. The decision is **weekly default** under both the
frozen pre-registered timing and the execution-consistent open-time correction.

Execution-consistent result at **5.4 bps per side**:

| Metric | Daily 1-day hold | Weekly 5-day hold |
|---|---:|---:|
| Net CAGR | **−15.1%** | **+43.1%** |
| Gross CAGR (0 bps) | +8.95% | +50.5% |
| Sharpe (5.4 bps) | −0.20 | 1.03 |
| Max drawdown (5.4 bps) | −91.6% | −57.4% |
| Annual turnover | 461× | 93× |
| Switch rate | 91.5% per day | 92.9% per week |

- **ΔCAGR = −58.2 pp**, 95% stationary-bootstrap CI **[−99.2, −23.7]**;
  HAC t = −3.48; P(Δ > 0) = 0.0002.
- At **0 bps**, ΔCAGR = **−41.6 pp**, CI **[−85.2, −3.5]** — daily loses
  before costs too.
- At 10 bps: Δ = −68.4 pp; at 20 bps: Δ = −81.6 pp.
- No break-even inside [0, 20] bps: 98.3% of bootstrap replicates have no
  crossing; daily is worse at every tested cost level.
- Close-to-close execution: Δ = −23.8 pp, CI [−50.2, −0.05] (marginal).
- Weekly aggregation: Δ = −57.7 pp, CI [−99.9, −23.7].
- 2025-11 → 2026-11: daily −25.7%, weekly +308.3%, Δ −334 pp (descriptive).
- 2026 alone: daily −7.0%, weekly +413%, Δ −420 pp (descriptive).

## Pre-registered analysis (confirmatory)

The frozen pre-registration used a fixed two-observation state-update lag
(daily `t-2`, weekly `k-2`). That analysis returned:

- Daily net CAGR **−23.4%**; weekly **+21.7%** at 5.4 bps/side.
- ΔCAGR **−45.1 pp**, 95% CI [−79.8, −15.0]; HAC t −2.88.
- At 0 bps: daily −1.3%, weekly +28.3%, Δ −29.6 pp (CI [−67.6, +4.5]).
- Decision: **weekly default**.

This is the formal confirmatory result. It agrees with the execution-consistent
correction below. The pre-registered result was produced by commit `7737d56`;
the current code contains the timing correction.

## Execution-consistent deviation (exploratory)

The user clarified that the strategy is open-to-open and can buy at the same
open that closes the prior label. Under that convention, the state should apply
every label whose exit is at or before the entry open — usually `t-1` daily and
`k-1` weekly, with `k-2` only on holiday-shortened weeks where the prior exit is
one trading day after the next entry. This is a post-freeze timing deviation;
the hypothesis and decision rule are unchanged.

The corrected result is the one in the bottom line: daily −15.1%, weekly +43.1%,
Δ −58.2 pp, CI [−99.2, −23.7], decision **weekly default**.

**Same-open execution assumption.** The corrected weekly level assumes the
score is computed at the entry open using the prior close's features and the
just-realized opening print, and the order fills at that same opening price.
The current Futu paper bridge does not do this: it loads picks generated before
the open and places limit orders at/after the open. If the live bridge cannot
compute the score and fill at the same open, the **fixed-lag 21.7% weekly** is
the executable lower bound and the open-time 43.1% is an idealized upper bound.
Both give the same decision.

## Why the weekly benchmark changed

| Weekly benchmark | CAGR |
|---|---:|
| Published: non-causal context, per-switch 5.406 bp | 50.98% |
| Open-time causal, gross (0 bps) | 50.50% |
| Open-time causal, per-switch 5.406 bp | 49.74% |
| Open-time causal, per-side 5.4 bp | **43.11%** |
| Open-time causal, actual next-rebalance holding, per-side 5.4 bp | 42.87% |

The published 50.98% charges roughly one side per switch; the fair per-side
weekly is 43.1% net. The published weekly backtest has a **one-trading-day**
future overlap only on holiday-shortened weeks (the prior label's exit is one
trading day after the next signal); the old 21.7% benchmark was an artifact of
our overly conservative fixed two-observation lag, not a one-week market leak.
The open-time per-switch causal result is 49.74%, only 1.24 pp below the
published 50.98%; the rest of the gap is the per-side cost convention.

## Mechanism

- **Turnover dominates.** Daily annual turnover is 461× versus 93× weekly. At
  5.4 bps/side, that is roughly 24.9%/yr versus 5.0%/yr of cost. The daily gross
  is +8.95%, so costs turn it deeply negative; the weekly gross is +50.5%, so
  it survives.
- **The daily signal is weak at daily horizon.** Daily score IC is +0.0035 at
  1 day (HAC t 0.80, not significant), −0.001 at 5 days, and near zero at
  10/21 days. Weekly score IC is +0.0022 at 1 day and −0.005/−0.011/−0.010 at
  5/10/21 days; the weekly edge is concentrated in the top-1 tail, not a broad
  monotonic ranking.
- **The test bundles several changes, not just frequency.** The daily arm uses
  a 1-day label and daily cross-section, while the weekly arm uses a 5-day label
  and weekly cross-section. The adaptive Kalman self-tuning (`ALPHA=0.05` per
  update) adapts about 5× faster in calendar time at daily frequency. Daily
  selected variance median is 0.000384 versus 0.002246 weekly; daily score
  median is 29.3 versus 13.7. The daily picks are a low-volatility tilt. This is
  a test of **this daily-updated/1-day-hold implementation**, not of "daily
  trading" in general.
- **Daily gross arithmetic mean** is +0.0665%/day versus +0.200%/day weekly;
  daily net mean at 5.4 bps is −0.032%/day. The daily gross is positive but far
  below weekly; the net loss is cost-driven and the gross gap is also
  significant (0 bps Δ CI excludes zero in the corrected run).

## Robustness

- HAC t at L = 5/10/20/40: −3.48, −3.48, −3.55, −3.58.
- Weekly aggregation: Δ −57.7 pp, CI [−99.9, −23.7].
- Close-to-close execution: Δ −23.8 pp, CI [−50.2, −0.05] — marginal; the
  conclusion depends on the open-to-open primary.
- Winsorized daily log difference 1%/99%: mean −0.00204/day; still negative.
- Break-even cost: no crossing in 98.3% of replicates; outside_grid.
- Realized power is low: MDE ≈ 60 pp/yr at 80% power; arms correlation 0.232.
  The observed gap is large, but smaller differences would not be detectable.

## Weekly benchmark quality and limitations

The weekly arm is the better of the two, but the 43.1% is not a clean live
expectation:

- **NDX current-membership upper bound.** The Nasdaq-100 side is not
  point-in-time, so absolute levels are optimistic for both arms.
- **Concentration.** The top five weekly tickers account for 39% of total log
  return (TSLA alone ~16%); 2026 accounts for 30% of total log return and the
  weekly 2026 CAGR is +413%. The full-period weekly result is period-dependent.
- **Drawdown.** Weekly max drawdown is −57.4% at 5.4 bps; the strategy is
  concentrated and volatile.
- **Same-open execution.** The 43.1% requires computing and filling at the same
  opening print; the current Futu bridge cannot guarantee that. The executable
  lower bound is the fixed-lag 21.7%.
- **Paper-trading costs.** Futu paper fees, auction fills, and slippage are not
  the backtest cost model; paper P&L is not a net-cost estimate.

## Deviations from the frozen pre-registration

1. **Open-time dynamic state update** (user clarified open-to-open same-day
   execution). Frozen: daily `t-2`, weekly `k-2`. Corrected: apply labels with
   exit at or before the entry open. This is exploratory relative to the
   prereg; the decision is unchanged. The 43.1% weekly and −15.1% daily are the
   execution-consistent corrected numbers.
2. **Next-rebalance weekly holding.** Frozen: fixed five-day exit. Corrected:
   hold to the next weekly entry (4 trading days on 111/620 weeks, 5 otherwise)
   to avoid holiday overlap. Effect: daily-marked weekly 43.11% versus
   weekly-compounded 42.87% (0.24 pp); labeled exploratory.

The pre-registered fixed-lag analysis is confirmatory and returned the same
decision. The corrected analyses are reported separately as exploratory/
execution-consistent.

## Adversarial review

A red-team review confirmed that the sign and decision survive the corrected
timing and the robustness checks. It required the report to state the scope
(this implementation, not all daily trading), the weekly concentration and
2026 dependence, the low realized power, the marginal close-to-close result,
and the same-open execution assumption. Those are reflected above.

## Decision

**Do not switch the Futu paper strategy to this daily 1-day-hold implementation.**
The weekly model remains the default. The result is robust across the
pre-registered fixed-lag timing and the open-time correction, across cost levels
0/5.4/10/20 bps, weekly aggregation, winsorizing, and HAC lag choice. The sign
does not depend on the weekly benchmark being strong; the daily arm loses even
at zero cost under the corrected timing.

If daily trading is explored further, the next questions are separate and not
tested here: weekly-state/daily-execution hybrid; daily signal with 2–3 day
holds; frequency-specific Kalman q/r calibration; and an executable open-time
bridge that can use the opening print.

## Confirmatory vs exploratory

| Result | Label |
|---|---|
| Pre-registered fixed-lag daily −23.4% vs weekly +21.7%, Δ −45.1 pp [−79.8, −15.0] | **Confirmatory** |
| Open-time corrected daily −15.1% vs weekly +43.1%, Δ −58.2 pp [−99.2, −23.7] | Exploratory (post-freeze timing deviation) |
| Next-rebalance weekly holding | Exploratory (post-freeze deviation) |
| Close-to-close, subperiods, IC, concentration, q/r diagnostics | Exploratory/descriptive |

## Reproducibility

- Frozen inputs: `data/derived/sp500_ndx_union_prices.parquet`,
  `sp500_price_features_ndx_union.parquet`, `sp500_ndx_union_universe.parquet`;
  SHA-256 in `data/results/2026-12-07-daily-vs-weekly-kalman/inputs.sha256`.
- Environment: `data/results/2026-12-07-daily-vs-weekly-kalman/environment.txt`
  (Python 3.13.9, pinned requirements).
- Seed: `20261207`.
- Pre-registration audit: PASS, freeze `f9c1cf7`.
- Published weekly reproduction: exact match to six decimals
  (`published_reproduction.json`).
- Synthetic validation: PASS (`validation.json`) — known-signal recovery,
  null-at-0bps, open-time lookahead, cost accounting.

Re-run:

```bash
.venv/bin/python -m analysis.daily_vs_weekly_kalman_panel
.venv/bin/python -m analysis.daily_vs_weekly_kalman_study --stage full
.venv/bin/python -m analysis.daily_vs_weekly_kalman_validate
.venv/bin/python -m analysis.daily_vs_weekly_kalman_figures
```

Artifacts: `daily_panel.parquet`, `weekly_panel.parquet`,
`daily_predictions.parquet`, `weekly_predictions.parquet`,
`daily_returns.parquet`, `weekly_returns.parquet`, `results.json` (includes
bootstrap results), `extra_diagnostics.json`, `decomposition.json`,
`validation.json`, `published_reproduction.json`, `figures/`.
