# Online Adam network for the weekly top-1: analysis plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with
> `science-superpowers:preregistering-analysis` BEFORE execution. Then use
> `science-superpowers:subagent-driven-analysis` (recommended) or
> `science-superpowers:executing-analysis` to run it step-by-step. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Question:** Does a heteroscedastic MLP (40 → 8 tanh → 2: mu, log sigma^2)
trained with online weekly Adam (1 pass, learning rate 1e-3) beat the fixed
weekly Kalman top-1 on net CAGR at 5.4 bps, full and holdout, with the drift
diagnostics?

**Design:** Observational, longitudinal; the online-Adam arm and the fixed
weekly Kalman benchmark use the same features, target, universe, timing,
execution and costs. The only change is the online gradient-trained network.

**Data:** the weekly panel (40 features + `fwd5`), the signal dates/calendar,
`adj_open.parquet`, `weekly_returns.parquet`, `weekly_predictions.parquet`,
the union universe. Period 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
2026-11-27.

**Primary analysis:** the 40→8→2 network, online weekly Adam, Gaussian NLL,
score `mu/sigma^2`, top-1; net daily-marked CAGR versus the fixed weekly
Kalman.

**Decision rule:** adoptable only if the online-Adam arm beats the fixed
weekly benchmark on net CAGR on **both** the full sample and the holdout, and
the full-sample paired stationary-bootstrap 95% CI lower bound is > 0.
Otherwise no adoption.

---

## 0. Fixed conventions

- **Features/target:** the 40 `MODEL_FEATURES` (ranked); `fwd5` clipped to the
  cross-sectional 1%/99% per applied label; `min_names = 50`; no separate
  intercept (the network biases).
- **Network:** `h = tanh(X W1' + b1)` (8); outputs `mu = h w_mu + b_mu`,
  `logvar = h w_lv + b_lv`; `sigma^2 = exp(clip(logvar, log 1e-6, log 0.25))`.
  Weights: W1 8×40, b1 8, W_mu 8, W_lv 8, b_mu, b_lv = 346.
- **Init:** `W1 ~ N(0, 1/40)`, `W2 ~ N(0, 1/8)`, the biases 0; the seed
  `20261208`.
- **Loss:** the Gaussian NLL `0.5*[log sigma^2 + (y-mu)^2/sigma^2]`, mean over
  the cross-section.
- **Training (primary):** online weekly Adam, **1 pass** on the prior
  labels' cross-section (the audited open-time timing; no look-ahead), the
  full cross-section, learning rate **1e-3**, Adam beta1 0.9, beta2 0.999,
  eps 1e-8; the moment state persists across weeks; the warm-up from 1996.
- **Score:** `mu/sigma^2` per name; the top-1; the audited weekly execution
  and 5.4 bps per side.
- **Benchmark:** the fixed weekly Kalman top-1.
- **Period:** 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
  `20261208`; HAC `L=10`.

---

## Task 1: Data and tensor

**Artifacts:**
- Create: `analysis/online_adam_data.py`
- Reads: the weekly panel, signal dates, calendar
- Writes: `data/derived/online_adam/tensor.pkl`

- [ ] **Step 1: Build**

The 40 features; `fwd5`; per-date cross-sections; the audited eligibility;
the 1%/99% label clip at each applied label.

- [ ] **Step 2: Validate**

620 recorded dates; 40 columns; finite X/y. Expected: `620 recorded, 40
columns, 0 NaN`.

- [ ] **Step 3: Commit**

---

## Task 2: Network/Adam core and implementation validation

**Artifacts:**
- Create: `analysis/online_adam_core.py`
- Reads: synthetic arrays or the tensor

- [ ] **Step 1: Forward/backward**

The 40→8→2 forward; the NLL; the analytic gradients; **the gradient check vs
central finite differences** (max relative error < 1e-5) on a small random
batch.

- [ ] **Step 2: Adam**

The Adam update (the moments; the bias correction); a quadratic synthetic
objective must decrease monotonically over 200 steps; the state
persistence/reset is explicit.

- [ ] **Step 3: Synthetic nonlinear recovery**

A synthetic cross-section with a known nonlinear mean and conditional
variance; the online updates recover the ranking (Spearman ≥ 0.9) and the
sub-1 NIS (~1) after warm-up.

- [ ] **Step 4: Commit**

---

## Task 3: Real-data replay and metrics (after pre-registration)

- [ ] **Step 1: Replay**

The audited timing; the weekly Adam update on the prior labels; the score at
the signal date; the top-1; the records; the 620 weeks; the Adam state
persists.

- [ ] **Step 2: Metrics**

Net CAGR/Sharpe/MDD/turnover; the 52-week rolling rank IC; the NIS (the
prequential, holdout); the top-k (3/5/10); full and holdout; the paired
bootstrap; the MDE.

- [ ] **Step 3: Validate**

The benchmark metrics match the prior weekly Kalman (43.11%, 1.032, −57.4%);
the arm one row per trading day; costs correct; the score decomposition
(μ, 1/σ², μ/σ, μ/σ²) computed.

- [ ] **Step 4: Commit**

---

## Task 4: Diagnostics and ablations

- [ ] **Step 1: Score decomposition and risk-neutral alphas**

Rank by μ, 1/σ², μ/σ, μ/σ²; the top-1 metrics for each; the
volatility/BAB-neutral alphas (regress the weekly arm returns on the low-vol
and BAB factor proxies; the exploratory).

- [ ] **Step 2: Adaptation ablations**

The Adam state reset weekly; the time-shuffle placebo (the labels shuffled
across dates; the gain must disappear); the LR grid 1e-4/1e-3/1e-2; the
passes 1/3/5; the width 4/16; the seeds; the costs; the drop-top-k.

- [ ] **Step 3: Baselines**

The current Kalman; the rolling/expanding retrain (the same network; the
windows 52/104; the batch); the tuned TVP-Kalman (the current family).

- [ ] **Step 4: Commit**

---

## Task 5: Pre-registration gate and report

- [ ] **Step 1: Freeze**

Invoke `science-superpowers:preregistering-analysis`; freeze the 40→8→2
network, the init, the online Adam (LR 1e-3, 1 pass, the state persistence),
the NLL, the score, timing, costs, benchmark, decision rule, bootstrap, and
diagnostics. Execute only after the freeze.

- [ ] **Step 2: Report**

Bottom line, confirmatory result, the score decomposition, the state-reset/
placebo/LR ablations, the rank IC/NIS, the power (5-10 pp ~one SE), the
winner's curse, reproducibility, decision.

---

## Researcher degrees of freedom closed

- The 40 features; the 40→8→2 network; the init/P0/seed; the NLL; the
  variance clip.
- The online Adam: LR 1e-3, 1 pass, the full cross-section, the moment state,
  the warm-up.
- The score μ/σ²; the timing; the costs; the benchmark.
- The decision rule and bootstrap; the diagnostics/ablation set.
- No EKF; no regime; no feature/target/ETF changes.

## Known limitations accepted

- The online learner's LR/state sensitivity; the heteroscedastic head's
  instability; the variance more predictable than the mean, so a win may be a
  low-vol/BAB tilt (the decomposition is reported).
- The fixed weekly Kalman is already adaptive; the comparison is gradient
  nonlinear adaptation vs recursive Bayesian.
- The 5-10 pp CAGR beat is ~one SE over 620 weeks; the holdout and CI are the
  guard; the t > 3 is reported.
- Nonlinear overfitting; the top-1 winner's curse.
- NDX current membership and survivorship remain; low power.
