# Small EKF-trained neural network for the weekly cross-sectional top-1

**Research question:** Does a small MLP (40 inputs → 8 tanh units → 1 linear
output, about 329 weights) trained by an extended Kalman filter — the weights
as a random-walk state, the weekly cross-section as the observation,
self-tuned q/r — beat the fixed weekly Kalman top-1 on net CAGR at 5.4 bps per
side, on both the full sample and the holdout?

**Background / motivation:** The current model is a linear pooled Kalman
filter (41 coefficients) on the weekly cross-section. The EKF replaces the
linear map with a small nonlinear network and treats the weights as the state;
the weekly update is a recursive Gauss–Newton step with a covariance that
estimates the inverse curvature. The benchmark is strong (net CAGR 43.1%,
Sharpe 1.032); the risks are the EKF's local linearization, nonlinear
overfitting on 620 weekly cross-sections, and weight-initialization
sensitivity.

**Hypotheses:**

- **H0:** the EKF network's net top-1 CAGR minus the fixed weekly Kalman's is
  ≤ 0.
- **H1 (alternative, directional):** the difference is > 0 on both the full
  sample and the holdout, because the 8-unit nonlinearity captures
  interactions the linear filter cannot.
- **Secondary:** net Sharpe, max drawdown, turnover, the EKF q/r path.

**Population & unit of analysis:**

- **Unit:** one weekly top-1 position selected by the EKF network's
  `mu/sigma^2`; weekly rebalance.
- **Universe:** the union S&P 500 PIT + Nasdaq-100 current membership panel
  (NDX is a look-ahead upper bound).
- **Period:** weekly entries 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.

**Key variables (operationalized):**

- **Network:** the 40 `MODEL_FEATURES` (30 price/volume + 10 sector dummies,
  already cross-sectionally ranked) → 8 tanh hidden → 1 linear output; about
  329 weights. The weights are initialized small random with the fixed seed
  `20261208`; biases start at 0; the output is the predicted `fwd5`.
- **EKF:** the state θ is the weight vector with a random-walk prior. Each
  week the cross-section (n ≈ 330) is the observation; the Jacobian
  `J = ∂yhat/∂θ`; the predictive covariance `S = J P J' + r I`; the gain
  `K = P J' S^{-1}`; the θ/P update. The q/r are self-tuned with the audited
  innovation/covariance-matching scheme (`ALPHA = 0.05`, the same
  `Q_MIN/MAX`, `R_MIN/MAX`); `P0 = 10`.
- **Decision:** `mu` and the predictive variance `diag(J P J') + r` per
  stock; score `mu/sigma^2`; top-1; the audited open-time timing and 5.4 bps
  per side, the same target `fwd5` and weekly rebalance.
- **Outcome (primary):** net CAGR at 5.4 bps; the benchmark is the fixed
  weekly Kalman top-1. Sharpe and max drawdown are secondary.
- **Covariates / controls:** identical features, target, universe, timing,
  execution and costs; the only change is the nonlinear EKF-trained network.
- **Pre-specified sensitivities (reported, not decision-driving):** a linear
  network (no hidden layer; the EKF should reduce to the Kalman/RLS, an
  implementation check); 4- and 16-unit widths; the weight-init seed; costs
  0/10/20 bps.

**What counts as an answer:** The EKF network is adoptable only if it beats
the fixed weekly benchmark on net CAGR on **both** the full sample and the
holdout, with the full-sample paired stationary-bootstrap 95% CI lower bound
> 0. Risk improvements alone do not satisfy this bar. Exact rules are frozen
in pre-registration.

**Scope & exclusions:**

- Out of scope: deep networks, two-layer variants in the primary,
  feature/target changes, regime switching, deterministic-gradient training,
  the ETF universe.
- Risks: the EKF's local linearization and possible divergence; nonlinear
  overfitting (329 weights, 620 weeks); weight-init sensitivity; the q/r
  adaptation on nonlinear residuals; the winner's curse in top-1 selection;
  NDX current membership; low power.

**Open questions for prior-work survey:** EKF-trained neural networks in
finance and cross-sectional prediction; small-MLP asset-pricing evidence
(Gu–Kelly–Xiu and the nonlinear literature); EKF/UKF vs gradient training;
overfitting and weight-init sensitivity; prior effect sizes.
