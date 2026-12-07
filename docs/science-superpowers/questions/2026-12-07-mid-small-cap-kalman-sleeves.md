# Do large, mid, and small-cap Kalman sleeves beat their own benchmarks?

**Date:** 2026-12-07
**Status:** Framing approved (revised to three sleeves). Prior-work survey and
analysis design pending.
**Revision note:** supersedes the two-sleeve version committed as `03ba39b`,
which excluded large caps. The user confirmed all three size buckets are in
scope.

## Research question

Over **2010-06-28 through 2023-06-23**, does a weekly adaptive-Kalman μ/σ²
**top-1 sleeve** — a single name, as in the live model — produce a higher net
CAGR than **its own equal-weight bucket benchmark** in each of three
capitalization buckets — **large** (IWV weight ranks 1–500), **mid**
(501–1000), and **small** (1001–2211) — after per-side costs appropriate to
each bucket?

## Background / motivation

The live Futu paper strategy trades a single S&P 500 + Nasdaq-100 top-1 name
weekly. The user asks whether the same model adds value across the whole
capitalization spectrum, not only in large caps. Three independent sleeves are
tested so the result shows the *shape* of ranking skill across size — whether it
holds, decays, or reverses — rather than pooling buckets together.

Existing repository evidence on the broad Russell 3000 (all buckets pooled) is
discouraging: weekly top-1 returns +10.3% CAGR at 6 bp/side versus a +16.0%
equal-weight benchmark, and collapses to −4.2% at 20 bp and −29.3% at 50 bp. At
20 bp, k=10 (+10.9%) and k=5 (+9.4%) beat k=1 (−4.2%), so diversification
matters more in this universe than in large caps. No size split has been tested.

## Hypotheses

- **H0 (null):** in each bucket, sleeve net CAGR is less than or equal to that
  bucket's equal-weight benchmark CAGR at the bucket's primary per-side cost.
- **H1 (directional):** in each bucket, sleeve net CAGR exceeds its benchmark,
  with the bootstrap lower bound above zero at the bucket's primary cost.
- **Directional prior:** a monotone decay in ranking skill down the cap
  spectrum — large positive or neutral at 6 bp, mid weakly positive or neutral
  at 20 bp, small cost-dominated at 50 bp. This follows from the pooled
  Russell result and from spreads widening as capitalization falls. The framing
  states this as a prior only; it does not assume it.

## Population and unit of analysis

- **Universe source:** iShares IWV (Russell 3000) current holdings ranked by
  weight. The panel contains 2,211 usable names covering 93.8% of index weight.
  The IWV "Market Value" column is the ETF's *position size*, not company
  market cap; only the **rank** is used.
- **Large bucket:** ranks 1–500, 500 names, roughly >$10B cap (S&P 500
  territory). Median price $163.86; 1 name below $5.
- **Mid bucket:** ranks 501–1000, 500 names, roughly $2.5B–$10B (S&P 400
  territory). Median price $75.52; 1 name below $5.
- **Small bucket:** ranks 1001–2211, 1,211 names, roughly $0.4B–$2.5B (Russell
  2000 territory). Median price $31.39; 65 names below $5.
- **Coverage gap:** 33 of the raw top-500 by weight are absent from the panel —
  mostly post-2023 spinoffs and renames (GEV, BNY, ELV, CRH) plus one
  recoverable format mismatch (`BRK B` → `BRK-B`).
- **Period:** 2010-06-28 → 2023-06-23, fixed by the point-in-time membership
  data. 2022-06-24 → 2023-06-23 is reported as descriptive only.
- **Signal unit:** stock-week cross-section within a bucket; one name held
  (primary), with k = 5/10/20 reported as pre-specified secondary.
- **Return unit:** portfolio-week, marked daily for paired inference.

## Key variables (operationalized)

### Outcome
- **Primary:** `ΔCAGR = sleeve CAGR − bucket equal-weight benchmark CAGR`, at
  the bucket's primary cost.
- **Reported alongside:** gross CAGR, Sharpe, maximum drawdown, average
  turnover, switch rate, and the break-even per-side cost per bucket.

### Treatment
- Kalman μ/σ² ranking within bucket versus equal weight within bucket.
- Everything else fixed: same 40 features, same timing, same cost model.

### Locked parameters

| Parameter | Value |
|---|---|
| **Primary k** | **1 for all three buckets** — single name, matching the live model |
| Secondary k | 5, 10, 20 — all reported, no post-hoc selection |
| Cost grid (per side) | 6 / 20 / 50 / 100 bp, all buckets |
| **Primary cost** | **6 bp large, 20 bp mid, 50 bp small** |
| Timing | Weekly: signal at last trading day of ISO week, enter next open, hold to next rebalance |
| State update | Open-time: apply every label whose exit is at or before the entry open |
| Benchmark | Equal weight within bucket, same dates, same cost |
| Inference | Paired stationary bootstrap, expected block 10 trading days, B=10,000, seed 20261208 |
| HAC cross-check | Bartlett/Newey-West, fixed L=10, sensitivity 5/20/40 |
| Multiplicity | Three co-primary tests; confirmatory claim uses **98.33% CI** (Bonferroni, α = 0.05/3); 95% also reported |

### Tradability sensitivity (pre-specified, secondary)
At k=1 the entire account sits in one name, so in the small bucket that is
roughly USD 1M in a single illiquid stock. The primary test measures signal on
the full bucket; this sensitivity restricts each bucket to names with
`dollar_vol_20 >= $10M` and price `>= $5` and measures executability. It bites
hardest in the small bucket.

### Consequence of k=1
Top-1 is the weakest variant in the pooled Russell evidence: +10.3% at 6 bp
versus a +16.0% benchmark, −4.2% at 20 bp, −29.3% at 50 bp, while k=10 (+10.9%)
and k=5 (+9.4%) beat k=1 at 20 bp. Choosing k=1 for comparability with the live
model therefore tests the strategy that is *least* likely to succeed in these
buckets, and concentrates maximum idiosyncratic and liquidity risk in one name.
The k=5/10/20 secondary results are reported to show whether the k=1 outcome is
an artifact of the k choice.

## What counts as an answer

- A sleeve is adopted only if `ΔCAGR` at its primary cost is positive **and**
  the 98.33% bootstrap lower bound is above zero.
- Otherwise that sleeve is **not adopted**. The three sleeves are decided
  independently; any subset may be adopted.
- All three sleeves are reported regardless of outcome, including negatives.
- Break-even per-side cost is reported per bucket; if no crossing exists inside
  the 6–100 bp grid, report `outside_grid`.
- An inconclusive interval is reported as inconclusive, not as evidence of no
  effect.
- The **size gradient** (ΔCAGR by bucket) is the headline descriptive result
  even if no individual sleeve is adopted.

## Scope and exclusions

- Three independent sleeves. **No** combined full-spectrum universe, and **no**
  modification of the live S&P 500 + Nasdaq-100 union model.
- Long-only, no leverage, no shorting, no intraday execution, no stop-loss
  overlay.
- **Penny stocks and OTC excluded entirely.** Absent from the Russell 3000 data
  (only 47 in-universe names ever traded below $1, 0.07% of rows) and Futu
  OpenD returns "US OTC market quote is not available" for OTC tickers.
- No top-k selection after seeing results; the k set is fixed above.

## Known limitations (stated before any outcome is computed)

- **Size look-ahead.** Buckets are assigned from a Nov-2026 weight snapshot, so
  today's winners sit in their current bucket throughout history. This inflates
  results, most severely for the small bucket.
- **Survivorship.** Current IWV members only. In-universe name count grows from
  934 (2010) to 1,937 (2023), reflecting both index growth and this bias.
- **Annual membership granularity.** Only 13 annual snapshots exist,
  forward-filled to 3,270 daily dates, so mid-year index changes are invisible.
- **Period ends 2023**, three years before the live model. Nothing here speaks to
  2024–2026 behavior in any bucket.
- **The large sleeve is not the live model.** It uses IWV ranks 1–500 and
  `russell_features.parquet` over 2010–2023, whereas the live model uses the
  S&P 500 + Nasdaq-100 union and `sp500_price_features` over 2015–2026. It is a
  cross-check on a different large-cap definition, not a substitute.
- **Costs.** The paper account cannot verify fills outside large caps; 50–100 bp
  per side is plausible for the small bucket but unverified.
- **Sample size.** Weekly cross-sections are 500 / 500 / 1,211 names, smaller
  than the live model's union universe.

## Open questions for the prior-work survey

- What is the evidence on cross-sectional momentum and reversal in US mid and
  small caps specifically, as opposed to large caps?
- What are realistic effective spreads and market impact for mid and small caps
  at USD 1M order size, and how do they compare to the 6/20/50 bp primaries?
- Is the microcap illiquidity premium harvestable long-only after costs?
- Is top-1 concentration ever viable outside large caps, or does concentration
  always destroy risk-adjusted return in less liquid universes?
- How do Russell 1000/2000 index benchmarks compare to equal-weight bucket
  benchmarks, and which is the fairer hurdle?
- What do the repository's existing studies (`russell_kalman_study`,
  `russell_study`, `kalman_topk_study`, `alpaca_backtest`) already imply about
  size, turnover and cost sensitivity?
- What safeguards are needed against data snooping across three sleeves, four
  cost levels and four k values?
