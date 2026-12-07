# Do mid-cap and small-cap Kalman sleeves beat their own benchmarks?

**Date:** 2026-12-07
**Status:** Framing approved. Prior-work survey and analysis design pending.

## Research question

Over **2010-06-28 through 2023-06-23**, does a weekly adaptive-Kalman μ/σ²
**top-10 sleeve on IWV mid-cap names** (weight ranks 501–1000), and separately
on **IWV small-cap names** (weight ranks 1001–2211), produce a higher net CAGR
than **its own equal-weight bucket benchmark**, after per-side costs appropriate
to each bucket?

## Background / motivation

The live Futu paper strategy trades a single S&P 500 + Nasdaq-100 top-1 name
weekly. The user asks whether extending the same model down the capitalization
spectrum adds value. Two independent sleeves are tested so that the result
identifies *where* any alpha lives rather than pooling mid and small together.

Existing repository evidence on the broad Russell 3000 is discouraging: weekly
top-1 returns +10.3% CAGR at 6 bp/side versus a +16.0% equal-weight benchmark,
and collapses to −4.2% at 20 bp and −29.3% at 50 bp. At 20 bp, k=10 (+10.9%) and
k=5 (+9.4%) beat k=1 (−4.2%), so diversification matters more in this universe
than in large caps. No mid/small split has been tested.

## Hypotheses

- **H0 (null):** sleeve net CAGR is less than or equal to its bucket
  equal-weight benchmark CAGR at the bucket's primary per-side cost.
- **H1 (directional):** sleeve net CAGR exceeds its bucket benchmark, with the
  bootstrap lower bound above zero at the bucket's primary cost.
- **Directional prior:** the mid sleeve is weakly positive or neutral; the small
  sleeve is cost-dominated. This follows from the whole-Russell top-1 result and
  from spreads widening down the cap spectrum. The framing does not assume it.

## Population and unit of analysis

- **Universe source:** iShares IWV (Russell 3000) current holdings, ranked by
  weight. The panel contains 2,211 usable names covering 93.8% of index weight.
- **Mid bucket:** weight ranks 501–1000, 500 names, approximately $2.5B–$10B
  market cap (S&P 400 territory). Median price $109 for ranks 1–1000 combined.
- **Small bucket:** weight ranks 1001–2211, 1,211 names, approximately
  $0.4B–$2.5B (Russell 2000 territory). Median price $11.52 for ranks 1601–2211.
- **Excluded:** ranks 1–500 (large cap, >~$10B).
- **Period:** 2010-06-28 → 2023-06-23, fixed by the point-in-time membership
  data. 2022-06-24 → 2023-06-23 is reported as descriptive only.
- **Signal unit:** stock-week cross-section within a bucket; k names held.
- **Return unit:** portfolio-week, marked daily for paired inference.

## Key variables (operationalized)

### Outcome
- **Primary:** `ΔCAGR = sleeve CAGR − bucket equal-weight benchmark CAGR`, at
  the bucket's primary cost.
- **Reported alongside:** gross CAGR, Sharpe, maximum drawdown, average
  turnover, switch rate, and the break-even per-side cost.

### Treatment
- Kalman μ/σ² ranking within bucket versus equal weight within bucket.
- Everything else fixed: same 40 features, same timing, same cost model.

### Locked parameters

| Parameter | Value |
|---|---|
| Primary k | **10** for both buckets |
| Secondary k | 1, 5, 20 — all reported, no post-hoc selection |
| Cost grid (per side) | 6 / 20 / 50 / 100 bp, both buckets |
| Primary cost | **20 bp** mid, **50 bp** small |
| Timing | Weekly: signal at last trading day of ISO week, enter next open, hold to next rebalance |
| State update | Open-time: apply every label whose exit is at or before the entry open |
| Benchmark | Equal weight within bucket, same dates, same cost |
| Inference | Paired stationary bootstrap, expected block 10 trading days, B=10,000, seed 20261208 |
| HAC cross-check | Bartlett/Newey-West, fixed L=10, sensitivity 5/20/40 |
| Multiplicity | Two co-primary tests; confirmatory claim uses 97.5% CI (Bonferroni), 95% also reported |

### Tradability sensitivity (pre-specified, secondary)
Restrict each bucket to names with `dollar_vol_20 >= $10M` and price `>= $5`,
which is roughly what a USD 1M Futu paper account can trade. The primary test
measures signal; this sensitivity measures executability.

## What counts as an answer

- A sleeve is better only if `ΔCAGR` at its primary cost is positive **and** the
  97.5% bootstrap lower bound is above zero.
- Otherwise that sleeve is **not adopted**. The two sleeves are decided
  independently; one may be adopted without the other.
- Both sleeves are reported regardless of outcome, including negative results.
- The break-even per-side cost is reported per sleeve; if no crossing exists
  inside the 6–100 bp grid, report `outside_grid`.
- An inconclusive interval is reported as inconclusive, not as evidence of no
  effect.

## Scope and exclusions

- Two independent sleeves. **No** combined mid+small universe, and **no**
  extension of the live S&P 500 + Nasdaq-100 union.
- Long-only, no leverage, no shorting, no intraday execution, no stop-loss
  overlay.
- **Penny stocks and OTC excluded entirely.** They are absent from the Russell
  3000 data (only 47 in-universe names ever traded below $1, 0.07% of rows) and
  Futu OpenD returns "US OTC market quote is not available" for OTC tickers.
- No top-k selection after seeing results; the k set is fixed above.

## Known limitations (stated before any outcome is computed)

- **Size look-ahead.** Buckets are assigned from a Nov-2026 weight snapshot, so
  today's winners sit in their current bucket throughout history. This inflates
  results, most severely for the small bucket. The IWV "Market Value" column is
  the ETF's position size, not company market cap; only the *rank* is used.
- **Survivorship.** Current IWV members only. In-universe name count grows from
  934 (2010) to 1,937 (2023), reflecting both index growth and this bias.
- **Annual membership granularity.** Only 13 annual snapshots exist,
  forward-filled to 3,270 daily dates, so mid-year index changes are invisible.
- **Period ends 2023**, three years before the live model. Nothing here speaks to
  2024–2026 mid/small-cap behavior.
- **Costs.** The paper account cannot verify mid/small fills; 50–100 bp per side
  is plausible for the small bucket but unverified.
- **Sample size.** The mid bucket has 500 names and the small bucket 1,211, so
  weekly cross-sections are smaller than the live model's union universe.

## Open questions for the prior-work survey

- What is the evidence on cross-sectional momentum and reversal in US mid and
  small caps specifically, as opposed to large caps?
- What are realistic effective spreads and market impact for mid and small caps
  at USD 1M order size, and how does that compare to the 20/50 bp primary costs?
- Is the microcap illiquidity premium harvestable long-only after costs?
- Is top-1 concentration ever viable outside large caps, or does concentration
  always destroy risk-adjusted return in less liquid universes?
- How do Russell 2000 index benchmarks compare to equal-weight bucket
  benchmarks, and which is the fairer hurdle?
- What do the repository's existing studies (`russell_kalman_study`,
  `russell_study`, `kalman_topk_study`, `alpaca_backtest`) already imply about
  size, turnover and cost sensitivity?
- What safeguards are needed against data snooping across two sleeves, four cost
  levels and four k values?
