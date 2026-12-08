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

## Prior-work survey (2026-12-08)

**Bottom line.** Regimes are real and persistent in conditional moments and
factor loadings, but published **net** gains are concentrated in
risk/drawdown reduction and multi-asset timing, not equity-only CAGR. Typical
net return improvements are tens of basis points to about 1 pp/yr, fragile to
regime misclassification. A 3-state switching Kalman is a defensible
experiment, but the prior on beating a 43% net CAGR adaptive pooled model on
both full and holdout is **low**; the more likely win is Sharpe/drawdown. The
success bar remains the beat-CAGR test (user decision), with Sharpe/MDD
reported as secondary.

**Switching Kalman applications.** Kim (1994) introduced the regime-switching
dynamic linear model and the Kim filter (a GPB1-type collapse); Kim & Nelson
(1999) is the standard treatment. Saidane & Lavergne (2007) apply a
quasi-optimal switching Kalman with GPB to an eight-currency FX factor model
(Monte Carlo/preliminary evidence). Al-Anaswah & Wilfling (2011) embed a
present-value model with a two-regime bubble state; they detect episodes but
report no CAGR/Sharpe effect. State identification is feasible;
cross-sectional alpha is not established.

**Momentum and regimes.** No published study directly tests a regime-switching
41-feature pooled model on a long-only top-1 strategy net of costs. Cooper,
Gutierrez & Hameed (2004) find US momentum 0.93%/month after up markets vs
−0.37%/month after down markets (long-short spread). Goulding, Harvey &
Mazzoleni (2023) find four market states and positive unconditional alpha for
intermediate-speed momentum. Cao & Copeland (2023) find calm/turbulent UK
states where model-guided momentum beats standard momentum (losers drive
turbulent-state losses). Li & Piqueira (2019) find size/value premia amplified
in low-VIX and reversed in high-VIX; Chen & Kawaguchi (2018) find the
risk-return relation reverses across Chinese regimes; Ibanez & Urga (2024,
WP) estimate regime-conditional loadings for thousands of US stocks with
higher Sharpe than passive. Sign reversals make pooled coefficients suspect,
but long-only top-k net-of-cost evidence is thin and no effect size supports a
large CAGR lift.

**Number of regimes.** Guidolin & Timmermann (2007) need four regimes for
joint stock-bond returns; Guidolin (2011) reports the literature splits
between imposed K=2 and selected K>2. Gatumel & Ielpo (2014) reject two
regimes and find 2–5, with the estimated count improving OOS portfolios.
Psaradakis & Spagnolo (2003) show AIC/BIC identify K with large samples and
persistent states; Carrasco, Hu & Ploberger (2014) show LR tests are
nonstandard at the boundary. Three states is defensible but K must be
pre-specified/tested; weak separation and label switching are real
(Frühwirth-Schnatter 2006).

**Equity-only effect sizes.** Ang & Bekaert (2002, 2004) find ignoring regimes
costs little for all-equity portfolios and much more when cash/bonds are
available. Bulla et al. (2011) report ~41% volatility reduction but only
18.5–201.6 bps/yr net. Kritzman, Page & Turkington (2012) report ~0.9 pp
excess return and better IR/drawdown with a 1.33%/yr breakeven cost; a longer
replication found static Sharpe higher. Nystrup, Madsen & Lindström (2018)
and Nystrup, Lindström & Madsen (2020) find higher return and lower risk
after costs with sticky states and a jump penalty. Tu (2010) reports 2–10%/yr
certainty-equivalent losses from ignoring regimes. Henkel, Martin & Nardari
(2011) find R² ~16% in recessions vs <2% in expansions, with US OOS gains but
mixed G7. Dacco & Satchell (1999) show small misclassification erases OOS
gains. Risk reduction survives more often than CAGR.

**Methods.** Exact inference over regime histories is exponential. GPB2 (the
Kim filter) carries M² components and collapses to M; IMM mixes M filters and
is the tracking standard; GPB1 is dominated; Viterbi gives no predictive
mixture; particle filters degenerate under the highly peaked weekly
likelihood. The design uses **GPB2 as reference, IMM as production, GPB1 as
ablation**. Per regime `Q_j = q_j·I` with `log q_j ~ N(−8, 2²)` floored at
1e−8, `r_j ~ Inv-Gamma`, transition rows `Dirichlet(98, 1, 1)` (persistence
0.98), EM then L-BFGS with six restarts and quarterly expanding-window
refits. The regime evidence is one **joint** cross-sectional density per
regime per week via the Woodbury identity, followed by a single weekly regime
update — never per name; residual correlation is handled by a rolling
three-PC whitening or likelihood tempering (`c ∈ {0.1, 0.3, 1}`), reported as
sensitivity. Coefficients shrink hierarchically toward the pooled vector; a
sparse switching subset (intercept + top-5 slopes) is a pre-specified
sensitivity. Label switching is handled by an ordering constraint and
Hungarian matching across restarts/refits.

**Validation.** Exact 3^T enumeration at T=10 must agree with GPB2/IMM within
0.1 nats; a single-regime null must not manufacture persistent regimes
(log-score loss <0.5%, implied duration <3 weeks); ~100-rep Monte Carlo must
recover regimes (mean P(true|y) ≥0.70, argmax ≥0.75, 90% coverage 0.85–0.95,
transition diagonal within 0.05) and beat a single Kalman in out-of-sample
log score (paired p<0.05) under switching truth. Fail any check → fall back to
the exact Markov-switching regression baseline (`statsmodels.MarkovRegression`).

**Key citations.** Kim (1994), *J. Econometrics* 60(1–2):1–22,
doi:10.1016/0304-4076(94)90036-1. Kim & Nelson (1999), MIT Press,
doi:10.7551/mitpress/6444.001.0001. Hamilton (1989), *Econometrica*
57(2):357–384, doi:10.2307/1912559. Blom & Bar-Shalom (1988), *IEEE TAC*
33(8):780–783, doi:10.1109/9.1299. Bar-Shalom, Li & Kirubarajan (2001),
Wiley, doi:10.1002/0471221279. Al-Anaswah & Wilfling (2011), *JBF*
35(5):1073–1086, doi:10.1016/j.jbankfin.2010.09.021. Saidane & Lavergne
(2007), *ASMBI* 23(6):503–529, doi:10.1002/asmb.687. Cooper, Gutierrez &
Hameed (2004), *JF* 59(3):1345–1365, doi:10.1111/j.1540-6261.2004.00662.x
(DOI unverified). Goulding, Harvey & Mazzoleni (2023), *JFE*
149(3):378–406, doi:10.1016/j.jfineco.2023.05.007. Cao & Copeland (2023),
*EJF* 29(5):483–507, doi:10.1080/1351847X.2022.2062250. Li & Piqueira
(2019), *JAM* 20(3):229–249, doi:10.1057/s41260-019-00113-9. Chen &
Kawaguchi (2018), *IJFS* 6(2):54, doi:10.3390/ijfs6020054. Ibanez & Urga
(2024), MPRA 121552. Guidolin & Timmermann (2007), *JEDC* 31(11):3503–3544,
doi:10.1016/j.jedc.2006.12.004. Guidolin (2011), *Adv. Econometrics*
27(B):1–86, doi:10.1108/S0731-9053(2011)000027B004. Gatumel & Ielpo (2014),
*IJTAF* 17(6):1450040, doi:10.1142/S021902491450040X. Psaradakis &
Spagnolo (2003), *JTSA* 24(2):237–252, doi:10.1111/1467-9892.00305.
Carrasco, Hu & Ploberger (2014), *Econometrica* 82(2):765–784,
doi:10.3982/ECTA8609. Frühwirth-Schnatter (2006), Springer. Ang & Bekaert
(2002), *RFS* 15(4):1137–1187, doi:10.1093/rfs/15.4.1137; (2004), *FAJ*
60(2):86–99, doi:10.2469/faj.v60.n2.2612. Bulla et al. (2011), *JAM*
12(5):310–321, doi:10.1057/jam.2010.27. Kritzman, Page & Turkington (2012),
*FAJ* 68(3):22–39, doi:10.2469/faj.v68.n3.3. Nystrup, Madsen & Lindström
(2018), *QF* 18(1):83–95, doi:10.1080/14697688.2017.1342857; Nystrup,
Lindström & Madsen (2020), *ESWA* 150:113307, doi:10.1016/j.eswa.2020.113307.
Tu (2010), *Manag. Sci.* 56(7):1198–1215, doi:10.1287/mnsc.1100.1181.
Henkel, Martin & Nardari (2011), *JFE* 99(3):560–580,
doi:10.1016/j.jfineco.2010.09.008. Dacco & Satchell (1999) (details via
survey; citation unverified). Hamilton (1996), *J. Econometrics*
70(1):127–157, doi:10.1016/0304-4076(69)41686-9. Stephens (2000), *JRSS-B*
62(4):795–809, doi:10.1111/1467-9868.00265. Hashimzade et al. (2026), *JBES*,
doi:10.1080/07350015.2026.2656466 (claims from search-visible text only).
`statsmodels.MarkovRegression`; Dynamax SLDS; filterpy IMM (documentation).

