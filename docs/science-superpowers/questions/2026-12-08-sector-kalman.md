# Sector-specific Kalman models vs the pooled union model

**Research question:** In the weekly S&P 500 + Nasdaq-100 union universe, do
sector-varying feature slopes — estimated with a hierarchical partial-pooling
Kalman model that shrinks 11 GICS-sector slope deviations toward the pooled fit,
with fully separate per-sector models as a stress test — improve the net
performance of the weekly top-k portfolio?

**Background / motivation:** The live union model is a pooled cross-sectional
Kalman filter with 30 price/volume features plus 10 additive GICS sector dummies.
The dummies let sector averages differ, but every sector shares one set of
feature slopes. If momentum, volatility, or volume effects differ by sector, a
sector-varying model could rank stocks better. Prior work (survey below) shows
that fully separate 30-slope models are underdetermined at 15–28 names per
sector-week, while partial pooling is the defensible estimator; long-only
evidence favors retaining sector information. This study informs one decision:
whether to replace the live pooled model with a sector-varying model. A negative
result is also useful — it leaves the simpler pooled model in place. The live
site displays the model's ranking but does not trade; no live change is made
during the study.

**Hypotheses:**

- **H0 (null):** the hierarchical sector-varying model's net CAGR minus the
  pooled model's net CAGR is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0, because
  sector-varying slopes capture heterogeneous feature efficacy. The fully
  separate arm is a stress test, not the primary test of H1.
- **Secondary outcomes:** net Sharpe, maximum drawdown, annual turnover, and
  weekly cross-sectional rank IC. A gain only in drawdown or only in IC does not
  count as improved performance for the switch decision.

**Population & unit of analysis:**

- **Unit:** stock-week, grouped by GICS sector.
- **Universe:** union of S&P 500 point-in-time membership and Nasdaq-100 current
  membership. The Nasdaq-100 side is current-membership only, so absolute levels
  are a look-ahead/survivorship upper bound, as in the prior union studies.
- **Period:** weekly week-ending cross-sections from 2015-01-01 to 2026-11-27;
  holdout 2025-11-01 to 2026-11-27.
- **Eligibility:** sector-labeled names only (non-null `sector` in
  `sp500_ndx_union_universe.parquet`), in sector-weeks with at least 15 names.
  Both the pooled and per-sector arms are evaluated on this same eligible set,
  including a rerun of the pooled model on it, so the comparison is not
  confounded by universe differences.

**Key variables (operationalized):**

- **Outcome (primary):** net CAGR of the weekly top-1 portfolio, open-to-open,
  equal weight, cost = 5 bps spread + 0.0000206 SEC fee + 2 bps ≈ 5.4 bps per
  side. Top-5 is reported diagnostically. Sharpe, maximum drawdown, annual
  turnover, and weekly cross-sectional Spearman rank IC (score vs next-week
  return, HAC t) are secondary.
- **Predictor / exposure:** model structure. Four arms use the same eligible
  universe, weekly label, holding period, costs, and fixed self-tuning Kalman
  constants (`ALPHA=0.05`, `Q0=1e-6`, `R0=0.0025`, `P0=10.0`, same q/r bounds;
  no per-arm tuning):
  1. **Pooled-live (baseline):** current pooled model, 30 price/volume features
     plus 10 sector dummies.
  2. **Hierarchical (primary treatment):** partial pooling — common slopes plus
     11 GICS-sector random slopes shrunk toward the pooled fit (empirical-Bayes
     or hierarchical Kalman prior), scored on a common predictive-variance
     scale.
  3. **Fully separate (stress test):** 11 independent Kalman states, 30
     price/volume features each, minimum 15 names per sector-week; scores
     standardized within sector before global selection, with the raw-score
     version reported as a diagnostic only.
  4. **Pooled-30 (control):** pooled model with the same 30 price/volume
     features and no sector dummies, to separate "sector information" from
     "dropping dummies".
- **Covariates / controls:** identical eligible stock-weeks across arms;
  identical label construction and no-lookahead state timing (state used for a
  week's score is updated only with prior observable labels); identical cost and
  holding conventions. Sector assignment is taken from the universe's `sector`
  column; label coverage is a stated limitation, not a covariate.

**What counts as an answer:** H1 is supported only if the hierarchical arm beats
**both** pooled arms on full-sample and holdout net CAGR, the paired stationary
bootstrap 95% CI for the difference excludes zero, and Sharpe does not fall by
more than 0.10 while maximum drawdown does not worsen by more than 5 percentage
points (provisional tolerances to be locked in pre-registration). Otherwise the
decision is **no switch**. The fully separate arm is a stress test: it is
reported in full but cannot by itself justify a switch. The primary comparison
is net top-1 CAGR; all other metrics and subgroups are secondary.

**Scope & exclusions:**

- Out of scope: sector-neutral portfolio construction (global top-k selection is
  fixed), compact feature sets, point-in-time sector labels (not currently
  available), and any live-site or live-model change during the study.
- **Small-sector risk:** 5 of 11 sectors have 16–28 names per week
  (Communication Services 16, Energy 17, Materials 21, Real Estate 24,
  Utilities 28), so their per-sector estimates are noisy and prior-dominated.
  The hierarchical arm handles them by shrinkage; the ≥15-name rule retains them
  in the stress-test arm by design; a secondary robustness check restricts to
  sectors with ≥30 names.
- **Cross-sector score scale:** each separately estimated sector model has its
  own observation variance and coefficient uncertainty, so raw μ/σ² is not
  guaranteed to be comparable across sectors. The hierarchical arm scores on a
  common predictive scale; the fully separate arm standardizes scores within
  sector before global selection, with raw scores reported as a diagnostic.
- **Sector-label look-ahead:** labels come from a Nov-2026 snapshot, not a
  point-in-time history. The pooled model already uses sector dummies from this
  snapshot; sector-varying slopes make the dependence stronger. Pre-specified
  mitigations: apply the 2016/2018/2023 GICS change dates where known, report
  stable-cohort and reclassified-name exclusions, report label coverage by year,
  and treat NDX results as an upper bound.
- **Power:** the in-house MDE is about 60 pp/yr at 80% power; a few-pp
  improvement is not detectable with ~620 weeks. Report confidence intervals
  and treat an extended record window as a pre-specified power trade-off.
- **Coverage:** about 21% of 2015 in-universe rows lack a sector label, falling
  to about 1% in 2026. Unlabeled names are excluded from all arms.
- **Multiple comparisons:** 3 arms × 2 k values × full/holdout plus secondary
  metrics. Only the pre-specified primary comparison is confirmatory.

**Open questions for prior-work survey:**

- Sector-specific momentum, volatility, and volume predictability.
- Pooled vs hierarchical/sector-specific cross-sectional regression; shrinkage
  for small groups.
- GICS label look-ahead and survivorship bias in sector studies.
- Comparability of t-stat-like scores (μ/σ²) across separately estimated models.

## Prior-work survey (2026-12-08)

**Established methods.**

- Pooled vs partial pooling vs no pooling: partial pooling (group slopes shrunk
  toward a common fit) is the robust default when groups are small or
  heterogeneous; fully separate group models are the highest-variance extreme
  and overfit (Gelman & Hill 2007; Efron & Morris 1975; Pesaran & Smith 1995;
  Pesaran, Shin & Smith 1999; Pesaran, Pick & Timmermann 2026; Bates et al.
  2015; Matuschek et al. 2017).
- With 15–28 names per sector-week and 30 features, a weekly Kalman update can
  inform at most 15–28 state directions; the rest are prior-driven. A fully
  separate arm is a regularized, prior-anchored stress test, not a co-equal
  identified model. Partial pooling in a Kalman/DLM is the natural
  implementation (West & Harrison 1997; Evgeniou et al. 2023).
- Cross-model scores: raw μ/σ² is not comparable across separately estimated
  models because the denominator is model-specific. A common scale
  (pooled/hierarchical σ²) or calibrated/within-group scores are required; a
  t-statistic is scale-free but not sufficient (Bring 1994; Gneiting et al.
  2007; Fama & MacBeth 1973; Petersen 2009; Ibragimov & Müller 2010; Harvey et
  al. 2016). Within-sector percentile is the minimum fix but removes the sector
  component that the long-only evidence says is valuable.
- Sector labels: GICS is revised (Real Estate 2016, Communication Services
  2018, 2023 revisions); a Nov-2026 snapshot is not point-in-time. Report
  coverage by year and use stable-cohort/reclassified-name exclusions; NDX
  current membership is severe look-ahead.

**Sector heterogeneity.**

- Industry momentum is real (0.43%/month, 1963–1995; Moskowitz & Grinblatt
  1999), but stock-specific/residual momentum is stronger and industry effects
  do not explain momentum (Grundy & Martin 2001); momentum has a strong common
  component (Asness et al. 2013), arguing for shrinkage toward pooled slopes.
- The low-beta effect is mostly within-industry: BAB 0.72%/month vs
  industry-neutral 0.47% (Sharpe 1.1 vs 1.1); pure industry bet 0.63%/month
  (Asness, Frazzini & Pedersen 2014).
- Slopes vary with industry-relative position (Chou et al. 2012).
- Long-only vs long-short split: retaining the sector component improved about
  78% of long-only trials versus 20% of long-short trials; sector neutralization
  hurts the average long-only factor (Ehsani, Harvey & Li 2023; long-only
  Sharpe 0.694 sector-inclusive vs 0.659 neutral). This favors keeping sector
  information in a long-only top-k book.
- Full separation overfits out of sample: Witter (2025, student journal;
  cautious) reports global neural-net OOS R² 3.37% vs sector models −6.06%, and
  long-short 2.71%/month (Sharpe 2.07) vs sector 0.99%/month (Sharpe 1.14).
  Group-varying sparse models improve OOS over pooled (Evgeniou et al. 2023),
  with data-driven clusters rather than industries as the best groups.
- Predictor fragility: of 94 characteristics, 12 were independently informative
  in 1980–2014 and 2 after 2003 (Green, Hand & Zhang 2017); a multiple-testing
  hurdle of t > 3.0 is recommended (Harvey, Liu & Zhu 2016).

**Prior effect sizes and power.**

- In-house MDE is about 60 pp/yr at 80% power (daily-vs-weekly study); a
  few-pp sector gain is not detectable with ~620 weeks. This is a binding
  constraint on the decision.
- Pooling vs separate: pooling cut average MSFE by about 8% in a panel forecast
  study (Pesaran et al. 2026); James–Stein shrinkage cut MSE by more than half
  in classic applications (Efron & Morris 1975); industry-specific models help
  single-segment firms but not universally (Schröder & Yim 2018).
- Regularized pooled panels achieve OOS R² ~0.3–0.4%/month (Gu, Kelly & Xiu
  2020), a scale context for predictable signal.

**Relation to prior work.** No in-repo sector-specific or hierarchical Kalman
study exists; the live model uses additive sector dummies only. This study
extends the in-house model to sector-varying slopes in a long-only weekly top-k
setting. The direct pooled-vs-sector literature is split: the long-only
evidence favors retaining sector information, while the small-group evidence
favors partial pooling over full separation.

**Implications adopted in the revised design.**

1. The fully separate arm is retained as a stress test; the primary is the
   hierarchical/partial-pooling model (sector random slopes shrunk toward
   pooled) scored on a common scale.
2. The hierarchical arm uses a common predictive scale; the fully separate arm
   standardizes within sector before global selection. Within-sector
   neutralization is not used for the hierarchical arm because long-only
   evidence favors retaining the sector component.
3. GICS/NDX look-ahead is P1: apply change dates, stable-cohort/reclassified
   exclusions, coverage reporting; treat NDX results as an upper bound.
4. Power is a binding constraint (~60 pp/yr MDE). Report CIs and consider
   extending the record window as a pre-specified power trade-off.

**Key citations.** Gelman & Hill (2007), *Data Analysis Using Regression and
Multilevel/Hierarchical Models*, CUP. Efron & Morris (1975), *JASA*
70(350):311–319, doi:10.1080/01621459.1975.10479864. Pesaran & Smith (1995),
*J Econometrics* 68(1):79–113. Pesaran, Shin & Smith (1999), *JASA*
94(446):621–634. Pesaran, Pick & Timmermann (2026), *Quantitative Economics*,
doi:10.3982/QE2589; arXiv:2404.11198. Bates et al. (2015), arXiv:1506.04967.
Matuschek et al. (2017), *J Mem Lang* 94:305–315,
doi:10.1016/j.jml.2017.01.001. van Smeden et al. (2019), *Stat Methods Med
Res* 28(8):2455–2474, doi:10.1177/0962280218784726. Riley et al. (2019),
*Statistics in Medicine* 38(7):1262–1275, doi:10.1002/sim.7993. Peduzzi et al.
(1996), *J Clin Epidemiol* 49(12):1373–1379,
doi:10.1016/S0895-4356(96)00236-3. Schröder & Yim (2018), *Contemporary
Accounting Research* 35(4):2106–2130, doi:10.1111/1911-3846.12361. Gu, Kelly &
Xiu (2020), *RFS* 33(5):2223–2273, doi:10.1093/rfs/hhaa009. West & Harrison
(1997), *Bayesian Forecasting and Dynamic Models*, Springer,
doi:10.1007/b98971. Moskowitz & Grinblatt (1999), *JF* 54(4):1249–1290,
doi:10.1111/0022-1082.00146. Grundy & Martin (2001), *RFS* 14(1):29–78,
doi:10.1093/rfs/14.1.29. Asness, Moskowitz & Pedersen (2013), *JF*
68(3):929–985, doi:10.1111/jofi.12021. Asness, Frazzini & Pedersen (2014),
*FAJ* 70(4):24–41, doi:10.2469/faj.v70.n4.1. Ehsani, Harvey & Li (2023), *FAJ*
79(3):95–117, doi:10.1080/0015198X.2023.2196931. Chou, Ho & Ko (2012), *JBF*
36(2):355–370, doi:10.1016/j.jbankfin.2011.07.016. Bauer et al. (2009), LIFE
Working Paper 03-008, SSRN 676686 (working paper). Witter (2025), *Junior
Management Science* 10(3):561–581, doi:10.5282/jums/v10i3pp561-581 (student
journal). Evgeniou, Guecioueur & Prieto (2023), *JFQA* 58(8):3384–3419,
doi:10.1017/S0022109022001028. Green, Hand & Zhang (2017), *RFS*
30(12):4389–4436, doi:10.1093/rfs/hhx019. Harvey, Liu & Zhu (2016), *RFS*
29(1):5–68, doi:10.1093/rfs/hhv059. Fama & French (1997), *JFE* 43(2):153–193,
doi:10.1016/S0304-405X(96)00896-3. Bring (1994), *The American Statistician*
48(3):209–213, JSTOR 2684719. Gneiting, Balabdaoui & Raftery (2007), *JRSS-B*
69(2):243–268, doi:10.1111/j.1467-9868.2007.00587.x. Fama & MacBeth (1973),
*JPE* 81(3):607–636, doi:10.1086/260061. Petersen (2009), *RFS* 22(1):435–480,
doi:10.1093/rfs/hhn053. Ibragimov & Müller (2010), *JBES* 28(4):453–468,
doi:10.1198/jbes.2009.08046. Aiolfi & Timmermann (2006), *J Econometrics*
135(1):31–53 (DOI unverified). GICS change dates and point-in-time availability:
S&P Dow Jones Indices / MSCI GICS revision notices and GICS History product
documentation (vendor documents; specific URL not retained).

