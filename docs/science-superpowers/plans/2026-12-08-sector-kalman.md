# Sector-varying Kalman models: analysis plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with
> `science-superpowers:preregistering-analysis` BEFORE execution. Then use
> `science-superpowers:subagent-driven-analysis` (recommended) or
> `science-superpowers:executing-analysis` to run it step-by-step. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Question:** In the weekly S&P 500 + Nasdaq-100 union universe, do
sector-varying feature slopes — estimated with a hierarchical partial-pooling
Kalman model that shrinks 11 GICS-sector slope deviations toward the pooled fit,
with fully separate per-sector models as a stress test — improve the net
performance of the weekly top-k portfolio?

**Design:** Observational, longitudinal cross-sectional prediction. Four
pre-specified model arms are compared on the same eligible stock-weeks, weekly
labels, holding period, and costs. The primary contrast is the hierarchical
arm versus the current pooled model; the fully separate arm is a stress test.

**Data:** `data/derived/sp500_ndx_union_prices.parquet`,
`data/derived/sp500_price_features_ndx_union.parquet`,
`data/derived/sp500_ndx_union_universe.parquet` (immutable). Weekly week-ending
cross-sections, 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.
Unit: stock-week within GICS sector.

**Primary analysis:** Net CAGR of the weekly top-1 portfolio at 5.4 bps per
side (open-to-open, equal weight), for the hierarchical arm versus the
pooled-live and pooled-30 arms, on the full sample and the holdout.

**Decision rule:** H1 is supported only if the hierarchical arm beats both
pooled arms on full-sample and holdout net top-1 CAGR, the paired stationary
bootstrap 95% CI for the full-sample hierarchical-minus-pooled-live CAGR
excludes zero, the holdout difference is positive, and Sharpe does not fall by
more than 0.10 while maximum drawdown does not worsen by more than 5 percentage
points. Otherwise the decision is no switch. The fully separate arm cannot by
itself justify a switch. Exact rules are frozen in pre-registration.

---

## 0. Fixed conventions (do not change after pre-registration)

- **Period:** record window 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27. `RECORD_START = 2015-01-01`, `HOLD_START = 2025-11-01`,
  `HOLD_END = 2026-11-27`.
- **Signal timing:** weekly signal on the last trading day of each ISO week;
  entry next open; the score for week `k` uses a state updated only with prior
  labels whose exit is at or before that week's entry open. Reuse the audited
  `replay_weekly` logic (`analysis/daily_vs_weekly_kalman_study.py:136-199`),
  not the older `predictions()` loop.
- **Costs:** `COSTS = [0.0, 5.4, 10.0, 20.0]` bps per side; primary index 1
  (5.4 bps). Turnover: 2 on a switch (sell + buy), 1 on first entry, 0 on a
  hold. Reuse `daily_returns`/`weekly_daily_returns` from
  `analysis/daily_vs_weekly_kalman_study.py:205-293`. Report the weekly
  compounded variant as a secondary check.
- **Annualization:** daily-marked weekly returns, 252 trading days
  (`arm_metrics`, `analysis/daily_vs_weekly_kalman_study.py:308-327`).
- **Inference:** paired stationary bootstrap, `B=10,000`, `mean_block=10`,
  `seed=20261208`, HAC `L=10`; reuse `stationary_indices`, `hac_se`,
  `bootstrap` (`analysis/daily_vs_weekly_kalman_study.py:348-419`).
- **Features:** 30 price/volume features (`PRICE_FEATURES`), fillna 0.5,
  percentile/winsorized as already stored. Pooled-live adds 10 sector dummies
  using the `sp500_price_features.py:29-32` convention (drop the
  alphabetically last sector, Utilities). Hierarchical and fully separate arms
  use the 30 features only.
- **Universe:** union S&P 500 PIT + Nasdaq-100 current membership. NDX side is
  a look-ahead upper bound; report it as such.
- **Eligibility:** `in_universe` and non-null `sector`. A sector-week is
  eligible when it has at least 15 names. The eligible set is the union of
  eligible sector-weeks; **all four arms are evaluated on exactly this set**.
  The pooled arms are rerun on it (do not cite the full-universe published
  number).
- **Primary metric:** net top-1 CAGR at 5.4 bps, full sample and holdout.
  Top-5 is a diagnostic. Sharpe, max drawdown, turnover, and weekly rank IC are
  secondary.
- **No tuning:** all self-tuning Kalman constants stay at their audited values
  (`ALPHA=0.05`, `Q0=1e-6`, `R0=0.0025`, `P0=10.0`, q/r bounds). The only
  fitted hyperparameter is the hierarchical shrinkage variance `tau2`, selected
  online by the pre-specified expanding-window rule in Task 3.

---

## Task 1: Build the eligible sector panel

**Artifacts:**
- Create: `analysis/sector_kalman_panel.py`
- Reads: `data/derived/sp500_ndx_union_prices.parquet`,
  `data/derived/sp500_price_features_ndx_union.parquet`,
  `data/derived/sp500_ndx_union_universe.parquet`
- Writes: `data/derived/sector_kalman/panel.parquet`,
  `data/derived/sector_kalman/calendar.parquet`,
  `data/derived/sector_kalman/coverage.json`

- [ ] **Step 1: Write the weekly panel and eligibility code**

```python
prices = pd.read_parquet(PRICES, columns=["date", "ticker", "open", "close", "adj_close"])
prices = prices[(prices.open > 0) & (prices.close > 0) & prices.adj_close.notna()]
prices["adj_open"] = prices.open * prices.adj_close / prices.close
adj = prices.pivot(index="date", columns="ticker", values="adj_open").sort_index()
dates = pd.DatetimeIndex(adj.index)
# week-ending signal dates = max date per ISO week
key = dates.isocalendar()
signal_dates = pd.DatetimeIndex(
    pd.Series(dates, index=dates).groupby(
        key["year"].astype(str) + "-" + key["week"].astype(str)
    ).max().sort_values().values
)
universe = pd.read_parquet(UNIVERSE)
universe = universe[universe.in_universe & universe.sector.notna()]
universe["date"] = pd.to_datetime(universe["date"])
date_to_week = pd.Series(week_key, index=dates)
week_to_signal = pd.Series(dates, index=dates).groupby(week_key).max()
universe["signal_date"] = universe["date"].map(date_to_week).map(week_to_signal)
counts = universe.groupby(["signal_date", "sector"]).ticker.nunique()
eligible = counts[counts >= 15].reset_index()
```

Merge features, labels (`fwd5` from `adj_open[i+6]/adj_open[i+1]-1`), and the
eligible sector-weeks. Write one row per eligible stock-week with `date`,
`ticker`, `sector`, the 30 features, `fwd5`, and boolean `eligible`.

- [ ] **Step 2: Validate the panel**

Run: `python -m analysis.sector_kalman_panel --check`

Expected: date range 2015-01-01 → 2026-11-27; 11 sectors; no eligible row with
a null sector; label coverage printed by year (about 80% in 2015 → 99% in
2026); median eligible names per week printed; every sector-week in the panel
has ≥15 names. Assert that filtering did not silently drop tickers with finite
labels and positive prices.

- [ ] **Step 3: Write coverage and lag diagnostics**

`coverage.json`: share of in-universe rows with a sector label by year; name
share per sector by year; number of sector-weeks below 15 names; the same after
excluding the known reclassified names (Task 6 list). Commit the panel,
calendar, and coverage artifacts.

---

## Task 2: Build cross-sections and the two pooled baselines

**Artifacts:**
- Create: `analysis/sector_kalman_study.py` (model section)
- Reads: `data/derived/sector_kalman/panel.parquet`
- Writes: `data/results/2026-12-08-sector-kalman/pooled_predictions.parquet`,
  `.../pooled_returns.parquet`

- [ ] **Step 1: Build weekly cross-sections**

For each signal date, build:
- `pooled_live`: X = intercept + 30 features + 10 sector dummies (41 columns);
  y = `fwd5`; eligible names only.
- `pooled_30`: X = intercept + 30 features; y = `fwd5`.
- `by_sector`: dict `(date, sector) -> (tickers, X_30, y)` for sectors with
  ≥15 names.

Validate: `X.shape[1] == 41` for pooled-live, `31` for the 30-feature models;
the dummy columns match `MODEL_FEATURES` exactly; no row has a missing sector.

- [ ] **Step 2: Run the audited no-lookahead replay for each pooled arm**

Parameterize the replay by feature columns and cross-section dict. For each
week, apply prior labels whose exit is at or before the entry open, then score.
Record top-1 and top-5 picks, μ, variance, score, `signal_date`, `entry_date`,
`exit_date`, `last_label_date`, `last_label_exit_date`, and the state
snapshot (β, P, q, r) used for scoring.

- [ ] **Step 3: Validate the replay timing**

Assert for every week: `last_label_exit_date <= entry_date`; the state used for
scoring is the snapshot before that week's label update; a synthetic future-label
perturbation does not change any score with `signal_date <=` the perturbation
start. Assert 50-name gate behavior on the eligible set.

- [ ] **Step 4: Commit**

Commit the cross-section and replay code with the timing assertions.

---

## Task 3: Hierarchical partial-pooling arm

**Artifacts:**
- Create: `analysis/sector_kalman_hier.py`
- Reads: `data/derived/sector_kalman/panel.parquet`
- Writes: `data/results/2026-12-08-sector-kalman/hier_predictions.parquet`,
  `.../tau_selection.json`

**Estimator (fixed specification):** the pooled-30 filter supplies the common
dynamics. For each sector and each observable label, the sector slope vector is
the posterior from that sector's cross-section with prior
`β ~ N(β_pooled, P_pred + tau2 * I)`, where `P_pred = P_pooled + q I` is the
pooled predictive state covariance. The sector posterior is then used to score
the next week's cross-section; the common denominator is the pooled-30
predictive variance `x' P_pred x + r`. `tau2` is a single global shrinkage
variance, selected online by expanding-window one-step-ahead predictive log
density (Step 2).

- [ ] **Step 1: Implement the pooled-centered sector update**

```python
def sector_update(beta_prior, P_prior, X, y, r):
    d = beta_prior.size
    jitter = 1e-9 * np.eye(d)
    A = np.linalg.inv(P_prior + jitter)
    A_post = A + (X.T @ X) / r
    b = A @ beta_prior + (X.T @ y) / r
    P_post = 0.5 * (np.linalg.inv(A_post + jitter) + np.linalg.inv(A_post + jitter).T)
    return P_post @ b, P_post

def update_posteriors(label_items, posteriors, pooled_snap_at_label, tau2):
    """Update each sector with its last observable label, before scoring."""
    beta0, P_pred, r = pooled_snap_at_label
    P_prior = P_pred + tau2 * np.eye(beta0.size)
    for sec, (_, X_label, y_label) in label_items.items():
        posteriors[sec], _ = sector_update(
            beta0, P_prior, X_label, y_label, r
        )
    return posteriors

def hierarchical_scores(week_items, posteriors, pooled_snap):
    """Score the current week with the posteriors updated from prior labels."""
    beta0, P_pred, r = pooled_snap
    out = {}
    for sec, (tickers, X_score, _) in week_items.items():
        mu = X_score @ posteriors[sec]
        var_common = (
            np.einsum("ij,jk,ik->i", X_score, P_pred, X_score) + r
        )
        out[sec] = (tickers, mu / np.maximum(var_common, 1e-8))
    return out
```

The sector posterior for scoring week `k` is computed from the last observable
label (the same `k-1`/`k-2` rule as the audited replay). No sector state is
carried across weeks beyond the pooled dynamics; this is deliberate: the
hypothesis is sector-varying slopes around common dynamics, not an independent
random walk per sector.

- [ ] **Step 2: Select `tau2` online by expanding-window predictive log density**

Grid: `tau2 ∈ {1e-4, 1e-3, 1e-2, 1e-1, 1.0}`. Maintain one sector posterior per
grid point. For each observable label, before seeing `y`, compute the
one-step-ahead predictive log density of `y` under
`N(X β_prior(tau2), X P_prior(tau2) X' + r)` for every `tau2`, add it to that
`tau2`'s cumulative mean score, then update that `tau2`'s sector posterior. At
each scoring week, choose the `tau2` with the highest cumulative mean log
density over labels whose exits are at or before the entry open; ties within
1e-4 nats choose the smaller `tau2`. Use that `tau2`'s posteriors to score the
week. For the first 26 weeks (no or few prior labels), use the pre-specified
default `tau2=1e-2`. Report the `tau2` path and cumulative scores.

Validate: the choice at week `k` depends only on labels with exit ≤ entry open;
perturbing future labels does not change it. Assert no full-sample or holdout
label enters the choice.

- [ ] **Step 3: Run the hierarchical replay**

For each week, apply the same prior-label logic; score with the latest sector
posteriors and the common pooled variance; select global top-1/top-5. Record
the same fields as the pooled arms, plus the sector posterior β and the
online-selected `tau2`.

- [ ] **Step 4: Validate on synthetic data (mandatory)**

Generate a synthetic panel with 11 sectors, 30 features, 200 weeks, 18–60 names
per sector; common slopes β plus known sector deviations γ_s with a known
`tau2_true`. The common β is not separately identified from the mean sector
deviation, so validate **total slopes** and the filter itself, not β against
truth. Confirm:
- the pooled filter matches a pooled OLS on the same data (corr > 0.99);
- the hierarchical total slopes (`β_pooled + γ_s`) recover the truth
  (mean corr > 0.99, mean RMSE < 0.01);
- the fully separate arm also recovers the truth (positive control);
- the online selection's final `tau2` is within one grid step of `tau2_true`;
- the hierarchical total-slope RMSE is within 2× the separate arm's (gross
  error guard).
If any check fails, stop and report; do not run the real outcomes.

The initial synthetic run (seed 20261208) passes all five checks:
filter-vs-OLS corr 0.9993; hierarchical total corr 0.9994 / RMSE 0.0036;
separate total corr 0.9998 / RMSE 0.0025; selected τ = 0.01 (true).
Artifact: `data/results/2026-12-08-sector-kalman/validation_synthetic.json`.

- [ ] **Step 5: Commit**

Commit the estimator, τ grid, selection window, and the synthetic validation
script and outputs.

---

## Task 4: Fully separate per-sector stress test

**Artifacts:**
- Create: `analysis/sector_kalman_separate.py`
- Writes: `data/results/2026-12-08-sector-kalman/separate_predictions.parquet`

- [ ] **Step 1: Run 11 independent filters**

For each sector, initialize `KFState.initial(30)`, replay its weekly
cross-sections with the same no-lookahead timing, and require ≥15 names per
sector-week (sectors below the gate are skipped that week). Score
`mu / var` within the sector.

- [ ] **Step 2: Build the two ranking variants**

- `separate_raw`: global top-1/top-5 by raw μ/σ² across all sectors.
- `separate_pct`: convert each week's sector scores to within-sector percentiles
  (0–100, average rank for ties), then select global top-1/top-5 by percentile
  (tiebreak: raw score). `separate_pct` is the primary stress-test ranking;
  `separate_raw` is a diagnostic only.

- [ ] **Step 3: Validate**

Assert one score per eligible stock-week; 11 sector states; the percentile
transform is within-sector and uses the same week's cross-section; no
future-label use. Report the correlation between raw and percentile ranks.

---

## Task 5: Backtests, metrics, and inference

**Artifacts:**
- Create: `analysis/sector_kalman_backtest.py`
- Writes: `data/results/2026-12-08-sector-kalman/returns.parquet`,
  `.../results.json`, `.../bootstrap.json`

- [ ] **Step 1: Backtest each arm**

Use `weekly_daily_returns` for daily-marked weekly holds (primary) and
`weekly_compounded` as a secondary check. Arms: `pooled_live`, `pooled_30`,
`hier` (selected τ), `separate_pct` (primary stress), `separate_raw`
(diagnostic). Benchmark: equal-weight eligible universe, same dates, no cost;
also report a benchmark charged its own turnover (secondary).

- [ ] **Step 2: Compute metrics**

Use `arm_metrics` for each arm at 0/5.4/10/20 bps, full sample and holdout:
CAGR, Sharpe, max drawdown, average and annual turnover, switch rate. Weekly
rank IC: Spearman correlation between score and `fwd5` within each week's
eligible cross-section, averaged over weeks, HAC `L=10`.

- [ ] **Step 3: Inference**

For the primary contrast `hier - pooled_live` and the secondary
`hier - pooled_30`:
- align daily-marked net log-return series on common dates;
- paired stationary bootstrap (`B=10,000`, block 10, seed 20261208) for ΔCAGR
  and ΔSharpe, full sample and holdout separately;
- HAC `L=10` t-stat for the mean daily log-return difference;
- compute the MDE at 80% power using the in-house formula
  (`mde_log = 2.802 * 252 * se`, `mde_cagr = (1 + cagr_ref) * mde_log`) and
  report it. State explicitly that the study can only detect large effects.
- Report `separate_pct - pooled_live` and `separate_raw - pooled_live` as
  stress-test diagnostics; they cannot drive the switch.

- [ ] **Step 4: Apply the decision rule**

The decision is frozen in pre-registration. Do not re-decide after seeing the
results. If the hierarchical arm fails any criterion, the decision is no switch,
regardless of the stress-test arm.

- [ ] **Step 5: Commit**

Commit the backtest code and results JSON.

---

## Task 6: Confound and robustness checks

**Artifacts:**
- Create: `analysis/sector_kalman_robust.py`
- Writes: `data/results/2026-12-08-sector-kalman/robustness.json`

- [ ] **Step 1: GICS reclassification sensitivity**

Build `data/derived/sector_kalman/reclassified.csv` from the S&P DJI/MSCI 2018
and 2023 announcement lists. Minimum required entries (add any other S&P 500
migrants named in the announcements):
- 2018-09-28: GOOGL, GOOG, META, DIS, NFLX, CMCSA (Communication Services);
- 2023-03-17: V, MA, PYPL, FIS, FI, GPN, FLT, JKHY (Financials); ADP, PAYX, BR
  (Industrials); TGT, DG, DLTR (Consumer Staples).
Validate each ticker exists in the panel on or after the effective date; if a
ticker is missing, log it and continue. Rerun the four arms excluding these
names for the full-sample comparison. This is a partial sensitivity: the
confirmatory holdout is post-2023, where the snapshot labels are approximately
valid. Report ΔCAGR for the primary contrast with and without the exclusions.

- [ ] **Step 2: Period sensitivity**

Rerun the primary contrast on post-2018-09-28 and post-2023-03-17 subsamples
(the latter overlaps the holdout; label it descriptive). The confirmatory
holdout is already post-2023, so report the label coverage there.

- [ ] **Step 3: Sector-size sensitivity**

Rerun the hierarchical and separate arms using only sectors with ≥30 names
(Financials, IT, Industrials, Health Care, Consumer Discretionary, Consumer
Staples). Report the primary contrast.

- [ ] **Step 4: Label placebo**

Within each week, shuffle sector labels across eligible names while preserving
sector sizes; rerun the hierarchical arm. Expect no improvement. Report the
placebo ΔCAGR distribution (one shuffle is a diagnostic; use 20 shuffles with
the same seed for a null band).

- [ ] **Step 5: S&P-only point-in-time robustness**

Rerun the primary contrast on the S&P 500 PIT universe
(`sp500_price_features.parquet`, `sp500_universe_all_pit.parquet`) with the same
sector eligibility. This removes the NDX current-membership look-ahead, though
not the sector-label snapshot. Report it as a secondary check.

- [ ] **Step 6: Score-scale diagnostic**

For the fully separate arm, report the rank correlation between raw and
within-sector percentile scores, the sector composition of the top-1/top-5 over
time, and the same for the hierarchical arm. If the raw-score edge vanishes
under percentile ranking, state that it was a scale/sector-composition effect.

- [ ] **Step 7: Commit**

Commit the robustness script and JSON, with all pre-specified checks reported
including disconfirming ones.

---

## Task 7: Figures and report

**Artifacts:**
- Create: `analysis/sector_kalman_figures.py`
- Create: `docs/science-superpowers/reports/2026-12-08-sector-kalman.md`
- Writes: `data/results/2026-12-08-sector-kalman/figures/`

- [ ] **Step 1: Produce figures**

- Equity curves: four arms, full sample and holdout, 5.4 bps.
- ΔCAGR bootstrap distributions: hierarchical vs pooled-live and vs pooled-30;
  full and holdout.
- Sector composition of top-1/top-5 over time (hierarchical and separate).
- `tau2` selection curve (predictive log density vs grid).
- Coefficient stability: week-to-week sign agreement and rank correlation of
  sector deviations; shrinkage magnitude.
- Coverage and reclassification sensitivity.

- [ ] **Step 2: Write the report**

Follow the in-house report structure
(`docs/science-superpowers/reports/2026-12-07-daily-vs-weekly-kalman.md`):
bottom line, confirmatory result, exploratory/robustness, mechanism, limitations,
deviation log, reproducibility. Label the primary result and every secondary
result correctly.

- [ ] **Step 3: Commit and archive**

Commit figures, report, and results. Record SHA-256 of the three input files,
the environment (`pip freeze`), the seed, and the code commit in
`data/results/2026-12-08-sector-kalman/`.

---

## Task 8: Pre-registration and execution gate

- [ ] **Step 1: Freeze the plan**

Invoke `science-superpowers:preregistering-analysis`. Freeze: the four arms,
the τ grid and selection window, the eligibility rule, the primary metric and
cost, the decision rule, the bootstrap settings, and the robustness checks.
Any change after freeze is a documented deviation.

- [ ] **Step 2: Execute**

Only after the freeze, run the pipeline with
`science-superpowers:subagent-driven-analysis` or
`science-superpowers:executing-analysis`. Do not inspect outcomes before the
freeze.

---

## Researcher degrees of freedom closed by this plan

- Arm definitions, feature sets, and the dummy-drop convention.
- Eligibility (sector-labeled, ≥15 names per sector-week) and the common set
  for all arms.
- No-lookahead timing (`replay_weekly` logic).
- `tau2` grid, selection window, and selection metric.
- Primary metric (net top-1 CAGR at 5.4 bps), periods, and annualization.
- Bootstrap settings, seed, block length, HAC lag.
- Decision rule and its tolerances.
- Robustness checks and the reclassified-name list.
- No post-hoc k, feature, sector, or period selection.

## Known limitations accepted

- Sector labels are a Nov-2026 snapshot, not point-in-time; the full-sample
  result is an upper bound. The holdout is post-2023, where the snapshot is
  approximately valid.
- NDX membership is current-only; the S&P-only check bounds the effect.
- 5 of 11 sectors have 16–28 names/week; the hierarchical arm shrinks them, and
  the ≥30-name check tests dependence on large sectors.
- Power is low (~60 pp/yr MDE); a null result does not rule out small gains.
- The hierarchical estimator shares pooled dynamics by design; it is not a
  full random-walk model per sector.
