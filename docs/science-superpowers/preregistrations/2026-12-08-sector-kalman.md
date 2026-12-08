# Pre-registration: sector-varying Kalman models

**Frozen at commit:** 426c606ab71aadb03311d5afb6f409e4bc180d0f
**Question doc:** `docs/science-superpowers/questions/2026-12-08-sector-kalman.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-08-sector-kalman.md`

## Hypotheses

- **H0:** the hierarchical sector-varying model's net top-1 CAGR minus the
  pooled-live model's net top-1 CAGR is ≤ 0.
- **H1 (directional):** the difference is > 0, because sector-varying slopes
  capture heterogeneous feature efficacy.
- **Secondary:** hierarchical vs pooled-30; net Sharpe, maximum drawdown,
  annual turnover, and weekly rank IC. A gain only in drawdown or only in IC
  does not count as improved performance for the switch decision.

## Primary analysis (exact)

**Arms (all on the same eligible stock-weeks):**

1. **Pooled-live (baseline):** one 40-feature adaptive Kalman filter (30 price
   features + 10 sector dummies, reference = Utilities); audited no-lookahead
   weekly replay.
2. **Hierarchical (treatment):** pooled-30 filter (30 features, no dummies)
   supplies the common dynamics. Eleven sector deviation states
   `γ_s` satisfy `β_sector = β_pooled + γ_s`; each `γ_s` is a random walk with
   the pooled process noise `q`, prior `γ_s ~ N(0, tau2 * I)`, updated on the
   residual `y - X β_pooled` with the pooled observation variance `r`.
3. **Fully separate (stress test):** 11 independent 30-feature adaptive Kalman
   filters, minimum 15 names per sector-week; scores standardized within sector
   before global selection; raw-score version diagnostic only.
4. **Pooled-30 (control):** pooled 30-feature filter with no dummies.

**Eligibility:** `in_universe` and non-null `sector`; a sector-week is eligible
when it has at least 15 names. All four arms use exactly this set. The record
window is 2015-01-01 → 2026-11-27; the holdout is 2025-11-01 → 2026-11-27.

**Online tau selection:** grid `{1e-4, 1e-3, 1e-2, 1e-1, 1.0}`; one set of
sector states per grid point. For every observable label, before seeing `y`,
compute the one-step-ahead predictive log density of `y` under
`N(X γ_prior, X P_prior X' + r)`, add it to that tau's cumulative mean score,
then update the state. At each scoring week, choose the tau with the highest
cumulative mean log density over labels whose exits are at or before the entry
open; ties within 1e-4 nats choose the smaller tau. Default `tau2=1e-2` for the
first 26 weeks.

**Score:** `β_s = β_pooled + γ_s`; `score = μ / (x' P_pred x + r_pooled)`, where
`P_pred` and `r_pooled` come from the pooled-30 state. Top-1 primary, top-5
diagnostic.

**Timing:** weekly signal on the last trading day of the ISO week; entry next
open; a week's score uses a state updated only with prior labels whose exit is
at or before that entry open (audited `replay_weekly` logic).

**Primary metric:** net CAGR of the weekly top-1 portfolio, open-to-open, equal
weight, 5.4 bps per side (turnover 2 on a switch, 1 on first entry, 0 on a
hold), daily-marked weekly holds, 252-day annualization.

**Inference:** paired stationary bootstrap, `B=10,000`, mean block 10 trading
days, seed `20261208`; HAC `L=10` for the mean daily log-return difference.

## Prediction

- **Direction:** positive (hierarchical minus pooled-live net top-1 CAGR > 0).
- **Prior evidence:** retaining the sector component helped about 78% of
  long-only trials (Ehsani, Harvey & Li 2023); industry momentum is real
  (Moskowitz & Grinblatt 1999, 0.43%/month); partial pooling beat separate
  models in panel forecasting (Pesaran et al. 2026, ~8% MSFE).
- **Magnitude:** expected to be small. The in-house minimum detectable effect
  is about 60 pp/yr at 80% power for this weekly contrast, so only a large
  effect is detectable.

## Decision rule

H1 is supported **if and only if all** of the following hold:

1. `Δ_full = CAGR_hier - CAGR_pooled_live > 0` at 5.4 bps, and the paired
   stationary-bootstrap 95% CI lower bound for `Δ_full` is > 0.
2. `Δ_holdout = CAGR_hier - CAGR_pooled_live > 0` at 5.4 bps.
3. `Δ_full` and `Δ_holdout` versus **pooled-30** are both > 0 (point estimates).
4. `Sharpe_full(hier) >= Sharpe_full(pooled_live) - 0.10`.
5. `MDD_full(hier) >= MDD_full(pooled_live) - 0.05` (no worse by more than 5
   percentage points).

Otherwise the decision is **no switch**. The fully separate arm cannot by
itself justify a switch. Disconfirming result: any one of (1)–(5) fails, or
`Δ_full ≤ 0`, or the CI lower bound ≤ 0.

## Sample size and stopping

- N is fixed by the data: all eligible weeks from 2015-01-01 to 2026-11-27;
  the holdout is fixed at 2025-11-01 → 2026-11-27. No optional stopping, no
  peeking-and-extending, no post-hoc period selection.
- Power: the in-house MDE is about 60 pp/yr at 80% power; the study is
  underpowered for small differences. A null result does not rule out a small
  improvement.

## Multiplicity

- **One confirmatory test:** the full-sample hierarchical-minus-pooled-live
  net top-1 CAGR contrast, together with the pre-specified conjunction in the
  decision rule. No correction is applied because the confirmatory family has
  one test.
- All other arms, metrics, k values, subsamples, and robustness checks are
  secondary or exploratory and cannot justify a switch.

## Secondary and exploratory (labeled)

- **Secondary:** hierarchical vs pooled-30; top-5; Sharpe, max drawdown,
  turnover, weekly rank IC; fully separate percentile-ranked stress test;
  fully separate raw-score diagnostic.
- **Exploratory:** GICS reclassification exclusions (2018/2023 lists);
  post-2018-09-28 and post-2023-03-17 subsamples; sectors with ≥30 names;
  sector-label placebo (20 shuffles); S&P-only point-in-time universe;
  score-scale and sector-composition diagnostics; the tau path.
- The fully separate arm is a stress test, not confirmatory.

## Planned deviations handling

- Any deviation from this registration is documented in the report and renders
  the affected analysis exploratory. The arms, online tau rule, eligibility,
  costs, primary metric, bootstrap settings, and decision rule are frozen.

## Frozen data checksums

(recorded by `prereg.sh freeze`)

## Frozen data checksums

- data/derived/sp500_ndx_union_prices.parquet a2bcfbb2905a2349958174b777c18e6334a4e545
- data/derived/sp500_price_features_ndx_union.parquet 119d48f2c0bb3d0b443be5b5e7b9cd2642c1789a
- data/derived/sp500_ndx_union_universe.parquet 0b7d69e496ebcc957521d0d99835a0a7306d7295
