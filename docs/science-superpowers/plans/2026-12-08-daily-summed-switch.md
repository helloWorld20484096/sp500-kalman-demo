# Daily-summed predictability with cost-aware mid-week switches: analysis plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with
> `science-superpowers:preregistering-analysis` BEFORE execution. Then use
> `science-superpowers:subagent-driven-analysis` (recommended) or
> `science-superpowers:executing-analysis` to run it step-by-step. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Question:** Does the daily log10 Kalman summed over the remaining week,
re-picked mid-week with a cost-aware switch, beat the fixed weekly top-1 on net
CAGR at 5.4 bps, full and holdout?

**Design:** Observational, longitudinal; the daily-summed switch arm and the
fixed weekly benchmark share the 40 features, target universe, timing and
costs. The changes are the daily target/updates and the intra-week switch.

**Data:** the daily panel (40 features + `fwd1`), the daily calendar, the
weekly signal dates/panel, `adj_open`, `weekly_returns.parquet`, the union
universe. Period 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.

**Primary analysis:** the daily log10 Kalman (the 40 features, `log10(1+fwd1)`,
the audited adaptive filter); the remaining-week sum `mu_d × n_remaining`;
the weekly book; the cost-aware switch; the top-1; net CAGR versus the fixed
weekly.

**Decision rule:** adoptable only if the daily-summed arm beats the fixed
weekly on net CAGR on **both** full and holdout, the full-sample paired
stationary-bootstrap 95% CI lower bound is > 0, and the paired difference has
t > 3. Otherwise no adoption.

---

## 0. Fixed conventions

- **Daily model:** the 40 `MODEL_FEATURES`; `y = log10(1+fwd1)` clipped to the
  daily cross-sectional 1%/99%; the audited adaptive Kalman (self-tuned q/r);
  the daily score `mu/sigma^2`; the predicted daily log10 `mu_d`; daily
  updates at the close; the warm-up from 1996.
- **Remaining-week sum:** at day `d`, `S = mu_d × n_remaining`, where
  `n_remaining` is the number of trading days to the weekly exit open; the
  unknown future days use the current features (the stale-feature
  assumption); the current holding is scored the same way. The ranking is by
  the daily score; the sum sets the switch benefit.
- **Threshold:** the round trip 2×5.4 bps = 10.8 bps = ~4.7e-4 in log10
  units; plus a pre-specified buffer (the winner's-curse margin) of 1e-4
  (about 2.3 bps) in the primary; the sensitivities at 0/2e-4.
- **Switch rule:** if `S_new − S_current > threshold`, sell the current and
  buy the new top-1 at the next open; at most one switch per day; the weekly
  rebalance resets the book (the Friday-signal top-1 at Monday's open); the
  weekly exit at the next weekly entry.
- **Costs/metrics:** 5.4 bps per side; daily-marked; 252 annualization;
  the benchmark is the fixed weekly top-1.
- **Inference:** the paired stationary bootstrap, `B=10,000`, mean block 10,
  seed `20261208`; the paired t with HAC `L=10`; t > 3 (Harvey et al. 2016);
  the Deflated Sharpe/PBO where feasible.
- **Power:** a 2% weekly tracking error gives an annualized-difference SE of
  ~4.2 pp; a 3 pp beat is t ~0.7; the decision requires the t > 3 and the
  holdout.

---

## Task 1: Daily data tensor

**Artifacts:**
- Create: `analysis/daily_sum_data.py`
- Reads: the daily panel, the calendar, the weekly signal dates
- Writes: `data/derived/daily_sum/tensor.pkl`

- [ ] **Step 1: Build**

The 40 daily features; `log10(1+fwd1)`; the daily cross-sections; the
1%/99% daily clip; the weekly book dates (the Monday entry; the weekly exit
open).

- [ ] **Step 2: Validate**

The recorded daily dates; 40 columns; finite X/y; the weekly entry/exit
indices; the `n_remaining` per day. Expected: `dates, 40 columns, 0 NaN`.

- [ ] **Step 3: Commit**

---

## Task 2: Daily model and remaining-week sum

**Artifacts:**
- Create: `analysis/daily_sum_core.py`
- Reads: the tensor

- [ ] **Step 1: Daily replay**

The audited adaptive Kalman on the daily log10 cross-section; the daily score;
the predicted `mu_d`; the daily updates; the warm-up.

- [ ] **Step 2: Synthetic and no-op checks**

A synthetic daily signal recovers the ranking (Spearman ≥ 0.9); the
week-start-constant check confirms that if the features are frozen, the daily
sum is a no-op (the sum ranking equals the daily ranking); the no-look-ahead
assertion (the features at `t`, the trade at `t+1`).

- [ ] **Step 3: Variance reconstruction**

The remaining-week sum's variance from the daily predictive variances **and
their cross-day covariance**, not the naive sum; report both. The score and
the switch use the mean; the variance is the risk diagnostic.

- [ ] **Step 4: Commit**

---

## Task 3: Switch engine and metrics (after pre-registration)

- [ ] **Step 1: Engine**

The weekly book; the daily top-1 by the sum; the current holding's sum; the
threshold; the next-open switch; the one/day; the weekly reset; the cash
never (the switch is name-to-name); the turnover/costs.

- [ ] **Step 2: Metrics**

Net CAGR/Sharpe/MDD/turnover; the switch count; the tracking error vs the
weekly; the full/holdout; the paired bootstrap; the paired t; the MDE.

- [ ] **Step 3: Validate**

The benchmark reproduction (43.11%, 1.032, −57.4%); the daily arm one row per
trading day; the cost accounting; the no-look-ahead.

- [ ] **Step 4: Commit**

---

## Task 4: Diagnostics and sensitivities

- [ ] **Step 1: Component decomposition**

The overnight/intraday split of the daily target; the switch-arm performance
by component; the next-open execution note; the component-conditional analysis
(the exploratory).

- [ ] **Step 2: Band/partial switching**

The threshold 0/2e-4/4.7e-4/1e-3; the half-position switch; the signal-scaled
band (the Gârleanu-Pedersen persistence); the no-trade band width; the
whipsaw.

- [ ] **Step 3: Multiple testing and power**

The Deflated Sharpe/PBO (the number of specifications); the paired t > 3; the
full/holdout; the two independent CAGRs (the context only).

- [ ] **Step 4: Commit**

---

## Task 5: Pre-registration gate and report

- [ ] **Step 1: Freeze**

Invoke `science-superpowers:preregistering-analysis`; freeze the daily log10
model, the sum, the threshold/buffer, the switch, the timing, the costs, the
benchmark, the decision rule, the bootstrap/t, and the diagnostic set.
Execute only after the freeze.

- [ ] **Step 2: Report**

Bottom line, confirmatory result, the switch count/tracking error, the
component analysis, the band/partial sensitivities, the power, the
reproducibility, the decision.

---

## Researcher degrees of freedom closed

- The daily model (the 40; the log10 fwd1; the adaptive filter); the daily
  updates; the warm-up.
- The sum (`mu_d × n_remaining`; the current features); the variance
  reconstruction.
- The threshold/buffer; the switch; the next open; the one/day; the weekly
  reset.
- The benchmark; the costs; the decision rule; the bootstrap/t; the
  diagnostics.

## Known limitations accepted

- The daily signal's absent edge (the prior daily-vs-weekly study); the summed
  daily noise; the stale future features; the next-open timing and the
  overnight/intraday components.
- The switch costs/whipsaw; the 43% benchmark's high variance; the power
  (a 3 pp beat is t ~0.7 at 2% tracking error).
- The log-target holdout failure (the weekly log10 study); the top-1 winner's
  curse; the NDX/survivorship.
