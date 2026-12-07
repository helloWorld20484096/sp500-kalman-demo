# Do large, mid, and small-cap Kalman sleeves beat their own benchmarks?

**Date:** 2026-12-07
**Status:** Framing approved (revised to three sleeves, k=1 primary).
Prior-work survey complete. Analysis design pending; several design decisions
below are unresolved and must be locked before pre-registration.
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

## Prior-work survey (2026-12-07)

Three independent surveys: repository evidence, external mid/small-cap alpha,
external cost evidence by capitalization tier. Reports are in
`data/results/2026-12-07-size-sleeve-prior/`. Both external surveys were
partially blocked from fetching primary documents; their figures are tagged
[V]/[S]/[U] in the reports and must be re-verified before any deliverable.

### Established facts from the repository

- **Nothing in the repo stratifies by size.** No market-cap feature in either
  price feature set, no IWV weight rank, no per-size benchmark, no per-name or
  per-liquidity breakdown of any Russell result. `russell_kalman_study.backtest()`
  does not even persist the picked tickers, so a post-hoc size attribution of
  existing picks is impossible. The size buckets, the bucket benchmarks and the
  per-bucket results must all be built from scratch, with no prior
  implementation to validate against.
- **The pooled Russell prior is already negative.** All seven Russell k/cost
  combinations in the full period have ΔCAGR ≤ −5 pp versus the pooled
  equal-weight benchmark (16.01% CAGR). At k=1 and 6 bp: 10.25% vs 16.01%, so
  −5.76 pp.
- **Russell turnover is nearly k-invariant.** `avg_turnover` 0.9660 (k=1) →
  0.8271 (k=50), versus 0.9419 → 0.6501 in the S&P 500. Going k=1 → k=50 cuts
  weekly replacement by only 14 pp in Russell against 29 pp in large caps.
- **Implied gross for pooled Russell k=1 is ~16.3%/yr** (derived from net −4.23%
  plus 20.09%/yr drag at 20 bp).
- **The Russell panel is already liquidity-screened** at `dollar_vol_20 >= $1M`
  (`analysis/price_features.py:141`) and has **no** row-level price floor, so the
  pre-registered `>= $10M` / `>= $5` tradability sensitivity is a filter on the
  stored panel, not a rebuild.

### Cost arithmetic at the locked k=1

Annual cost drag at Russell k=1 switch rate (0.9660), both legs charged
(`104 × p × c`):

| Bucket | Old primary | Drag | Corrected primary | Drag | Gross alpha needed |
|---|---:|---:|---:|---:|---:|
| Large | 6 bp | 6.0%/yr | 6 bp (spread+impact, fees separate) | 6.0%/yr | ≥ ~6 pp/yr |
| Mid | 20 bp | 20.1%/yr | **30–40 bp** | 30–40%/yr | ≥ ~30 pp/yr |
| Small | 50 bp | 50.2%/yr | **80–150 bp** | 80–151%/yr | ≥ ~80 pp/yr |

Against an implied pooled k=1 gross of ~16.3%/yr, the mid bucket needs roughly
double and the small bucket roughly five to nine times the pooled gross alpha.
This is arithmetic settled before any return is computed, and it is the single
most consequential fact for this study.

### Known confounds and artifacts

- **Delisting bias scales inversely with size.** Shumway (1997): average omitted
  delisting return −30%, costing the smallest decile 5.21 pp/yr. Shumway &
  Warther (1999) find no evidence a size effect ever existed on Nasdaq once
  corrected. Our data is current-members-only (4,004 of 6,214 historical members
  have no prices), so this bias is present and largest exactly where we are
  testing.
- **Costs by cap tier (corrected for k=1, USD 1M single-name sizing).** TAQ
  effective spreads (Jahan-Parvar & Zikes 2019, 2003–2017): S&P 500 6.1 bp,
  S&P 400 9.1 bp, S&P 600 20.0 bp. But at k=1 the order is a **block, not a retail
  trade**. SEC Office of Analytics and Research (April 2018, Q4 2017 TAQ, 1,994
  Russell 2000 names): median ADV 260,103 shares at median price $23.62 implies
  median daily dollar volume **~$6.1M**, so USD 1M is **~16% of ADV** for a median
  R2000 name. By ADV bucket: >100K shares/day (75% of names) → **10.3% of ADV**;
  50–100K (11%) → **54%**; ≤50K (15%) → **175%**. At 10% participation that is
  1.0 / 5.4 / **17.5 trading days** to execute, against a 5-day rebalance horizon
  that must cover both an exit and an entry. **For 15% of R2000 names the trade is
  not executable within a weekly rebalance at any price.**
- **Measured block costs are 4–7× the 50 bp assumption.** Keim & Madhavan (1996,
  RFS), 5,625 upstairs blocks in DFA's small-cap buy list (median cap $77M,
  median block price $8.38): mean temporary price effect **284 bp**, NASDAQ blocks
  **328 bp** vs NYSE/AMEX **186 bp**. Kissell (2024) prices a 10%-of-ADV full-day
  VWAP at 28.9 bp small / 77.5 bp micro. Wu/Goyal/Jegadeesh's square-root model is
  validated only below ~5% of ADV, so our footprint is outside its range. The
  defensible central estimate for a median R2000 name at USD 1M is
  **80–150 bp per side** — assembled from three non-overlapping sources, not a
  measured figure for this exact trade.
- **Revised cost ladder.** Mid cap should rise from 20 bp to **~30–40 bp** (4–10%
  of ADV; impact 18–36 bp plus a 9–13 bp spread). Large cap 6 bp survives on
  impact grounds (0.05–2.6% of ADV) but should be treated as spread+impact only,
  with fees modelled separately.
- **Opening-auction execution is physically unavailable in the small sleeve.** At
  USD 1M the order is ~13.7× the entire median microcap opening auction (~$73k).
- **LULD halt concentration.** At k=1 a single halt impairs 100% of a sleeve
  rather than 10%. ~11% of Tier 2 stocks paused in the SEC's Phase II window, and
  a Tier 2 pause occurred on 100% of trading days.
- **Turnover arithmetic at k=1.** `analysis/backtest.py:74` charges
  `turnover × 2 × cost_bps_side` with `turnover = 1.0` on a top-1 name change, so
  annual cost = `104 × p × c`. At the measured Russell k=1 switch rate (0.966) and
  80–150 bp, the small sleeve needs **80–151%/yr gross alpha to break even**; at
  the agent's p=0.7 illustration, 58–109%/yr. For reference the live large-cap
  model's gross is ~50%/yr.
- **Futu fees are per-share**, so explicit cost is a function of share price:
  ~$0.0129/share all-in for non-US residents equals 25.8 bp at $5/share, 12.9 bp
  at $10, 6.5 bp at $20, 2.6 bp at $50. US residents pay $0. The small bucket has
  the lowest prices and therefore the highest explicit fee.
- **Benchmark population mismatch.** Every existing benchmark averages over *all*
  in-universe names with prices (up to ~2,548) and charges zero cost, while the
  strategy can only pick feature-eligible names (934–1,937). The bucket benchmark
  population must be specified.
- **Panel-wide rank features.** Three of the 40 features (`log_price`,
  `log_dollar_vol_20`, `amihud_60`) are cross-sectional ranks computed over the
  whole panel, so they are near-degenerate inside a bucket.
- **Sector dummies are baked in from a Nov-2026 snapshot** — a second look-ahead
  alongside the size buckets.
- **The 2013 membership snapshot is missing**, so the 2012 snapshot governs two
  years.
- **The Russell study lacks the open-time state update** that this framing locks;
  the same defect cost 1.24 pp of CAGR in the union study.
- **The 2022–2023 holdout is unreliable.** On the same 249-day window, changing
  only the model head moves CAGR from −25.58% (LTR) to +145.38% (regression) at
  6 bp — a 171 pp specification sensitivity whose winner still has a CI spanning
  zero.

### Prior effect sizes

- **Size gradient is ambiguous, split along gross versus net.** Gross alpha
  favours small caps (Cakici et al. 2023: ML six-factor alpha 2.37%/mo small vs
  0.99%/mo large), and Avramov/Cheng/Metzker (2023) find profitability
  concentrated in microcap, distressed and illiquid names. But Israel &
  Moskowitz (2013, 1927–2011) find momentum has "no reliable relation with size",
  and Novy-Marx & Velikov (2016) show high-turnover microcap gross 1.77%/mo
  becomes **net −0.66%/mo**.
- **Turnover, not size, is the binding constraint.** Novy-Marx & Velikov find
  buy/hold spreads (stricter entry than maintenance) are the single most effective
  cost mitigation; FAJ (2024) finds banding beats naive frequency reduction.
- **Decay is not why small caps should fail.** McLean & Pontiff (2016) find
  post-publication decay is *greater* for cheap-to-arbitrage large/liquid
  portfolios, so slower small-cap decay is a genuine counterpoint to the
  cost-only story.
- **Concentration.** k=1 is below every diversification threshold in the
  literature, and the μ/σ² ratio may invert the gradient because small-cap
  variance and beta are mismeasured (lagged beta 0.31 for the smallest decile).
  This last point is inference, not literature.

### Relationship to prior work

This is a new test, not a replication. No study evaluates a long-only top-1 or
top-10 book against a bucket's own equal-weight benchmark, and no repository
result stratifies by size. The closest adjacent evidence is the pooled Russell
Kalman result, which is already negative at every tested k and cost.

### Design implications

1. Lock the **model fit scope**: fit panel-wide and restrict *selection* to each
   bucket (recommended, matches the live model's architecture and is coherent
   with panel-wide rank features), or fit separately per bucket (isolates
   within-bucket skill but shrinks cross-sections to 500 names and makes the
   panel-wide rank features inconsistent).
2. Lock the **benchmark population**: equal weight over feature-eligible names in
   the bucket (recommended, matches the strategy's opportunity set) or over all
   in-universe names with prices.
3. Lock the **benchmark cost convention**: charge the same per-side cost on the
   benchmark's own turnover. No existing benchmark charges anything, and an
   equal-weight basket of ~1,211 names has far lower turnover than a top-1 sleeve.
4. **Revise the primary costs.** At k=1 and USD 1M the correct ladder is roughly
   **6 bp large (spread+impact only, fees separate), 30–40 bp mid, 80–150 bp
   small** — not 6/20/50. Retain 6/20/50/100/150 as a sensitivity grid.
5. **The small sleeve at k=1 and USD 1M should not be run as an execution test.**
   The order is ~16% of median ADV, takes 1.0–17.5 days to execute at 10%
   participation against a 5-day horizon, is 13.7× the median opening auction, and
   needs 80–151%/yr gross alpha to break even. Options: cap the sleeve at
   ~USD 150–250k per name with a hard trailing 20–30-day *median* dollar-volume
   floor of ~$10M; drop weekly rebalancing in that sleeve; or declare it a
   signal-only test.
6. **The mid and small primaries at k=1 are close to arithmetically
   pre-determined to fail** given the cost drag versus implied gross. State this
   as an expected result rather than a surprise.
7. Report **break-even cost per bucket**, not CAGR alone, as the headline. The
   repository's own noise floor (171 pp specification sensitivity) makes a single
   CAGR comparison uninformative.
8. Implement the **open-time state update**; do not reuse
   `russell_kalman_study.py` as-is.
9. Correct the **period start** to 2010-07-02, the first realized weekly signal.
10. Reconcile the **name counts**: 2,211 (framing) versus 2,108 (saved
    predictions), 2,546 (feature panel), 2,548 (priced), 6,214 (historical
    members).
11. Treat the **2022–2023 subperiod as descriptive only**; it is demonstrably
    unstable to specification.
12. Report the **delisting-bias magnitude** as a stated limitation for the small
    bucket, not as a fixable defect — the data cannot recover delisted names.

### Sources

Repository: `analysis/russell_kalman_study.py`, `analysis/russell_study.py`,
`analysis/price_features.py`, `analysis/adaptive_kalman.py`,
`analysis/kalman_topk_study.py`, `analysis/alpaca_backtest.py`, and the JSONs
under `data/results/2026-11-30-russell3000-kalman-exploratory/` and
`data/results/2026-11-30-russell3000-price-exploratory/`. Surveys:
`data/results/2026-12-07-size-sleeve-prior/{repo-size,alpha-size,cost-size}.md`.

External (selected): Jahan-Parvar & Zikes (2019) FEDS 2019-051; Novy-Marx &
Velikov (2016) RFS; Israel & Moskowitz (2013) JFE; Shumway (1997) JF; Shumway &
Warther (1999) JF; Cakici et al. (2023); Avramov, Cheng & Metzker (2023)
Management Science; McLean & Pontiff (2016) JF; Wu, Goyal & Jegadeesh (2026)
JFQA; Frazzini, Israel & Moskowitz (2018) SSRN 3229719.
