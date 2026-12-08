# Small EKF-trained network for the weekly top-1: analysis plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with
> `science-superpowers:preregistering-analysis` BEFORE execution. Then use
> `science-superpowers:subagent-driven-analysis` (recommended) or
> `science-superpowers:executing-analysis` to run it step-by-step. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Question:** Does a small MLP (40 → 8 tanh → 1, 337 weights) trained by an
extended Kalman filter (weights as a random-walk state, weekly cross-section
as the observation, self-tuned q/r) beat the fixed weekly Kalman top-1 on net
CAGR at 5.4 bps, on both the full sample and the holdout?

**Design:** Observational, longitudinal; the EKF network and the fixed weekly
Kalman benchmark use the same features, target, universe, timing, execution
and costs. The only change is the nonlinear EKF-trained model.

**Data:** `weekly_panel.parquet` (40 features + `fwd5`),
`weekly_signal_dates.parquet`, `calendar.parquet`, `adj_open.parquet`,
`weekly_returns.parquet`, `weekly_predictions.parquet`, the union universe.
Period 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.

**Primary analysis:** the 40→8 tanh→1 EKF network, scored by `mu/sigma^2`
from the EKF predictive moments; the weekly top-1; net daily-marked CAGR
versus the fixed weekly Kalman top-1.

**Decision rule:** adoptable only if the EKF network beats the fixed weekly
benchmark on net CAGR on **both** the full sample and the holdout, and the
full-sample paired stationary-bootstrap 95% CI lower bound is > 0. Otherwise
no adoption.

---

## 0. Fixed conventions

- **Features:** the 40 `MODEL_FEATURES` (30 price/volume + 10 sector dummies,
  already cross-sectionally ranked); `X = the 40` (the network has biases; no
  separate intercept column); the target `fwd5` clipped to the 1%/99%
  cross-sectional quantiles per applied label; `min_names = 50`.
- **Network:** `h = tanh(X W1' + b1)` (8 units); `yhat = h w2 + b2`;
  `W1` 8×40, `b1` 8, `w2` 8, `b2` 1; **337 weights**.
- **Initialization:** `W1 ~ N(0, 1/40)`, `b1 = 0`, `w2 ~ N(0, 1/8)`, `b2 = 0`;
  the seed `20261208`. `P0 = 10` on the weights.
- **EKF:** state θ (337); random walk; each week the cross-section (n ≈ 330)
  is the observation. The Jacobian `J = ∂yhat/∂θ` (n×337), analytic:
  `∂/∂w2 = h`, `∂/∂b2 = 1`, `∂/∂W1[k,j] = w2[k](1-h_k^2)X[:,j]`,
  `∂/∂b1[k] = w2[k](1-h_k^2)`.
  Prior `θ^- = θ`, `P^- = P + q I`; `S = J P^- J' + r I`;
  `K = P^- J' S^{-1}`; `θ = θ^- + K(y - yhat)`;
  `P = (I - K J) P^- (I - K J)' + K r K'` (Joseph form; symmetrized).
- **Self-tuned q/r (audited):** `r_est = mean(e^2) - mean(diag(J P^- J'))`;
  `q_est = mean(Δθ^2) - mean(diag(P^- - P_post))`;
  `ALPHA = 0.05`; the same `Q_MIN/MAX`, `R_MIN/MAX` as `adaptive_kalman`.
- **Score:** `mu = yhat`; `var = diag(J P^- J') + r`; `mu/var`; top-1.
- **Timing/execution:** the audited open-time replay; entry next open; exit
  `pos+6`; 5.4 bps per side; daily-marked; 252 annualization.
- **Benchmark:** the fixed weekly Kalman top-1.
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
  `20261208`; HAC `L=10`.

---

## Task 1: Data and feature tensor

**Artifacts:**
- Create: `analysis/ekf_network_data.py`
- Reads: the weekly panel, signal dates, calendar
- Writes: `data/derived/ekf_network/tensor.pkl`

- [ ] **Step 1: Build**

The 40 features; the `fwd5`; the per-date cross-sections; the audited
eligibility (finite labels, ≥50 names, features fillna 0.5); the label clip
1%/99% at each applied label. The network has no separate intercept.

- [ ] **Step 2: Validate**

Assert 620 recorded dates, 40 columns, finite X/y after the fills and clip;
the first signal 1996. Expected: `620 recorded, 40 columns, 0 NaN`.

- [ ] **Step 3: Commit**

---

## Task 2: EKF core and implementation validation

**Artifacts:**
- Create: `analysis/ekf_network_core.py`
- Reads: the tensor or synthetic arrays

- [ ] **Step 1: Forward/Jacobian**

The `forward(theta, X)` and `jacobian(theta, X)` (analytic); the Jacobian vs
the central finite differences (max relative error < 1e-6).

- [ ] **Step 2: EKF update**

The prior/predict/update; the q/r self-tuning; the score. Validate the
**linear network** (no hidden layer, 41 weights): the EKF update must match
the audited `adaptive_kalman.update_week` on the same synthetic data
(|Δθ|, |ΔP|, |Δq|, |Δr| < 1e-8); this proves the EKF machinery reduces to
the Kalman/RLS.

- [ ] **Step 3: Synthetic nonlinear recovery**

A synthetic cross-section with a known nonlinear mapping (e.g.
`y = a*tanh(b'x) + c`) and a 40→8 network; the EKF recovers the ranking
(Spearman ≥ 0.9) and the top-1 match after warm-up.
Also check the innovations (lag-1 autocorrelation |ρ| < 0.1; NIS inside the
95% band) on the synthetic.

- [ ] **Step 4: Commit**

---

## Task 3: Real-data replay and metrics (after pre-registration)

- [ ] **Step 1: Replay**

The audited timing; the EKF update with the prior labels; the score at the
signal date; the top-1; the records; the 620 weeks.

- [ ] **Step 2: Metrics**

Net CAGR, Sharpe, max drawdown, turnover; the rank IC (cross-sectional
Spearman of the score and `fwd`); the top-k (3/5/10) equal-weight; full and
holdout; the paired bootstrap; the MDE.

- [ ] **Step 3: Validate**

The benchmark metrics match the prior weekly Kalman (43.11%, 1.032, −57.4%);
the EKF arm one row per trading day; costs correct.

- [ ] **Step 4: Commit**

---

## Task 4: Sensitivities

- [ ] **Step 1: Widths and linear baseline**

The 4/16-unit widths; the linear network (the EKF-Kalman); the init seed
(20261208/20261209/20261210); the fixed-r/tuned-q variant (exploratory, the survey's
recommendation); the costs 0/10/20 bps.

- [ ] **Step 2: Factor-R diagnostic**

The scalar-R assumption versus a market-factor residual diagnostic; report,
not a model change.

- [ ] **Step 3: Commit**

---

## Task 5: Pre-registration gate and report

- [ ] **Step 1: Freeze**

Invoke `science-superpowers:preregistering-analysis`; freeze the 40→8→1
network, the 337 weights, the init/P0, the self-tuned q/r, the score, timing,
costs, benchmark, decision rule, bootstrap, and sensitivity set. Execute only
after the freeze.

- [ ] **Step 2: Report**

Bottom line, confirmatory result, rank IC, top-k, the EKF q/r path, the
innovations/NIS, the sensitivities, the winner's curse, the power,
reproducibility, decision.

---

## Researcher degrees of freedom closed

- The 40 features; the 40→8→1 network; the 337 weights; the init/P0/seed.
- The analytic Jacobian; the EKF update; the self-tuned q/r.
- The score `mu/var`; the top-1; the timing; the costs; the benchmark.
- The decision rule and bootstrap; the sensitivity set.
- No feature/target changes; no deeper nets in the primary; no regime; no
  ETF universe.

## Known limitations accepted

- The EKF's local linearization; possible divergence (the q/r self-tuning is
  the audited stabilizer).
- The scalar R treats ~330 names as independent; a market factor means the
  effective common-direction information is O(1) per week; the P and mu/var
  may be distorted.
- 337 weights on 620 weeks; the effective sample is smaller than 620; the
  seed/init variance can rival model differences.
- The top-1 winner's curse; rank IC and top-k are reported.
- The power: a 10 pp CAGR gain is ~0.13%/week, under one standard error of
  the 620-week difference; the CI is the guard.
- NDX current membership and survivorship remain; low power.
