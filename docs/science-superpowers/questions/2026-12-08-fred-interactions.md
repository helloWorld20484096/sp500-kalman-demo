# FRED macro interactions in the weekly cross-sectional Kalman

**Research question:** Does the pooled weekly Kalman top-1 with all 80 FRED ×
stock interactions (16 macro series × 5 stock characteristics) beat the fixed
weekly 41-feature model on net CAGR at 5.4 bps per side, on both the full
sample and the holdout?

**Background / motivation:** Macro series are identical across stocks within
a week, so raw macro columns shift every prediction equally and cannot change
the top-1 ranking. The macro has to enter through interactions with stock
characteristics. The in-house precedent (`analysis/kalman_macro_study.py`)
used 10 macro × 5 stock = 50 interactions on the S&P past-members panel,
holdout-only, and underperformed the equal-weight benchmark (−7.4% vs +14.7%
fees-only). That study did not compare against the weekly top-1 or run the
full sample. The FRED data is final-vintage with approximated publication lags
(daily 1 day, weekly 7, monthly 45), so a positive result is an upper bound
until ALFRED vintages are used.

**Hypotheses:**

- **H0:** the 80-interaction model's net top-1 CAGR minus the fixed weekly
  benchmark's is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0 on both the full
  sample and the holdout, because macro-conditioned slopes capture
  state-dependent cross-sectional predictability.
- **Secondary:** net Sharpe, max drawdown, turnover, the q/r path.

**Population & unit of analysis:**

- **Unit:** one weekly top-1 position, selected by the 121-feature Kalman;
  weekly rebalance.
- **Universe:** S&P 500 PIT + Nasdaq-100 current membership (NDX is a
  look-ahead upper bound), the same union panel as the prior weekly study.
- **Period:** weekly entries 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.

**Key variables (operationalized):**

- **Macro:** the 16 series in `data/derived/fred_weekly.parquet`:
  `term_spread`, `term_3m`, `credit_baa`, `vix_log`, `nfci`, `dff_chg`,
  `dgs10_chg`, `dollar_ret`, `oil_ret`, `cpi_yoy`, `unrate`, `indpro_yoy`,
  `umich`, `claims_chg`, `walcl_yoy`, `payrolls_yoy`; the builder's
  publication lags (daily 1 day, weekly 7, monthly 45) are used; the values
  are final-vintage.
- **Stock characteristics:** `mom_63`, `mom_252`, `vol_60`, `beta_252`,
  `dist_high_252`.
- **Interactions:** `macro_z × (stock_feature − 0.5)`, with each macro series
  z-scored on an **expanding window** using data through the prior week
  (minimum 52 weeks of history) to keep the construction causal and the
  interactions on a common scale. The raw-macro version is a sensitivity.
- **Model:** the pooled adaptive Kalman with 121 coefficients (intercept + 40
  `MODEL_FEATURES` + 80 interactions); the same self-tuning q/r, target
  `fwd5`, audited open-time timing, weekly rebalance, and 5.4 bps per side.
- **Outcome (primary):** net CAGR at 5.4 bps; the benchmark is the fixed
  weekly 41-feature arm. Sharpe and max drawdown are secondary.
- **Covariates / controls:** identical universe, target, timing, execution
  and costs; the only change is the added interaction features.
- **Pre-specified sensitivities (reported, not decision-driving):** the prior
  50-interaction set; a 9-interaction small set (credit_baa, vix_log,
  term_spread × beta_252, vol_60, mom_12_1); the raw-macro version; costs
  0/10/20 bps.

**What counts as an answer:** The 80-interaction model is adoptable only if
it beats the fixed weekly benchmark on net CAGR on **both** the full sample
and the holdout, with the full-sample paired stationary-bootstrap 95% CI
lower bound > 0. A risk improvement alone does not satisfy this bar. Exact
rules are frozen in pre-registration.

**Scope & exclusions:**

- Out of scope: macro regime/exposure timing; joint macro state variables;
  shorting; changes to the base features, target, timing, costs, or universe.
- Risks: 80 interactions on 620 weekly cross-sections is parameter-hungry;
  the 121-dimensional Kalman state is a large model; final-vintage FRED
  revisions are look-ahead, so the result is an upper bound; the prior
  in-house macro study was negative; the publication lags are approximated.

**Open questions for prior-work survey:** macro-return predictability
interactions (credit spread × beta, VIX × momentum, term spread ×
value/volatility); vintage look-ahead and ALFRED; high-dimensional
Kalman/state-space overfitting; prior effect sizes.

## Prior-work survey (2026-12-08)

**Bottom line.** Macro conditioning of the cross-section is real, but
concentrated in short legs, market-neutral factor timing, macro-announcement
windows, and crises. The one well-documented macro interaction (credit spread
x beta) prices portfolio averages, not weekly long-only rankings. The
in-house 50-interaction holdout (-7.4%) is consistent with base rates; 80
interactions raise the overfitting burden rather than lowering it. The user
keeps the 80-interaction primary; the PCA/small/prior-50/raw-macro variants
are sensitivities, and the beat-CAGR bar is unchanged.

**Macro interactions.** Jagannathan & Wang (1996) show a conditional CAPM
with time-varying beta and a default-spread premium prices size/beta
portfolios (cross-sectional R^2 from near zero to about 30% with market +
premium, about 55% with a human-capital factor) [S]. The interaction is a
pricing restriction on portfolio averages and needs the covariance between
beta and the premium, not a z-scored spread times beta. Lewellen & Nagel
(2006) find the required beta/premium variation implausibly large; the
conditional CAPM fails. Stambaugh, Yu & Yuan (2012) interact eleven anomalies
with sentiment: the effect is concentrated in the short leg, with long-leg
coefficients largely insignificant. Daniel & Moskowitz (2016) scale momentum
by a bear-market/volatility state; the gain is crash avoidance in long-short
momentum. Savor & Wilson (2013, 2014) find 11.4 bp average excess return on
macro-announcement days vs 1.1 bp otherwise, with over 60% of the annual
equity premium earned on announcement days [S]; macro risk enters at release
windows, not in stale 45-day-lagged monthly levels. Haddad, Kozak & Santosh
(2020) time factor premia through five principal components, market-neutral;
the dimensionality that survives is a few components, not 16 raw series x 5
characteristics.

**Vintage look-ahead.** Croushore (2011) documents that ALFRED vintages differ
materially from final data and that evaluation must use the information set
at the forecast origin. Koenig, Dolmas & Piger (2003) show the
end-of-sample-vintage approach is biased and recommend real-time-vintage
regressors. Guo (2009) finds out-of-sample return predictability (cay) is
substantially weaker in real time because of revisions. Borup & Montes
Schutte (2022) find first-release consumption growth produces a 2.95% risk
premium versus 1.29% for final data [S]. Direction is object-dependent;
magnitude is not trivial. Release-date alignment dominates lag choice: a
45-day lag approximates a calendar but removes no revisions; ALFRED vintages
at each origin solve both. The repo's `fred_weekly` is final-vintage, so the
result is an upper bound.

**High-dimensional state space.** 121 coefficients on ~620 weeks;
interaction coefficients are identified from time-series variation, and the
overlapping 63/252-day features plus persistent macro series leave effective
independent observations far below 620. Huber, Kastner & Pfarrhofer (2025)
show unregularized time-varying-parameter state-space models overfit S&P 500
excess returns; global-local shrinkage on the state-innovation variances
improves forecasts. Harvey, Liu & Zhu (2016) require t > 3.0; Chordia, Goyal &
Saretto (2020) infer t ~ 3.4 from two million strategies [S]; Feng, Giglio &
Xiu (2020) find most new factors redundant; Bailey & Lopez de Prado (2014)
deflate the maximum Sharpe for the trial count; Zhu et al. (2023) handle 127
FRED-MD series with sparse PCA rather than a full grid [S].

**Design implications.** The survey recommends collapsing the macro block to
2-4 principal components x five characteristics (10-20 interactions), using
point-in-time z-scores per vintage, orthogonalizing/rank-normalizing the
characteristics, nested expanding walk-forward with the holdout touched once,
and requiring t > 3 on the incremental block. The user keeps the 80 as the
primary; the PCA/small/prior-50/raw-macro variants are reported as
sensitivities. For a long-only top-1, the documented effects are short-leg or
market-neutral, so under the beat-CAGR bar the prior is low.

**Key citations.** Jagannathan & Wang (1996), *Journal of Finance*
51(1):3-53 (DOI unverified). Lewellen & Nagel (2006), *Journal of Finance*
61(2):289-322 (DOI unverified). Stambaugh, Yu & Yuan (2012), *Journal of
Financial Economics* 104(2):288-302 (DOI unverified). Daniel & Moskowitz
(2016), *Journal of Financial Economics* 122(2):221-247,
doi:10.1016/j.jfineco.2016.07.007. Savor & Wilson (2013), *Journal of
Finance* 68(2):463-504 (DOI unverified); (2014), *Journal of Financial
Economics* 113(2):271-292 (DOI unverified). Haddad, Kozak & Santosh (2020),
*Review of Financial Studies* 33(11):5035-5071 (DOI unverified). Croushore
(2011), *Journal of Economic Literature* 49(1):72-100,
doi:10.1257/jel.49.1.72. Koenig, Dolmas & Piger (2003), *Review of Economics
and Statistics* 85(3):618-628. Guo (2009), *Economic Inquiry* 47(1):81-97,
doi:10.1111/j.1465-7295.2008.00169.x. Borup & Montes Schutte (2022),
*Journal of Financial Markets* 59(B):100620,
doi:10.1016/j.finmar.2021.100620. Huber, Kastner & Pfarrhofer (2025),
*Empirical Economics* (details via survey). Harvey, Liu & Zhu (2016), *Review
of Financial Studies* 29(1):5-68 (DOI unverified). Chordia, Goyal & Saretto
(2020), *Review of Financial Studies* 33(8):3496-3539 (DOI unverified).
Feng, Giglio & Xiu (2020), *Journal of Finance* 75(3):1327-1370 (DOI
unverified). Bailey & Lopez de Prado (2014), *Journal of Portfolio
Management* 40(5):94-107 (DOI unverified). Zhu et al. (2023) (details via
survey; citation unverified).
