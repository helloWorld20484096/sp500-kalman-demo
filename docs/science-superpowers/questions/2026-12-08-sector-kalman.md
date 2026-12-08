# Sector-specific Kalman models vs the pooled union model

**Research question:** In the weekly S&P 500 + Nasdaq-100 union universe, does
replacing the single pooled 40-feature Kalman model with 11 separate GICS-sector
Kalman models (30 price/volume features each, minimum 15 names per sector-week,
global top-k selection) improve the net performance of the weekly top-k
portfolio?

**Background / motivation:** The live union model is a pooled cross-sectional
Kalman filter with 30 price/volume features plus 10 additive GICS sector dummies.
The dummies let sector averages differ, but every sector shares one set of
feature slopes. If momentum, volatility, or volume effects differ by sector, a
per-sector model could rank stocks better. This study informs one decision:
whether to replace the live pooled model with sector-specific models. A negative
result is also useful — it leaves the simpler pooled model in place. The live
site displays the model's ranking but does not trade; no live change is made
during the study.

**Hypotheses:**

- **H0 (null):** the per-sector arm's net CAGR minus the pooled arm's net CAGR is
  ≤ 0.
- **H1 (alternative, directional):** the difference is > 0, because
  sector-specific slopes capture heterogeneous feature efficacy.
- **Secondary outcomes:** net Sharpe, maximum drawdown, annual turnover, and
  weekly cross-sectional rank IC. A gain only in drawdown or only in IC does not
  count as improved performance for the switch decision.

**Population & unit of analysis:**

- **Unit:** stock-week, grouped by GICS sector.
- **Universe:** union of S&P 500 point-in-time membership and Nasdaq-100 current
  membership. The Nasdaq-100 side is current-membership only, so absolute levels
  are a look-ahead/survivorship upper bound, as in the prior union studies.
- **Period:** weekly week-ending cross-sections from 2015-01-01 to 2026-11-27;
  holdout 2025-11-01 to 2026-11-27.
- **Eligibility:** sector-labeled names only (non-null `sector` in
  `sp500_ndx_union_universe.parquet`), in sector-weeks with at least 15 names.
  Both the pooled and per-sector arms are evaluated on this same eligible set,
  including a rerun of the pooled model on it, so the comparison is not
  confounded by universe differences.

**Key variables (operationalized):**

- **Outcome (primary):** net CAGR of the weekly top-1 portfolio, open-to-open,
  equal weight, cost = 5 bps spread + 0.0000206 SEC fee + 2 bps ≈ 5.4 bps per
  side. Top-5 is reported diagnostically. Sharpe, maximum drawdown, annual
  turnover, and weekly cross-sectional Spearman rank IC (score vs next-week
  return, HAC t) are secondary.
- **Predictor / exposure:** model structure. Three arms use the same eligible
  universe, weekly label, holding period, costs, and fixed self-tuning Kalman
  constants (`ALPHA=0.05`, `Q0=1e-6`, `R0=0.0025`, `P0=10.0`, same q/r bounds;
  no per-arm tuning):
  1. **Pooled-live (baseline):** current pooled model, 30 price/volume features
     plus 10 sector dummies.
  2. **Per-sector (treatment):** 11 independent Kalman states, one per GICS
     sector, using the 30 price/volume features only. Sector dummies are
     constant within a sector and are dropped.
  3. **Pooled-30 (control):** pooled model with the same 30 price/volume
     features and no sector dummies, to separate "sector split" from "dropping
     dummies".
- **Covariates / controls:** identical eligible stock-weeks across arms;
  identical label construction and no-lookahead state timing (state used for a
  week's score is updated only with prior observable labels); identical cost and
  holding conventions. Sector assignment is taken from the universe's `sector`
  column; label coverage is a stated limitation, not a covariate.

**What counts as an answer:** H1 is supported only if the per-sector arm beats
**both** pooled arms on full-sample and holdout net CAGR, the paired stationary
bootstrap 95% CI for the difference excludes zero, and Sharpe does not fall by
more than 0.10 while maximum drawdown does not worsen by more than 5 percentage
points (provisional tolerances to be locked in pre-registration). Otherwise the
decision is **no switch**. The primary comparison is net top-1 CAGR; all other
arms, metrics, and subgroups are secondary and do not by themselves justify a
switch.

**Scope & exclusions:**

- Out of scope: partial pooling/hierarchical models, sector-neutral portfolio
  construction (global top-k selection is fixed), compact feature sets,
  point-in-time sector labels (not currently available), and any live-site or
  live-model change during the study.
- **Small-sector risk:** 5 of 11 sectors have 16–28 names per week
  (Communication Services 16, Energy 17, Materials 21, Real Estate 24,
  Utilities 28), so their per-sector estimates are noisy and prior-dominated.
  The ≥15-name rule keeps them in the primary arm by design; a secondary
  robustness check restricts to sectors with ≥30 names.
- **Cross-sector score scale:** each sector model has its own observation
  variance and coefficient uncertainty, so raw μ/σ² is not guaranteed to be
  comparable across sectors. The primary ranks raw μ/σ² globally (as requested);
  a pre-specified robustness check ranks within sector (percentile) before
  global selection.
- **Sector-label look-ahead:** labels come from a Nov-2026 snapshot, not a
  point-in-time history. The pooled model already uses sector dummies from this
  snapshot; the per-sector assignment makes the dependence stronger.
- **Coverage:** about 21% of 2015 in-universe rows lack a sector label, falling
  to about 1% in 2026. Unlabeled names are excluded from all arms.
- **Multiple comparisons:** 3 arms × 2 k values × full/holdout plus secondary
  metrics. Only the pre-specified primary comparison is confirmatory.

**Open questions for prior-work survey:**

- Sector-specific momentum, volatility, and volume predictability.
- Pooled vs hierarchical/sector-specific cross-sectional regression; shrinkage
  for small groups.
- GICS label look-ahead and survivorship bias in sector studies.
- Comparability of t-stat-like scores (μ/σ²) across separately estimated models.
