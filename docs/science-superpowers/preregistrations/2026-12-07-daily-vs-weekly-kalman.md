# Pre-registration: daily vs weekly union Kalman top-1

**Frozen at commit:** f9c1cf7885e994b4ac1bd97aa1b1fb559307e78b
**Question doc:** `docs/science-superpowers/questions/2026-12-07-daily-vs-weekly-kalman.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-07-daily-vs-weekly-kalman.md`

## Hypotheses

- **H0:** At 5.4 bps per side, the daily 1-day-hold arm's net CAGR is less than or
  equal to the causal weekly 5-day-hold arm's net CAGR, or any apparent
  advantage is not robust (the 95% bootstrap lower bound is ≤ 0, or the sign is
  not positive at 10 bps per side).
- **H1 (directional):** At 5.4 bps per side, the daily arm's net CAGR is greater
  than the weekly arm's, with a 95% bootstrap lower bound > 0, and the
  difference is also positive at 10 bps per side.

## Prediction (made before the new outcome is computed)

- **Direction:** `ΔCAGR = CAGR_daily − CAGR_weekly < 0` at 5.4 bps per side;
  the weekly arm wins. This is the H0 side of the test.
- **Magnitude:** Expected negative, likely by several percentage points to tens
  of percentage points per year; the exact magnitude is uncertain. Prior
  evidence: the published weekly headline is 50.98% CAGR at 5.406 bps per
  switch, the fair per-side weekly H=1 analogue is 39.75% at 10 bps/side, and
  the repository's daily 1-day XGBoost analogue falls to 2.30% at +10 bps/side.
  External daily-rebalanced ML studies show large gross alpha and near-zero net
  alpha. No direct same-signal daily-vs-weekly study exists.
- **Disconfirming result for this prediction:** The daily arm wins under the
  H1 decision rule below. If that happens, the prediction is disconfirmed and
  reported as such; it is not reinterpreted.

## Primary analysis (exact)

- **Data:** `data/derived/sp500_ndx_union_prices.parquet`,
  `data/derived/sp500_price_features_ndx_union.parquet`,
  `data/derived/sp500_ndx_union_universe.parquet`. Union of S&P 500 PIT members
  and current non-overlapping Nasdaq-100 names; 40 daily features.
- **Signal window:** 2015-01-02..2026-11-27. Realized-return window: the common
  daily calendar ending 2026-12-01 (the last weekly five-day exit available in
  the current data). The daily series is trimmed to that common end.
- **Daily arm:** signal at close `t`; entry at open `t+1`; exit at open `t+2`.
  The Kalman state at `t` includes only labels whose exit is at or before open
  `t`; in practice the update uses the cross-section and `fwd1` from `t-2`.
  Top-1 by μ/σ² among names in the universe with valid entry and exit prices.
  Hold one trading day; switch at the next open.
- **Weekly arm:** signal at the last trading day of ISO week `k` (usually
  Friday `d_k`); entry at open `d_k+1`; exit at open `d_k+6` (five trading
  days). The Kalman state at `d_k` uses the weekly cross-section and `fwd5`
  from `k-2` (the exit Monday occurs after `d_{k+1}`, so a two-week causal lag
  is required). Top-1 by μ/σ²; hold five trading days; switch at the next
  Monday open.
- **Costs:** per side. Turnover is 2.0 on a switch (sell old + buy new), 1.0 on
  the first entry, 0 on a hold. `net_ret = gross_ret − turnover × bps / 10^4`.
  The primary cost level is **5.4 bps per side**. The published weekly
  per-switch 5.406 bps convention is context only and is not used for the
  head-to-head.
- **Primary estimand:** `ΔCAGR = CAGR_daily − CAGR_weekly`, where both CAGRs
  are computed from the daily-marked net return series and annualized by 252.
  The weekly arm is marked daily with deterministic five-day holds and the
  switch cost charged on the entry day. The weekly-compounded CAGR is reported
  as a consistency check; a difference > 0.2 pp triggers reconciliation before
  the primary result is accepted.
- **Inference:** stationary bootstrap of the joint daily net log-return matrix
  for both arms and all cost levels, with common block indices; B = 10,000;
  expected block length 10 trading days; seed 20261207. In each replicate,
  compute `μ_d*`, `μ_w*`, `CAGR* = exp(μ* × 252) − 1`, and `ΔCAGR*`. The 95%
  interval is the 2.5/97.5 percentile of `ΔCAGR*` at 5.4 bps.
- **HAC cross-check:** Bartlett/Newey-West on
  `d_t = log(1+r_daily_t) − log(1+r_weekly_t)` at 5.4 bps, fixed `L = 10`;
  sensitivity `L = 5, 20, 40`. The bootstrap is primary; if HAC and bootstrap
  disagree, report both and investigate, without selecting the favorable one.

## Decision rule

- **Confirm H1 (daily better) only if all three hold:**
  1. point estimate `ΔCAGR(5.4 bps) > 0`;
  2. 95% bootstrap lower bound `> 0`;
  3. point estimate `ΔCAGR(10 bps) > 0`.
- **Otherwise, H0 / weekly default:** if `ΔCAGR(5.4) ≤ 0`, or the lower bound
  is ≤ 0, or `ΔCAGR(10) ≤ 0`, the weekly model remains the default. An
  inconclusive interval is reported as inconclusive, not as evidence for daily.
- **Break-even cost:** report the per-side cost where `ΔCAGR(c) = 0` by linear
  interpolation across 0/5.4/10/20 bps, with a bootstrap 95% interval. If no
  crossing is inside `[0,20]`, report `outside_grid`.

## Sample size and stopping

- Fixed by the calendar: ~2,800 daily observations and ~620 weekly observations
  in 2015-2026. No optional stopping, no peeking-and-extending.
- Power: prior work suggests a minimum detectable annualized net CAGR
  difference of roughly 3-9 pp at 80% power, depending on cross-arm
  correlation. The test may be inconclusive for small effects. This is stated
  in advance and does not change the decision rule.

## Multiplicity

- **One confirmatory test:** `ΔCAGR` at 5.4 bps per side. The 10 bps sign is a
  pre-specified robustness condition, not an independent chance to win.
- The four cost levels are one monotone cost curve, not four tests. No SPA /
  Reality Check for the single primary contrast.
- Subperiods and diagnostics are descriptive unless explicitly labeled.

## Secondary and exploratory (reported separately, never as confirmatory)

- Cost levels 0, 10, 20 bps per side; break-even cost curve.
- Sharpe-ratio difference (Ledoit-Wolf studentized circular block bootstrap).
- Maximum drawdown and its bootstrap interval (descriptive).
- Top-1 persistence, switch rate, annualized turnover.
- Cross-sectional IC at 1/5/10/21 trading days.
- Close-to-close execution instead of open-to-open.
- Weekly aggregation of both arms.
- Largest-|d_t| influence and 1%/99% winsorized sensitivity.
- 2025-11-01..2026-11-27 subperiod (descriptive only).
- Entry-only price-validity robustness, if runtime allows.

## Planned deviations handling

Any deviation from this pre-registration will be documented in the report and
renders the affected analysis exploratory. The pre-registration file will not be
edited after the freeze; the frozen version and its checksums are the record.

## Frozen data checksums

_To be appended by `prereg.sh freeze`._

## Frozen data checksums

- data/derived/sp500_ndx_union_prices.parquet a2bcfbb2905a2349958174b777c18e6334a4e545
- data/derived/sp500_price_features_ndx_union.parquet 119d48f2c0bb3d0b443be5b5e7b9cd2642c1789a
- data/derived/sp500_ndx_union_universe.parquet 0b7d69e496ebcc957521d0d99835a0a7306d7295
