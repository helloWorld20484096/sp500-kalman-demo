# Pre-registration: overnight versus intraday daily Kalman signal

**Frozen at commit:** 3fa39d100780727f351eea4394f21657791a64cb
**Question doc:** `docs/science-superpowers/questions/2026-12-08-overnight-intraday-split.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-08-overnight-intraday-split.md`

## Hypotheses

- **H0 (primary):** the overnight component's net top-1 CAGR minus the weekly
  5-day benchmark's net top-1 CAGR is ≤ 0.
- **H1 (primary, directional):** the difference is > 0, because the daily
  predictability is concentrated in the overnight component.
- **Secondary:** the intraday component's difference versus weekly; component
  rank IC and top-1 excess; net Sharpe, max drawdown, turnover.

## Primary analysis (exact)

**Components (same universe, 40 features, same q/r constants):**

1. **Overnight (primary):** label `adj_open[t+1]/adj_close[t] − 1`; features
   through close t−1 (`lag1_*`); enter at close t (market-on-close), exit at
   open t+1. The state at close t is updated only with overnight labels whose
   exit (open) is ≤ close t.
2. **Intraday (secondary):** label `adj_close[t+1]/adj_open[t+1] − 1`;
   features at close t; enter at open t+1, exit at close t+1. The state at open
   t+1 is updated only with intraday labels whose exit (close) is ≤ open t+1.
3. **Combined reference:** the audited daily open-to-open arm (features at
   close t, entry open t+1, exit open t+2).

**Universe/period:** union of S&P 500 PIT + Nasdaq-100 current membership;
eligible names with valid prices/features and ≥50 names per daily
cross-section; 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.

**Signal:** the daily adaptive Kalman with the fixed audited constants
(`ALPHA=0.05`, `Q0=1e-6`, `R0=0.0025`, `P0=10.0`, same q/r bounds). Top-1 by
μ/σ². No feature, label-horizon, or q/r tuning.

**Portfolio/costs:** single name; turnover 2 on a switch, 1 on first entry, 0
on a hold; 5.4 bps per side; 252-day annualization. The overnight arm reports
a +5 bps close-side slippage sensitivity as a secondary result.

**Benchmark:** the weekly 5-day open-to-open top-1 arm, daily-marked, same
per-side cost and period.

**Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
`20261208`; HAC `L=10`; MDE from the realized difference series.

## Prediction

- **Direction:** overnight − weekly > 0.
- **Prior evidence:** overnight momentum carries large-cap alpha (~1.04%/month
  three-factor in Lou et al. 2019); the combined daily top-1 excess was about
  +1 bp/day (t 0.24), consistent with a weak sum of opposite-signed components.
- **Magnitude:** expected to be small; the in-house MDE is about 60 pp/yr, so
  only a large effect is detectable.

## Decision rule

The confirmatory family has two tests (overnight vs weekly; intraday vs
weekly). The **overnight test is primary**; the intraday test is secondary.

The overnight component is adoptable iff all hold:

1. `Δ_full = CAGR_overnight − CAGR_weekly > 0` at 5.4 bps, and the paired
   stationary-bootstrap **one-sided 97.5% lower bound** (Šidák for two tests)
   is > 0.
2. `Δ_holdout > 0` at 5.4 bps.
3. `Sharpe_full(overnight) ≥ Sharpe_full(weekly) − 0.10`.
4. `MDD_full(overnight) ≥ MDD_full(weekly) − 0.05`.

The intraday component is evaluated with the same thresholds; if only intraday
passes, it is reported as a secondary finding requiring replication and does
not justify adoption. Otherwise the decision is **no adoption**.

## Sample size and stopping

- N is fixed by the data: all eligible days 2015-01-01 → 2026-11-27; holdout
  fixed. No optional stopping, no peeking-and-extending.
- Power: the in-house MDE is about 60 pp/yr at 80% power; the study is
  underpowered for small differences. A null is not evidence of no effect.

## Multiplicity

- Two confirmatory tests (overnight, intraday) versus weekly; Šidák-adjusted
  one-sided α = 0.025 each (97.5% lower bound).
- All other arms, metrics, and robustness checks are secondary or exploratory
  and cannot justify adoption.

## Secondary and exploratory (labeled)

- Component rank IC and top-1 excess (mechanism).
- Combined open-to-open reference and its overnight/intraday decomposition.
- MOC +5 bps close-side slippage.
- Winsorized 1%/99% component returns; cost sensitivity 0/10/20 bps;
  break-even cost.
- Overnight feature lag +1 day timing placebo.
- The "better component" comparison is descriptive.

## Planned deviations handling

- Any deviation is documented in the report and renders the affected analysis
  exploratory. The component labels/timings, overnight primary, Šidák
  correction, costs, metric, bootstrap and decision rule are frozen.

## Frozen data checksums

(recorded by `prereg.sh freeze`)

## Frozen data checksums

- data/derived/sp500_ndx_union_prices.parquet a2bcfbb2905a2349958174b777c18e6334a4e545
- data/derived/sp500_price_features_ndx_union.parquet 119d48f2c0bb3d0b443be5b5e7b9cd2642c1789a
- data/derived/sp500_ndx_union_universe.parquet 0b7d69e496ebcc957521d0d99835a0a7306d7295
