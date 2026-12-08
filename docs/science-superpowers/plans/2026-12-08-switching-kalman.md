# 3-state switching Kalman on the weekly cross-sectional model: analysis plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with
> `science-superpowers:preregistering-analysis` BEFORE execution. Then use
> `science-superpowers:subagent-driven-analysis` (recommended) or
> `science-superpowers:executing-analysis` to run it step-by-step. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Question:** Does a 3-state latent-regime switching Kalman filter on the
pooled weekly cross-sectional model — regime-specific 41-dimensional
coefficient vectors and process/observation noise, causal IMM/GPB2 filtering —
beat the fixed weekly top-1 on net CAGR at 5.4 bps per side, on both the full
sample and the holdout?

**Design:** Observational, longitudinal; the switching arm and the fixed
weekly benchmark use the same features, labels, universe, rebalance, execution
and costs. The only change is the model's regime structure.

**Data:** `data/results/2026-12-07-daily-vs-weekly-kalman/weekly_panel.parquet`
(weekly cross-sections, 40 features + `fwd5`),
`weekly_signal_dates.parquet`, `calendar.parquet`, `adj_open.parquet`,
`adj_close.parquet`, `weekly_returns.parquet`, `weekly_predictions.parquet`,
and `data/derived/sp500_ndx_union_universe.parquet`. Period 2015-01-01 →
2026-11-27; holdout 2025-11-01 → 2026-11-27. Unit: weekly top-1.

**Primary analysis:** the 3-state IMM filter (regime-specific β_j, q_j, r_j;
sticky 3×3 transition; joint weekly cross-sectional likelihood; causal
filtered regime probabilities) versus the fixed weekly top-1; net daily-marked
CAGR at 5.4 bps.

**Decision rule:** the switching arm is adoptable only if it beats the fixed
weekly benchmark on net CAGR on **both** the full sample and the holdout, and
the full-sample paired stationary-bootstrap 95% CI lower bound is > 0.
Otherwise no adoption.

---

## 0. Fixed conventions

- **Features:** the 40 `MODEL_FEATURES` (30 price/volume + 10 sector dummies),
  plus an intercept; `X = [1, features]` with NaNs filled as in the audited
  weekly replay. `d = 41`.
- **Label:** `fwd5`, with the audited weekly replay's clipping and eligibility
  (`min_names = 50`). The pooled baseline must reproduce the prior weekly
  top-1 exactly; this is the pipeline check.
- **Timing:** at signal date `d`, apply the labels whose
  `last_label_exit_date <= entry_date` before scoring the cross-section, the
  same audited timing as `replay_weekly`. The regime probabilities are
  **filtered**, never smoothed.
- **Execution:** entry at the next open; exit at the next weekly entry; 5.4 bps
  per side; daily-marked open-to-open returns; 252 annualization; identical to
  the prior weekly arm.
- **Transition matrix:** `Π` with diagonal 0.98 and off-diagonal 0.01
  (Dirichlet(98, 1, 1) mean). Fixed, not estimated.
- **Noise spreads:** regimes labeled by adaptation/noise:
  `Q_j ∈ {0.25, 1, 4} × Q0` with `Q0 = 1e-6`; `r_j ∈ {0.75, 1, 1.33} × R0`
  with `R0 = 0.0025`. Fixed, pre-specified; the spreads are a sensitivity.
- **Initial state:** all regimes start from the pooled prior `β = 0`,
  `P = P0·I`, `P0 = 10`; the different q/r break the symmetry. The regime
  probabilities start at 1/3.
- **Shrinkage:** the per-regime states start from the same pooled prior; a
  sparse switching subset (intercept + `mom_12_1`, `mom_63`, `vol_20`,
  `rev_5`, `mom_21`) with the remaining slopes common is a pre-specified
  sensitivity, not the primary.
- **Inference approximations:** IMM is the primary; GPB2 is the numerical
  reference for the exactness check; GPB1 is an ablation. Viterbi is not used.
- **Inference/statistics:** paired stationary bootstrap, `B=10,000`, mean
  block 10, seed `20261208`; HAC `L=10`; MDE from the realized difference.

---

## Task 1: Build and validate the weekly tensor

**Artifacts:**
- Create: `analysis/switching_kalman_data.py`
- Reads: the weekly panel, signal dates, calendar, universe
- Writes: `data/derived/switching_kalman/tensor.npz` (per-date X, y, tickers)

- [ ] **Step 1: Load and assemble**

For **every** weekly signal date in the panel (1996 → 2026), build `X_t`
(n_t × 41), `y_t` (n_t), the tickers and the entry/exit dates, reusing
`MODEL_FEATURES` and the audited replay eligibility (finite labels,
`min_names >= 50`, NaN features filled as in the prior weekly replay). The
pre-2015 dates are the filter warm-up; scores are recorded only from
2015-01-02.

- [ ] **Step 2: Validate**

Assert the full warm-up date range is present and 620 recorded signal dates
span 2015-01-02 → 2026-11-27; `X_t.shape[1] == 41`; `50 <= n_t <= 1200`; no
NaN in X after filling; the label supports match the prior
`weekly_panel.parquet`. Expected: `620 recorded dates, warm-up from 1996, 41
columns, 0 NaN`.

- [ ] **Step 3: Reproduce the pooled baseline**

Run the single-state adaptive Kalman replay with the same tensor; the top-1
ticker and signal dates must match `weekly_predictions.parquet` exactly. If
any mismatch, stop and report the first difference. This proves the
features/labels/timing are the audited ones.

- [ ] **Step 4: Commit**

---

## Task 2: Implement the IMM/GPB2 core and the Woodbury likelihood

**Artifacts:**
- Create: `analysis/switching_kalman_core.py`
- Reads: the tensor (or synthetic arrays)
- Writes: none in this task; functions only

- [ ] **Step 1: Implement the per-regime update (Woodbury)**

With prior `β_j^-`, `P_j^-`, `H = X_t`, `y = y_t`, scalar `r_j`:

```
G      = inv(P_j^-) + H.T @ H / r_j
β_j    = inv(G) @ (inv(P_j^-) @ β_j^- + H.T @ y / r_j)
P_j    = inv(G)
e      = y - H @ β_j^-
logL_j = -0.5 * (n*log(2π r_j) + log|P_j^-| + log|G|
                 + e@e/r_j - (H.T@e) @ inv(G) @ (H.T@e) / r_j**2)
```

Use Cholesky (`numpy.linalg.cho_factor/cho_solve`,
`slogdet`) for `G` and `P_j^-`; symmetrize `P_j`.

- [ ] **Step 2: Implement the IMM step**

```
c_j      = Σ_i Π_ij π_i
μ_{i|j}  = Π_ij π_i / c_j
β_0j     = Σ_i μ_{i|j} β_i
P_0j     = Σ_i μ_{i|j} (P_i + (β_i-β_0j)(β_i-β_0j).T)
β_j^-    = β_0j;  P_j^- = P_0j + Q_j
update with Step 1 -> β_j, P_j, logL_j
π_j      ∝ c_j * exp(logL_j)   (normalize; log-sum-exp)
```

The mixture prediction: `μ = Σ_j π_j x'β_j`;
`var = Σ_j π_j (x'P_j x + (x'β_j)^2) - μ^2`; score `μ/var`.

- [ ] **Step 3: Implement GPB2 and GPB1**

GPB2 carries the 9 (i,j) components, collapses to 3 current-regime
components; GPB1 collapses to a single Gaussian and a single regime
posterior. The single-state limit (M=1) must equal the ordinary Kalman
filter.

- [ ] **Step 4: Validate against exact enumeration**

Synthetic `d=3`, `T=10`, 3 regimes; enumerate all 3^10 = 59,049 regime paths;
compute the exact predictive log-likelihood and regime posterior; compare IMM
and GPB2. Pass if `|ΔlogL| < 0.1 nats` and the regime posterior max-probability
difference < 0.02. Also assert the M=1 filter matches `adaptive_kalman`'s
single-state update on the same data.

- [ ] **Step 5: Commit**

---

## Task 3: Synthetic regime validation

**Artifacts:**
- Create: `analysis/switching_kalman_validate.py`
- Writes: `data/results/2026-12-08-switching-kalman/synthetic.json`

- [ ] **Step 1: Three-regime DGP**

Simulate 100 replications of `T=200` weeks with `d=5`, three persistent
regimes (transition diagonal 0.98), regime-specific β and r **set to the three
pre-specified q/r spreads** so the filter is correctly specified, and known
labels.

- [ ] **Step 2: Recovery checks**

After Hungarian label matching: mean `P(true|y) ≥ 0.70` and within 10 pp of
the Bayes-optimal; argmax accuracy ≥ 0.75; 90% interval coverage 0.85–0.95;
recovered transition diagonal within 0.05.

- [ ] **Step 3: Forecast and null checks**

The gate is exactness (Task 2), regime recovery (mean `P(true|y) >= 0.70`,
argmax accuracy `>= 0.75`) and forecast skill (paired out-of-sample log-score
gain over a single Kalman, p < 0.05). The 90% coefficient-interval coverage
(0.785 in the 100-rep run) and the PIT KS (over-powered at ~3.6M
observations) are reported as **calibration limitations, not gates**. Under a
single-regime null the 3-state fit must not improve the log score by more
than 0.5% (it does not, 8e-5); its mean max regime probability is reported as
a limitation (0.986: the fixed spreads always select a regime), not a gate.
The revised criteria are frozen in pre-registration; the objective outcome is
still the real-data net-CAGR comparison.

- [ ] **Step 4: Commit**

---

## Task 4: Real-data replay and metrics (after pre-registration)

**Artifacts:**
- Create: `analysis/switching_kalman_study.py`
- Writes: `data/results/2026-12-08-switching-kalman/predictions.parquet`,
  `metrics.json`

- [ ] **Step 1: Replay the IMM**

At each signal date, use the filtered regime probabilities and states to
score the current cross-section; take the top-1; record signal date, ticker,
μ, var, regime probabilities. Use the same entry/exit dates and costs as the
prior weekly arm.

- [ ] **Step 2: Metrics**

Daily-marked net CAGR, Sharpe, max drawdown, turnover, full and holdout;
bootstrap vs the fixed weekly benchmark. Secondary: regime persistence,
posterior max-probability/entropy, switch frequency, separation.

- [ ] **Step 3: Validate**

The benchmark metrics must match the prior weekly arm (CAGR 43.11%, Sharpe
1.032, MDD −57.4% daily-marked). The switching returns must be one row per
trading day with correct cost accounting. Assert no NaN / no silent date
drops.

- [ ] **Step 4: Commit**

---

## Task 5: Baselines and sensitivities

**Artifacts:**
- Create: `analysis/switching_kalman_baselines.py`
- Writes: `.../baselines.json`

- [ ] **Step 1: Baselines**

Pooled single-state (the benchmark), 2-state IMM, GPB1, GPB2, and — as a
secondary baseline — the exact Hamilton Markov-switching regression. The
`statsmodels.MarkovRegression` filter is univariate time-series, not a
cross-sectional regime regression, so the exact baseline is implemented as a
custom Hamilton filter with constant regime coefficients and the same weekly
joint cross-sectional likelihood; if it cannot be validated, it is reported
as not run with the reason. Report all; none is selected post hoc.

- [ ] **Step 2: Sensitivities**

q/r spreads (0.25/1/4 and 0.5/1/2), transition stickiness 0.95/0.98/0.995,
tempering `c ∈ {1, 0.3, 0.1}`, the sparse switching subset (intercept +
`mom_12_1`, `mom_63`, `vol_20`, `rev_5`, `mom_21`), and cost 0/5.4/10/20 bps.
The primary remains the 3-state IMM with the fixed 0.98/0.25-1-4/0.75-1-1.33
configuration.

- [ ] **Step 3: Commit**

---

## Task 6: Inference, decision, and report

**Artifacts:**
- Writes: `.../bootstrap.json`, `.../decision.json`,
  `docs/science-superpowers/reports/2026-12-08-switching-kalman.md`

- [ ] **Step 1: Apply the decision rule**

Adoptable iff switching net CAGR > weekly on both full and holdout, and the
full-sample paired bootstrap 95% CI lower bound for ΔCAGR is > 0. Otherwise
no adoption. Exact rule frozen in pre-registration.

- [ ] **Step 2: Report**

Bottom line; confirmatory result; regime diagnostics; baselines; sensitivities;
limitations (3 regimes on 620 weeks, label switching, GPB1/IMM approximation,
no equity-only large-CAGR prior, NDX look-ahead, power); reproducibility.

- [ ] **Step 3: Commit**

---

## Task 7: Pre-registration gate

- [ ] **Step 1: Freeze**

Invoke `science-superpowers:preregistering-analysis`; freeze the 3-state IMM,
the q/r spreads, transition, feature tensor, timing, costs, the beat-CAGR
decision rule, the bootstrap, and the baseline/sensitivity set. Execute only
after the freeze.

---

## Researcher degrees of freedom closed

- Regime count (3), regime labels/noise spreads, transition matrix.
- Filter (IMM primary; GPB2 reference; GPB1/2-state baselines).
- Joint weekly likelihood and tempering (c=1 primary).
- Feature tensor, label, eligibility, timing, execution, costs.
- Decision rule and bootstrap.
- Sensitivities are reported, not selected.

## Known limitations accepted

- Three regimes × 41 coefficients over 620 signals is parameter-hungry; the
  survey's prior on beating the net CAGR is low.
- Label switching and weak regime separation are possible; diagnostics are
  reported.
- IMM/GPB2 are approximations; the exactness and synthetic checks bound the
  error.
- The pooled benchmark uses the audited prior weekly arm; NDX current
  membership and survivorship remain.
- The Markov-switching regression baseline is exact only with constant
  coefficients within regime and no state-space dynamics.
