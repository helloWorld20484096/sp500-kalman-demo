# 3-state switching Kalman filter on the weekly cross-sectional model

**Research question:** Does a 3-state latent-regime switching Kalman filter on
the pooled weekly cross-sectional model — regime-specific coefficient vectors
and process/observation noise, causal GPB1/IMM filtering — beat the fixed
weekly top-1 on net CAGR at 5.4 bps per side, on both the full sample and the
holdout?

**Background / motivation:** The fixed weekly top-1 is the only arm with a
proven edge (net CAGR 43.1%, Sharpe 1.032, MDD −57.4%). Simpler levers failed:
sector pooling, daily frequency, overnight/intraday, and stop-losses. The
switching Kalman is the untested model-class change: the coefficient dynamics
and noise may differ across latent regimes instead of following one pooled
process. The in-house S&P 500 HMM regime-timing study was negative, but it
timed *exposure*; this model switches the *cross-sectional coefficients*, a
different mechanism.

**Hypotheses:**

- **H0:** the switching arm's net top-1 CAGR minus the fixed weekly
  benchmark's is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0, because
  regime-specific coefficient dynamics capture changing cross-sectional
  relationships and improve the top-1.
- **Secondary:** net Sharpe, max drawdown, regime persistence, turnover.

**Population & unit of analysis:**

- **Unit:** one weekly top-1 position, selected by the switching model's
  regime-weighted score; weekly rebalance.
- **Universe:** S&P 500 PIT + Nasdaq-100 current membership (NDX is a
  look-ahead upper bound), the same union panel as the prior weekly study.
- **Period:** weekly entries 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.
- **Signal:** the 40 features (30 price/volume + 10 sector dummies) and the
  weekly label/horizon are unchanged.

**Key variables (operationalized):**

- **Model:** three regimes, each with its own 41-dimensional coefficient
  vector (intercept + 40 features) and its own process/observation noise.
  Regimes are labeled by noise/adaptation speed (low, mid, high) to break
  symmetry; the filter infers the regime online from the cross-sectional
  likelihood.
- **Transition:** sticky 3×3 Markov chain; causal filtering only, no
  smoothing, no look-ahead.
- **Inference:** GPB1/IMM filter bank — one Kalman filter per regime, mixed
  at each step by the regime transition, updated on the weekly cross-section;
  the regime posterior comes from the cross-sectional likelihood. Exact
  inference over the regime history is infeasible; GPB1 is an approximation
  and is validated on synthetic data with known regimes.
- **Prediction:** regime-probability-weighted μ and variance for each name;
  score μ/σ²; top-1; weekly entry/exit and 5.4 bps per side exactly as the
  fixed weekly arm.
- **Outcome (primary):** net CAGR at 5.4 bps per side; the benchmark is the
  fixed weekly top-1 from the audited prior study. Sharpe and max drawdown are
  secondary.
- **Covariates / controls:** identical universe, features, labels, period,
  execution and costs; the only change is the model's regime structure.
- **Pre-specified sensitivities (reported, not decision-driving):** transition
  stickiness; regime-noise spreads; a 2-regime variant; the GPB1 vs GPB2/IMM
  approximation; cost levels.

**What counts as an answer:** The switching arm is adoptable only if it beats
the fixed weekly benchmark on net CAGR on **both** the full sample and the
holdout, with the full-sample paired stationary-bootstrap 95% CI lower bound
> 0. A risk improvement alone does not satisfy this bar. Exact rules are
frozen in pre-registration.

**Scope & exclusions:**

- Out of scope: changing features, universe, costs, or the weekly rebalance;
  regime timing of exposure; daily re-ranking; shorting; sector parameters;
  the execution bridge.
- Risks: three regimes on 620 weekly signals is parameter-hungry; label
  switching and weak regime identification; GPB1 is an approximation; the
  regimes may not add return (the prior HMM timing and every recent lever were
  negative); compute is roughly 3× the single filter.

**Open questions for prior-work survey:** switching Kalman/IMM evidence in
finance; regime-switching cross-sectional momentum; the number of regimes and
identifiability; GPB1 vs IMM vs particle approximations; prior effect sizes.
