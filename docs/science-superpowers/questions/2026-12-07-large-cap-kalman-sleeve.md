# Does a large-cap Kalman top-1 sleeve beat its own bucket benchmark?

**Date:** 2026-12-07
**Status:** Framing approved (revised to large-cap only). Prior-work survey
complete. Analysis design pending; four design choices below must be locked
before pre-registration.
**Revision history:** superseded the three-sleeve version (`51e994b`) and the
two-sleeve version (`03ba39b`) after the prior-work survey showed the small
sleeve is not executable at USD 1M and the mid sleeve's cost ladder was too low.
The user reduced scope to large cap only.

## Research question

Over **2010-07-02 through 2023-06-23**, does a weekly adaptive-Kalman μ/σ²
**top-1 sleeve on IWV's 500 largest names** (weight ranks 1–500) produce a
higher net CAGR than the **equal-weight return of those same feature-eligible
names**, after per-side costs of 6 / 10 / 20 / 50 bp?

## Background / motivation

The live Futu paper strategy already trades large caps weekly — a single top-1
name from the S&P 500 + Nasdaq-100 union, 2015–2026. This study is a
**cross-check, not a new strategy**: a different large-cap definition (IWV
weight ranks 1–500 rather than the S&P/NDX union), an earlier period (2010–2023,
including 2010–2014 which the live model never covered), and a bucket
equal-weight benchmark rather than the union benchmark.

What it adds that is genuinely new: the pooled Russell result (10.25% CAGR at
k=1 and 6 bp versus a 16.01% benchmark, ΔCAGR −5.76 pp) is dominated by the
1,211 small-cap names in that panel. **The large bucket in isolation has never
been tested.** If the model's edge is real in large caps, the pooled negative
result is a small-cap artifact; if it is not, the live model's result is
period- or universe-specific.

## Hypotheses

- **H0 (null):** the sleeve's net CAGR is less than or equal to the equal-weight
  bucket benchmark CAGR at the primary cost.
- **H1 (directional):** the sleeve's net CAGR exceeds the benchmark, with the
  95% bootstrap lower bound above zero at the primary cost.
- **Directional prior:** weakly positive. Large caps are where the model's
  ranking skill is best documented, and the live union model returned +43.1% net
  at 5.4 bp/side over 2015–2026 (under a same-open execution assumption).
  Against that, the pooled Russell result is negative and the large bucket has
  never been isolated. The framing states this as a prior only.

## Population and unit of analysis

- **Universe source:** iShares IWV (Russell 3000) current holdings ranked by
  weight. The IWV "Market Value" column is the ETF's *position size*, not company
  market cap; only the **rank** is used.
- **Bucket:** weight ranks 1–500, 500 names, roughly >$10B cap (S&P 500
  territory). Median price $163.86; 1 name below $5.
- **Coverage gap:** 33 of the raw top-500 by weight are absent from the panel —
  mostly post-2023 spinoffs and renames (GEV, BNY, ELV, CRH) plus one
  recoverable format mismatch (`BRK B` → `BRK-B`).
- **Period:** 2010-07-02 → 2023-06-23. The start is the first realized weekly
  signal in the panel, not 2010-06-28. 2022-06-24 → 2023-06-23 is reported as
  descriptive only.
- **Signal unit:** stock-week cross-section within the bucket; one name held.
- **Return unit:** portfolio-week, marked daily for paired inference.

## Key variables (operationalized)

### Outcome
- **Primary:** `ΔCAGR = sleeve CAGR − bucket equal-weight benchmark CAGR` at the
  primary cost.
- **Reported alongside:** gross CAGR, Sharpe, maximum drawdown, average
  turnover, switch rate, and break-even per-side cost.

### Treatment
- Kalman μ/σ² ranking within the bucket versus equal weight within the bucket.
- Everything else fixed: same 40 features, same timing, same cost model.

### Locked parameters

| Parameter | Value |
|---|---|
| **Primary k** | **1** — single name, matching the live model |
| Secondary k | 5, 10, 20 — all reported, no post-hoc selection |
| Cost grid (per side) | 6 / 10 / 20 / 50 bp |
| **Primary cost** | **10 bp** (see cost note below) |
| Timing | Weekly: signal at last trading day of ISO week, enter next open, hold to next rebalance |
| State update | Open-time: apply every label whose exit is at or before the entry open |
| Benchmark | Equal weight over **feature-eligible** names in the bucket, same dates, same per-side cost on its own turnover |
| Inference | Paired stationary bootstrap, expected block 10 trading days, B=10,000, seed 20261208 |
| HAC cross-check | Bartlett/Newey-West, fixed L=10, sensitivity 5/20/40 |
| Multiplicity | **One** primary test; 95% CI, no Bonferroni |

### Cost note
The measured S&P 500 TAQ effective spread is 6.1 bp (Jahan-Parvar & Zikes 2019),
so 6 bp is spread alone with no room for impact or fees. At USD 1M in one large
name the order is only 0.05–2.6% of ADV, so impact is small. Futu fees are
per-share (~$0.0129/share all-in for non-US residents ≈ 0.8 bp at the bucket's
$164 median price; $0 for US residents). **10 bp is therefore the primary**, with
6 bp retained as a spread-only lower bound.

### Tradability sensitivity (pre-specified, secondary)
Restrict to names with `dollar_vol_20 >= $10M` and price `>= $5`. At large-cap
scale this binds on almost nothing and is expected to be close to the primary.

## What counts as an answer

- The sleeve is adopted only if `ΔCAGR` at 10 bp is positive **and** the 95%
  bootstrap lower bound is above zero.
- Otherwise it is **not adopted**, and the live union model stands unchanged.
- Break-even per-side cost is reported; if no crossing exists inside 6–50 bp,
  report `outside_grid`.
- An inconclusive interval is reported as inconclusive, not as evidence of no
  effect.
- Because this is a cross-check, a negative result does **not** invalidate the
  live model; it indicates the edge is universe- or period-specific.

## Scope and exclusions

- **One sleeve: large cap only.** Mid and small cap are out of scope. The prior
  survey found the small sleeve not executable at USD 1M (~16% of median Russell
  2000 ADV, 1.0–17.5 days to execute against a 5-day horizon, order ~13.7× the
  median opening auction) and the mid sleeve's cost ladder too low at 20 bp.
- **No** modification of the live S&P 500 + Nasdaq-100 union model.
- Long-only, no leverage, no shorting, no intraday execution, no stop-loss.
- **Penny stocks and OTC excluded.** Absent from the Russell 3000 data and not
  quotable on Futu OpenD.
- No top-k selection after seeing results.

## Known limitations (stated before any outcome is computed)

- **This is a cross-check, not a new strategy.** The live model already trades
  large caps. A positive result corroborates the live model on a different
  universe definition and an earlier period; it does not propose a new book.
- **Size look-ahead.** The bucket is assigned from a Nov-2026 weight snapshot, so
  today's winners sit in the bucket throughout history.
- **Survivorship.** Current IWV members only; 4,004 of 6,214 historical members
  have no free prices. Coverage rises from 934 feature-eligible names (2010) to
  1,938 (2023).
- **Annual membership granularity.** 13 annual snapshots forward-filled to 3,270
  daily dates; **the 2013 snapshot is missing**, so the 2012 snapshot governs two
  years.
- **Sector dummies are baked in from a Nov-2026 snapshot** — a second look-ahead.
- **Panel-wide rank features.** Three of the 40 features (`log_price`,
  `log_dollar_vol_20`, `amihud_60`) are cross-sectional ranks computed over the
  whole panel and are near-degenerate inside a bucket.
- **Period ends 2023**, three years before the live model. Nothing here speaks to
  2024–2026.
- **The 2022–2023 subperiod is unreliable.** On the same 249-day window, changing
  only the model head moves CAGR from −25.58% to +145.38% at 6 bp — a 171 pp
  specification sensitivity. Descriptive only.
- **No ADV or market-impact model exists** in the repository; `alpaca_backtest.py`
  puts the full account into the top-1 name with no liquidity check.
- **Name-count discrepancy unresolved:** 2,211 (three-sleeve framing) versus
  2,108 (saved predictions), 2,546 (feature panel), 2,548 (priced).

## Prior-work survey summary

Reports: `data/results/2026-12-07-size-sleeve-prior/{repo-size,alpha-size,cost-size}.md`.
Both external surveys were partially blocked from fetching primary documents;
their figures are tagged [V]/[S]/[U] and must be re-verified before any
deliverable.

- **Nothing in the repo stratifies by size.** No market-cap feature in either
  price feature set, no per-size benchmark, no per-name breakdown.
  `russell_kalman_study.backtest()` does not persist picked tickers, so a
  post-hoc size attribution of existing picks is impossible.
- **The pooled Russell prior is negative at every tested k and cost** (all seven
  combinations have ΔCAGR ≤ −5 pp). Russell turnover is nearly k-invariant
  (0.966 at k=1 → 0.827 at k=50).
- **Size gradient is ambiguous, split gross versus net.** Gross alpha favours
  small caps (Cakici et al. 2023: 2.37%/mo small vs 0.99%/mo large), but Israel &
  Moskowitz (2013) find momentum has "no reliable relation with size", and
  Novy-Marx & Velikov (2016) show high-turnover microcap gross 1.77%/mo becomes
  net −0.66%/mo.
- **Turnover, not size, is the binding constraint.** Buy/hold spreads are the
  most effective cost mitigation; banding beats naive frequency reduction.
- **Decay is not why small caps should fail** — McLean & Pontiff (2016) find
  post-publication decay is greater for cheap-to-arbitrage large/liquid
  portfolios.
- **Delisting bias scales inversely with size** (Shumway 1997: −30% average
  omitted delisting return, 5.21 pp/yr for the smallest decile). This is a small-
  and mid-cap problem and is largely absent from the large bucket.
- **Measured large-cap costs:** S&P 500 effective spread 6.1 bp; order at USD 1M
  is 0.05–2.6% of ADV; Futu fees ~0.8 bp at the bucket's median price for
  non-US residents.

## Design decisions still open

1. **Model fit scope** — fit panel-wide and restrict *selection* to the bucket
   (recommended; matches the live model's architecture and is coherent with the
   panel-wide rank features), or fit only on the bucket's 500 names (isolates
   within-bucket skill but makes the rank features inconsistent).
2. **Benchmark population** — feature-eligible names in the bucket (recommended,
   matches the strategy's opportunity set) or all in-universe names with prices.
3. **Benchmark cost convention** — charge the same per-side cost on the
   benchmark's own turnover. No existing benchmark charges anything; an
   equal-weight basket of 500 names has far lower turnover than a top-1 sleeve.
4. **Confirm the 10 bp primary** and the 6/10/20/50 grid.

### Sources

Repository: `analysis/russell_kalman_study.py`, `analysis/russell_study.py`,
`analysis/price_features.py`, `analysis/adaptive_kalman.py`,
`analysis/kalman_topk_study.py`, `analysis/alpaca_backtest.py`, and the JSONs
under `data/results/2026-11-30-russell3000-kalman-exploratory/` and
`data/results/2026-11-30-russell3000-price-exploratory/`.

External (selected): Jahan-Parvar & Zikes (2019) FEDS 2019-051; Novy-Marx &
Velikov (2016) RFS; Israel & Moskowitz (2013) JFE; Shumway (1997) JF; Shumway &
Warther (1999) JF; Cakici et al. (2023); Avramov, Cheng & Metzker (2023)
Management Science; McLean & Pontiff (2016) JF; Wu, Goyal & Jegadeesh (2026)
JFQA; Keim & Madhavan (1996) RFS; Kissell (2024); SEC Office of Analytics and
Research (April 2018); Frazzini, Israel & Moskowitz (2018) SSRN 3229719.
