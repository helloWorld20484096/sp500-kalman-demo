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

## Prior-work survey (2026-12-08)

**Bottom line.** The design is testable and has a fair prior, but the direct
evidence for "online Adam beats adaptive filters in the equity cross-section"
is thin, and a 43% net-CAGR bar is a high-variance target. The main risk is
that an apparent win comes from volatility tilting, recency-weighted
momentum, trading costs, or noise rather than drift tracking.

**Online learning and drift.** Gama et al. (2014) survey the field: adaptation
helps when the input-target relation changes, no method dominates, and most
evidence is non-financial. ADWIN (Bifet & Gavalda 2007), Page-Hinkley
(Page 1954), and DDM (Gama et al. 2004) provide drift detectors as monitors.
Continual learning documents catastrophic forgetting and the
stability-plasticity trade-off; finance evidence is mostly fraud detection and
price forecasting. The closest finance result is Wong, Chan, Azizi & Xu
(2022): online early stopping on the Gu-Kelly-Xiu monthly US cross-section
raised mean rank IC to 4.69% vs 2.44% for expanding-window retraining [S];
monthly, single-market, rank-IC only, no Adam or Kalman comparison.

**Cross-sectional ML and costs.** Gu, Kelly & Xiu (2020) report best monthly
out-of-sample R^2 ~0.40% and a value-weighted neural long-short Sharpe ~1.35
gross (equal-weighted 2.45) with high turnover [S]. Avramov, Cheng & Metzker
(2023) show profits concentrate in hard-to-arbitrage stocks and attenuate with
costs [S]. Welch & Goyal (2008), Campbell & Thompson (2008), and Goyal, Welch &
Zafirov (2024) find most predictors fail out of sample; Harvey, Liu & Zhu
(2016) require t > 3; Kozak, Nagel & Santosh (2020) and Gu, Kelly & Xiu (2021)
show shrinkage/latent factors are needed for many characteristics.

**Heteroscedastic NLL and the score.** Nix & Weigend (1994) is the canonical
method: a network outputs conditional mean and variance and trains on the
Gaussian negative log-likelihood. Yang et al. (2025) apply it to Chinese CSI
stock ranking and report improved top-20 portfolios [S]; one recent paper,
non-US, not an asset-pricing out-of-sample test. Variance is far more
predictable than the mean, so a mu/sigma^2 ranking can win by tilting toward
low-volatility/BAB stocks (Ang, Hodrick, Xing & Zhang 2006; Frazzini &
Pedersen 2014; Moreira & Muir 2017). The score must be decomposed: mu alone,
1/sigma^2, mu/sigma, mu/sigma^2, and volatility/BAB-neutral alphas.

**Kalman/adaptive filters vs gradient training.** No clean head-to-head
exists. Dangl & Halling (2012) show time-varying-coefficient (Kalman/Bayesian)
predictive regressions dominate constant-coefficient models out of sample,
with 1.8-5.8%/yr utility gains for S&P 500 timing [S]. The fixed weekly Kalman
is already an adaptive filter if re-estimated weekly, so the experiment is
gradient-trained nonlinear adaptation versus recursive Bayesian adaptation.
Gradient failure modes: constant-step tracking error scales with the learning
rate and drift (high LR chases noise, low LR lags); the persistent Adam state
has mismatched memories (beta1 ~0.9 is ~10 weeks, beta2 ~0.999 is years at
weekly frequency); repeated passes over one week overfit; forgetting risk.
Kalman failure modes: misspecified state variance, lag under abrupt breaks,
Gaussian/linearity assumptions.

**Diagnostics.** The 52-week rank IC null SE is ~1/sqrt(51) = 0.14; over 620
weeks the mean IC SE is ~0.004 if sd(IC)=0.10. NIS ~ chi-square(1), mean 1,
SE ~sqrt(2/620)=0.057, but only if computed prequentially on holdout
one-step-ahead predictions; in-sample NIS is mechanically calibrated. Evidence
of genuine drift tracking: holdout IC improvement stable across rolling
windows; NIS ~1 with stable calibration; the gain disappears when the Adam
state is reset weekly (adaptation) but survives a time-shuffle placebo (not
recency/momentum); the LR sensitivity is smooth, not one lucky value.

**Power.** 620 weeks = 11.9 years. Lo (2002): SE(annualized SR) ~
sqrt[(1+SR^2/2)/T] ~0.36/0.42/0.50 for SR 1.0/1.5/2.0. CAGR SE ~12-17 pp at
40-60% vol. A 5-10 pp CAGR beat or a 0.3-0.4 Sharpe difference is about one
SE; a plausible beat requires holdout confirmation, paired weekly-return
tests, cost/capacity survival, drop-top-k robustness, and a deflated-Sharpe or
t > 3 hurdle.

**Design.** Add rolling/expanding retrain and tuned TVP-Kalman baselines; the
"fixed weekly Kalman" is already adaptive. Decompose the score (mu, 1/sigma^2,
mu/sigma, mu/sigma^2; volatility/BAB-neutral). Report turnover, costs,
capacity, concentration. Pre-register the LR, passes, and state persistence;
run the state-reset and LR-grid ablations; use block-bootstrap IC bands and
holdout NIS.

**Relation to prior work.** No in-house online Adam study exists; the current
weekly Kalman is the benchmark. The experiment is the gradient nonlinear
adaptation versus the recursive Bayesian adaptation, not "online vs static".

**Key citations.** Dangl & Halling (2012), *JFE* 106(1):157-181,
doi:10.1016/j.jfineco.2012.04.003. Wong, Chan, Azizi & Xu (2022), *ISAFM*
29(1):3-18, doi:10.1002/isaf.1507. Gama et al. (2014), *ACM CSUR* 46(4):44,
doi:10.1145/2523813. Bifet & Gavalda (2007), *SDM*:443-448,
doi:10.1137/1.9781611972771.42. Nix & Weigend (1994), *ICNN*:55-60,
doi:10.1109/ICNN.1994.374138. Yang et al. (2025), *Physica A* 664:130442,
doi:10.1016/j.physa.2025.130442. Ang, Hodrick, Xing & Zhang (2006), *JF*
61(1):259-299, doi:10.1111/j.1540-6261.2006.00836.x. Frazzini & Pedersen
(2014), *JFE* 111(1):1-25, doi:10.1016/j.jfineco.2013.10.005. Moreira & Muir
(2017), *JF* 72(4):1611-1644, doi:10.1111/jofi.12513. Lo (2002), *FAJ*
58(4):36-52, doi:10.2469/faj.v58.n4.2453. Bailey & Lopez de Prado (2014),
*JPM* 40(5):94-107, doi:10.3905/jpm.2014.40.5.094. Harvey, Liu & Zhu (2016),
*RFS* 29(1):5-68, doi:10.1093/rfs/hhv059. Bar-Shalom, Li & Kirubarajan
(2001), *Estimation with Applications to Tracking and Navigation*, Wiley.
Piche (2016), *IJACSP*, doi:10.1002/acs.2571. Gu, Kelly & Xiu (2020), *RFS*
33(5):2223-2273, doi:10.1093/rfs/hhaa009. Avramov, Cheng & Metzker (2023),
*Management Science* 69(5):2587-2619, doi:10.1287/mnsc.2022.4449.
