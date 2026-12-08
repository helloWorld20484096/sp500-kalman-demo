# Online Adam network for the weekly cross-sectional top-1

**Research question:** Does a heteroscedastic MLP (40 inputs → 8 tanh → 2
outputs: mu and log sigma^2) trained with online weekly Adam (1–5 passes, a
pre-specified learning rate) beat the fixed weekly Kalman top-1 on net CAGR at
5.4 bps per side, on both the full sample and the holdout, with drift
diagnostics reported?

**Background / motivation:** The full EKF was too slow (a dense 337×337
covariance every week), and the M=100 ensemble Kalman approximation collapsed
(score rank correlation 0.79, top-1 match 30%, covariance trace 7.7% of the
full EKF). Online SGD/Adam is the efficient trainer: the same 40→8 network, a
point update per week, a learning rate that controls drift-tracking speed, and
a heteroscedastic head that supplies the per-name variance for the `mu/sigma^2`
score. The benchmark is strong (net CAGR 43.1%, Sharpe 1.032); the prior on a
net-CAGR beat is low, and the top-1 is a winner's curse.

**Hypotheses:**

- **H0:** the online Adam network's net top-1 CAGR minus the fixed weekly
  Kalman's is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0 on both the full
  sample and the holdout, because the online nonlinear learner tracks the
  drift and captures interactions the linear filter cannot.
- **Secondary:** net Sharpe, max drawdown, turnover, the 52-week rolling rank
  IC, the NIS.

**Population & unit of analysis:**

- **Unit:** one weekly top-1 position selected by the network's `mu/sigma^2`;
  weekly rebalance.
- **Universe:** the union S&P 500 PIT + Nasdaq-100 current membership panel
  (NDX is a look-ahead upper bound).
- **Period:** weekly entries 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.

**Key variables (operationalized):**

- **Network:** the 40 `MODEL_FEATURES` (30 price/volume + 10 sector dummies,
  already cross-sectionally ranked) → 8 tanh → 2 linear outputs (mu, log
  sigma^2); about 346 weights; small random init with the seed `20261208`; the
  variance exponent clipped for stability.
- **Loss:** the Gaussian negative log-likelihood
  `0.5 * [log sigma^2 + (y - mu)^2 / sigma^2]`.
- **Training:** online weekly Adam, 1–5 passes per week on the prior labels'
  cross-section (the audited open-time timing; no look-ahead); the Adam
  moment state persists across weeks; the warm-up from 1996; a pre-specified
  learning rate (sensitivity 1e-4/1e-3/1e-2); mini-batches or the full
  cross-section.
- **Score:** `mu/sigma^2` per name; top-1; the same weekly execution and 5.4
  bps per side.
- **Outcome (primary):** net CAGR at 5.4 bps; the benchmark is the fixed
  weekly Kalman top-1. Sharpe and max drawdown are secondary.
- **Covariates / controls:** identical features, target, universe, timing,
  execution and costs; the only change is the online Adam-trained network.
- **Drift diagnostics:** the 52-week rolling rank IC; the NIS of the
  standardized residuals; the learning-rate/epoch effect.
- **Pre-specified sensitivities (reported, not decision-driving):** the
  learning rate, the pass count, the width (4/16), the init seed, the costs
  0/10/20 bps, and a common-variance/mu-only variant.

**What counts as an answer:** The online Adam network is adoptable only if it
beats the fixed weekly benchmark on net CAGR on **both** the full sample and
the holdout, with the full-sample paired stationary-bootstrap 95% CI lower
bound > 0. Risk improvements alone do not satisfy this bar. Exact rules are
frozen in pre-registration.

**Scope & exclusions:**

- Out of scope: the EKF/full-covariance training; regime switching;
  feature/target changes; the ETF universe; deep networks in the primary.
- Risks: the online learner's instability and learning-rate sensitivity; the
  heteroscedastic variance head's instability; the drift's timing; nonlinear
  overfitting on 620 weeks; the top-1 winner's curse; NDX current membership;
  low power.

**Open questions for prior-work survey:** online/continual SGD/Adam for
concept drift in finance; the heteroscedastic Gaussian NLL in return
prediction; cross-sectional ML evidence (Gu–Kelly–Xiu); the Kalman/EKF versus
gradient training; drift diagnostics; prior effect sizes.
