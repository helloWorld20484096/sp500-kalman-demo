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

## Prior-work survey (2026-12-08)

**Bottom line.** The EKF is a legitimate second-order trainer for small
networks, but the evidence that it beats well-tuned gradient training
out-of-sample in noisy return panels is thin, dated, and mostly
non-financial. Asset-pricing ML says shallow nets add real but small
nonlinearity, and costs/economic restrictions erode much of it. The 337-weight
net on 620 weekly cross-sections (40x8 + 8 + 8 + 1 = 337; the framing's
"about 329" was an arithmetic slip) sits in a narrow corridor: small enough
for the full EKF, large relative to the effective sample. The binding risks
are the R specification, q/r overfitting, and the top-1 statistic, not
convergence. The user keeps the self-tuned q/r (the audited scheme); the
survey preferred fixed r / tuned q; this is documented.

**EKF training.** Singhal & Wu (1989) recast MLP training as nonlinear system
identification with the weights as the EKF state; convergence in a few
iterations versus thousands of backprop passes at higher per-iteration cost
[S]. Williams (1992) extends the EKF to recurrent nets at RTRL-like cost;
note the correction that Williams & Zipser (1989) is RTRL, not EKF.
Puskorius & Feldkamp (1994) and Haykin (2001) use decoupled EKF with
artificial process noise; covariance is O(n^2) and tuning is delicate. The
EKF's edge is per-update sample efficiency, not asymptotic superiority.
Julier & Uhlmann (1997) and Evensen (1994) give UKF/EnKF alternatives that
avoid linearization and covariance closure; EKF linearization can produce
unbounded error growth in strongly nonlinear models, and EnKF-trained RNNs can
beat EKF/gradient training on nonlinear system data [S]. At n=337, UKF/EnKF
are feasible but trade linearization bias for sampling noise. Wang & Huang
(2011) show R adaptation restores convergence while Q adaptation mainly
changes speed; artificial process noise is the classic stabilizer. Adapting
both q and r online on 620 weeks is an overfitting channel; the survey
recommended fixing r and tuning a bounded q. Hodnett & Hsieh (2012), the only
directly relevant cross-sectional EKF-NN study, found EKF beat backprop on
top-performer identification with significant long-top/short-bottom alpha
[S]; small sample, low-tier outlet, no net-of-cost analysis.

**Asset-pricing ML.** Gu, Kelly & Xiu (2020) find NN3 (32-16-8) wins on ~94
characteristics and ~30,000 US stocks (monthly out-of-sample R^2 ~0.40%,
long-short Sharpe ~1.35 versus 0.61 linear); performance peaks at three
layers and declines deeper [S]. A single 8-unit tanh layer is shallower than
GXK's NN3 and even narrower than NN1 (32), so interactions may underfit;
337 weights on 620 weeks may overfit. Leippold, Wang & Zhou (2022) report
China R^2 ~2.71% and Sharpe ~3.45 pre-cost / ~1.76 after [S]; Avramov, Cheng &
Metzker (2023) find US profits concentrate in hard-to-arbitrage stocks and
attenuate with costs [S]. The MLP edge is market- and cost-dependent; a 43%
net CAGR benchmark is already in the tail.

**Pitfalls.** EKF divergence is real; R adaptation restores convergence, Q
adaptation mainly changes speed. Scalar R treats ~330 names as independent;
with a market factor the effective common-direction information is O(1) per
week, not O(330), which collapses P and distorts mu/sigma^2. Seed/init
variance can rival model differences (Bouthillier et al. 2021). The maximum
of ~330 noisy scores is biased up by ~sqrt(2 ln 330) ~3.4 score-standard
deviations; a 337-parameter score is noisier than the 41-parameter score, so
the MLP can win in-sample via the winner's curse. Top-k and rank IC are the
recommended diagnostics. A 10 pp CAGR gain is ~0.13%/week, under one standard
error of the 620-week difference (~0.24-0.32%/week) unless streams are highly
correlated; t > 3 on a multi-year holdout is required. Published plausible
beats are +5-10 pp net with t > 3; a 20 pp+ beat needs US monthly R^2 > 1%,
which no published model achieves.

**Relation to prior work.** No in-house EKF-network study exists; the linear
weekly Kalman top-1 (43.1%) is the benchmark. The user keeps the 8-unit
primary and the self-tuned q/r; the linear network, widths (4/16), the init
seed, and the costs are sensitivities. Top-k and rank IC are diagnostics.

**Key citations.** Singhal & Wu (1989), *Advances in Neural Information
Processing Systems* 1. Williams (1992), *Neural Computation* (details via
survey). Williams & Zipser (1989), *Neural Computation* 1(2):270-280.
Puskorius & Feldkamp (1994), *IEEE Trans. Neural Networks* 5(2):279-297,
doi:10.1109/72.279191. Haykin (2001), *Kalman Filtering and Neural Networks*,
Wiley. Wang & Huang (2011), *IEEE Trans. Neural Networks* 22(4):588-600,
doi:10.1109/TNN.2011.2109737. Evensen (1994), *J. Geophys. Res. Oceans*
99(C5):10143-10162, doi:10.1029/94JC00572. Julier & Uhlmann (1997), *Proc.
SPIE* 3068:182-193, doi:10.1117/12.280797. Hodnett & Hsieh (2012), *Int. Bus.
Econ. Res. J.* 11(4), doi:10.19030/iber.v11i4.7326. Gu, Kelly & Xiu (2020),
*RFS* 33(5):2223-2273, doi:10.1093/rfs/hhaa009. Leippold, Wang & Zhou (2022),
*JFE* 145(2):64-82, doi:10.1016/j.jfineco.2021.08.017. Avramov, Cheng &
Metzker (2023), *Management Science* 69(5):2587-2619,
doi:10.1287/mnsc.2022.4449. Bouthillier et al. (2021), *Proc. MLSys* 3,
arXiv:2103.03098. Harvey, Liu & Zhu (2016), *RFS* 29(1):5-68,
doi:10.1093/rfs/hhv059.
