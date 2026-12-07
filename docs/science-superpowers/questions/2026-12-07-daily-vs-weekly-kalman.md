# Does daily trading beat weekly trading for the union Kalman top-1 model?

**Date:** 2026-12-07
**Status:** Framing approved. Prior-work survey and analysis design pending.

## Research question

Over **2015-01-02 through 2026-11-27**, does a daily-updated version of the
S&P 500 + Nasdaq-100 union Kalman μ/σ² **top-1** strategy, holding each pick
for **one trading day** (buy at the next open, sell at the following open),
produce a higher **net CAGR** than the same model rebalanced **weekly** with
five-trading-day holds, after per-side costs of **0, 5.4, 10, and 20 bps**?

## Background / motivation

The live Futu paper strategy is weekly: signal after Friday's close, buy the
top-ranked name at the next Monday open, hold five trading days, then rebalance.
The user asks whether trading the same model daily would improve performance.
Daily trading may react faster to new features, but it also multiplies turnover
and transaction costs and may trade on noise rather than durable cross-sectional
alpha. The answer decides whether the execution bridge should move from a
weekly rebalance to a daily rebalance. This is a paper-trading research question,
not a live-money decision.

## Hypotheses

- **H0 (null):** Daily net CAGR is less than or equal to weekly net CAGR at
  5.4 bps per side, or any apparent advantage is not robust (the 95% block
  bootstrap interval covers zero, or the sign does not survive 10 bps per side).
- **H1 (alternative):** Daily net CAGR is greater than weekly net CAGR at
  5.4 bps per side, with a 95% block-bootstrap lower bound above zero, and the
  sign remains positive at 10 bps per side.
- **Directional prior:** Daily will have materially higher turnover and cost
  drag. Whether its gross alpha is large enough to overcome that is the open
  question; the framing does not assume it is.

## Population and unit of analysis

- **Universe:** the union of S&P 500 point-in-time members and current
  non-overlapping Nasdaq-100 names already used by the weekly model. The NDX
  side is current-membership-only and is therefore a look-ahead upper bound.
- **Period:** 2015-01-02 through 2026-11-27 for the primary test.
  2025-11-01 through 2026-11-27 is a secondary consistency check, with no
  tuning on it.
- **Signal unit:** stock-day cross-section; one stock is held at a time.
- **Return unit:** portfolio-day (daily arm) or portfolio-week (weekly arm).

## Key variables (operationalized)

### Outcome
- **Primary:** net CAGR of the daily arm minus net CAGR of the weekly arm.
- **Reported alongside:** gross CAGR, Sharpe ratio, maximum drawdown, average
  turnover, and the per-side cost at which the ranking flips (break-even cost).

### Treatment
- **Daily arm:** one-trading-day holding period.
- **Weekly arm:** five-trading-day holding period.
- Everything else is held fixed: same 40 daily features, same universe, same
  valid-price filters, same top-1 selection, same cost model.

### Causal timing (both arms)
The published weekly `predictions()` updates the Kalman state with the same
week's forward label after scoring, which can embed a one-week lookahead. For a
fair head-to-head, both arms use a causal schedule:

- **Daily:** at each open, update the state with the realized 1-day
  open-to-open return from the prior day. At each close, score features and
  rank by μ/σ². Buy the top-1 valid name at the next open; sell at the
  following open. The trade return enters the state only after it is realized.
- **Weekly:** at Monday's open, update the state with the prior
  Monday-to-Monday open return. Score at Friday's close. Buy Monday's open;
  hold five trading days. The trade return enters the state only after it is
  realized.
- The published weekly result is shown as context only, not as the benchmark.

### Costs
- Per-side cost applied to traded notional: **0, 5.4, 10, and 20 bps**.
- Turnover is the sum of absolute weight changes.
- The primary cost level is **5.4 bps per side**, matching the existing weekly
  study's all-in spread + SEC + slippage assumption. The other levels are
  robustness checks.

## What counts as an answer

- Daily is "better" only if the net CAGR difference at 5.4 bps is positive,
  the 95% block-bootstrap lower bound is above zero, and the sign is positive
  at 10 bps.
- Otherwise the weekly model remains the default.
- If daily wins on CAGR but loses on Sharpe or maximum drawdown, that trade-off
  is reported explicitly. The user chose net CAGR as the primary decision
  metric, but the risk trade-off is material.
- The break-even cost is reported: daily is only worth considering if the
  break-even cost is above the realistic Futu friction.
- No significance claim is made from a single point estimate. The net return
  difference is bootstrapped with blocks long enough to capture
  autocorrelation (initially 10 trading days, 10,000 resamples).

## Scope and exclusions

- Long-only, top-1, no leverage, no shorting.
- No intraday execution, no stop-loss/take-profit overlay, no rank-based
  intraweek exit.
- No taxes, borrow costs, or market impact beyond the per-side cost; no
  fractional shares.
- NDX current membership remains a look-ahead upper bound; results are upper
  bounds, not live point-in-time estimates.
- Top-k, holding-period scans, and the weekly-state/daily-execution hybrid are
  out of scope for this test and would be follow-ups.
- The primary period is 2015+; earlier data is not part of the primary answer.
- Paper-trading research only; no live-money action follows from this test
  without a separate decision.

## Open questions for the prior-work survey

- How quickly does daily cross-sectional alpha decay in this model, and is
  there short-term reversal that daily rebalancing would harvest or fight?
- What transaction-cost drag is plausible at daily top-1 turnover in US large
  caps, and what does that imply for the break-even cost?
- Does the adaptive Kalman q/r tuning behave differently at daily frequency
  (over-reacting to daily noise, or adapting usefully)?
- What block-bootstrap or HAC approach is appropriate for comparing a daily
  and a weekly equity curve over the same calendar?
- What do the repository's existing studies (`kalman_topk_study`,
  `ndx_union_holding_study`, `ndx_union_dynamic_hold_study`,
  `ndx_union_tech_study`) already imply about signal decay and turnover?
- What safeguards are needed against data snooping if the cost levels or
  subperiods are inspected after the primary result?
