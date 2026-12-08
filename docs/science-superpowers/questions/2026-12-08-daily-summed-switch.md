# Daily-summed predictability with cost-aware mid-week switches

**Research question:** Does the daily log10 Kalman (the 40 features, the 1-day
log10 target, the daily adaptive filter) summed over the remaining week and
re-picked mid-week with a cost-aware switch beat the fixed weekly top-1 on net
CAGR at 5.4 bps per side, on both the full sample and the holdout?

**Background / motivation:** The weekly log10 return is the sum of the daily
log10 returns, so a daily model can be summed to a weekly prediction and
re-scored every day. The prior daily-vs-weekly study found the daily signal
itself absent (the daily top-1 underperformed); the overnight/intraday study
also failed; the weekly top-1's edge (43.1% net) is the only proven one. The
mid-week switch pays a round trip (~10.8 bps) that the remaining-week
predicted edge must clear. The log10 target's prior: the weekly log10 arm beat
the full sample by +3.3 pp but failed the holdout and CI.

**Hypotheses:**

- **H0:** the daily-summed arm's net top-1 CAGR minus the fixed weekly
  benchmark's is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0 on both the full
  sample and the holdout, because the daily updates and the cost-aware
  mid-week switches add information and avoid weak holds.
- **Secondary:** net Sharpe, max drawdown, the switch count, turnover, the
  cash/partial weeks.

**Population & unit of analysis:**

- **Unit:** one weekly book (the Monday-entry top-1) with at most one
  intraday-close-triggered switch per day, executed at the next open; the
  weekly rebalance resets the book.
- **Universe:** the union S&P 500 PIT + Nasdaq-100 current membership panel
  (NDX is a look-ahead upper bound).
- **Period:** 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.

**Key variables (operationalized):**

- **Daily model:** the 40 `MODEL_FEATURES`; the target `log10(1+fwd1)`; the
  audited adaptive Kalman (self-tuned q/r); the daily score `mu/sigma^2`; the
  predicted daily log10 mean `mu_d`; daily updates at the close; the warm-up
  from 1996.
- **Remaining-week prediction:** at day `d`, the sum of the predicted daily
  log10 returns over the remaining days. The unknown future days use the
  current features, so the sum is `mu_d × n_remaining`; the ranking is by the
  daily score (the common horizon factor does not change the ranking); the
  current holding's sum is computed the same way.
- **Switch rule:** if the new top-1's remaining-week sum minus the current
  holding's sum exceeds the round-trip cost (2×5.4 bps) plus a pre-specified
  margin, sell the current and buy the new at the next open; at most one
  switch per day; the weekly rebalance resets the book (the Friday-signal
  top-1 at Monday's open).
- **Outcome (primary):** net CAGR at 5.4 bps; the benchmark is the fixed
  weekly top-1. Sharpe and max drawdown are secondary.
- **Covariates / controls:** identical features, universe, timing, execution
  and costs; the only change is the daily-summed switch arm.
- **Pre-specified sensitivities (reported, not decision-driving):** the
  margin (0/10/20 bps), the switch frequency, the score vs mean ranking,
  simple vs log target, costs 0/10/20 bps, and a cash-after-switch variant.

**What counts as an answer:** The daily-summed arm is adoptable only if it
beats the fixed weekly benchmark on net CAGR on **both** the full sample and
the holdout, with the full-sample paired stationary-bootstrap 95% CI lower
bound > 0. Risk improvements alone do not satisfy this bar. Exact rules are
frozen in pre-registration.

**Scope & exclusions:**

- Out of scope: changing the 40 features; replacing the weekly model;
  the overnight/intraday split; the regime models; the ETF universe;
  shorting.
- Risks: the daily signal's absent edge (the prior daily-vs-weekly result);
  the summed daily noise; the mid-week stale features (the future days use
  the current features); the round-trip costs; the switch turnover/whipsaw;
  the log-target holdout failure; the winner's curse; NDX current membership;
  low power.

**Open questions for prior-work survey:** daily return predictability and
intra-week rebalancing evidence; horizon decomposition (daily sums vs the
direct weekly); the daily Kalman's absent edge; the cost-aware switching;
prior effect sizes.

## Prior-work survey (2026-12-08)

**Bottom line.** Daily and intraday cross-sectional predictability is real but
small, fast-decaying, and concentrated where costs are highest. No published
study shows that summing daily forecasts into a weekly forecast beats a direct
weekly forecast; aggregation theory says the summed route is efficient only
under correct specification and can lose otherwise. The in-house null is the
modal prior. A beat is plausible only as a low-turnover, low-tracking-error
overlay tested as a paired difference with a t > 3 hurdle.

**Daily/intraday evidence.** Heston, Korajczyk & Sadka (2010) find half-hour
cross-sectional continuation at daily-aligned intervals lasting 40+ days, but
decile spreads are unprofitable after bid-ask spreads; implied one-way costs
are 4-7 bps [S], the same order as our 10.8 bps round trip. Lou, Polk &
Skouras (2019) decompose close-to-close returns into overnight and intraday
components; 14 strategies earn profits entirely in one component, often with
opposite signs. Bogousslavsky (2021) finds cross-sectional mispricing accrues
intraday and reverses at end of day; a next-open switch may buy after the
intraday accrual and before the overnight reversal. Chinco, Clark-Joseph & Ye
(2019) find the high-frequency cross-sectional edge is sparse and transient
(~11 predictors; 90% last four minutes or less) [S]; a 40-feature daily filter
sees mostly decayed signal. Kottas (2026), the closest analogue, ranks a
dynamic Nasdaq universe daily with XGBoost at 5 bps/leg: gross CAGR 34.9%
falls to **4.8% net**, alpha vs SPY p=0.436, Hansen SPA p=0.207, Deflated
Sharpe 0.462 [S].

**Aggregation.** Lütkepohl (1984) proves that with a known disaggregate DGP,
forecasting daily and summing is at least as MSE-efficient as forecasting the
week directly; with estimated models the ranking can reverse, and
misspecification can produce "aggregation gain" for the direct model [S].
Marcellino, Stock & Watson (2006) find iterated forecasts usually beat direct
in macro, with the advantage growing in horizon [S]; Working (1960) shows
temporal aggregation induces positive autocorrelation. No out-of-sample equity
test shows daily-summed weekly forecasts beating direct weekly forecasts; the
theory is conditional, not a mandate. The in-house daily null fits the
misspecification branch.

**Costs and switching.** Gârleanu & Pedersen (2013): with predictable returns
and transaction costs, the optimal policy aims in front of the target (scaled
by signal persistence) and trades partially; with proportional costs the
optimum is a no-trade band. A fixed 10.8 bps trigger is a crude band; the
optimal band widens with risk aversion and signal noise, shrinks with
persistence; partial switching dominates all-or-nothing. Avramov, Chordia &
Goyal (2006) find short-run reversal is largest in high-turnover, low-liquidity
stocks and smaller than transaction costs; De Groot, Huij & Zhou (2012) report
30-50 bps/week net for large caps [S]. Daily cross-sectional profits look like
a liquidity-provision premium; US large caps are the least likely venue.

**Execution.** Next-open execution is not neutral: it captures overnight plus
the next intraday, exactly the components whose signs can oppose. The
close-to-close daily target mixes them; the plan decomposes the target and
reports each component.

**Validation/power.** Point-in-time features only; if the features are
week-start constants, the daily sum is a no-op. Sum `mu` but rebuild the
weekly variance from the covariance, not summed daily variances. Convert
10.8 bps to ~4.7e-4 in log10 units. The top-1 is the max over ~500 noisy
forecasts: shrink or require a buffer. Pre-register; report the Deflated
Sharpe/PBO (Bailey et al. 2017). `SE(annualized mean difference) ~ 2.09 x
sd(weekly difference)`; a 2% weekly tracking error gives SE ~4.2 pp/yr, so a
3 pp beat is t ~0.7; the 43% CAGR itself has an order-of-magnitude SE ~13 pp/yr
at 45% vol over 11.9 years. Test the paired difference and require t > 3
(Harvey et al. 2016), not two independent CAGRs. A plausible beat is
concentrated in the captured component, with rare/partial switches, low
tracking error and turnover, positive on full and holdout, t > 3.

**Key citations.** Heston, Korajczyk & Sadka (2010), *JF* 65(4):1369-1407,
doi:10.1111/j.1540-6261.2010.01573.x. Lou, Polk & Skouras (2019), *JFE*
134(1):192-213, doi:10.1016/j.jfineco.2019.03.011. Bogousslavsky (2021),
*JFE* 141(1):172-194, doi:10.1016/j.jfineco.2020.07.020. Chinco,
Clark-Joseph & Ye (2019) (details via survey). Kottas (2026) (details via
survey; [S]). Lütkepohl (1984), *JBES* 2(3):201-214,
doi:10.1080/07350015.1984.10509388. Working (1960), *Econometrica*
28(4):916-918, doi:10.2307/1907574. Marcellino, Stock & Watson (2006),
*Journal of Econometrics* 135(1-2):499-526,
doi:10.1016/j.jeconom.2005.07.020. Gârleanu & Pedersen (2013), *JF*
68(6):2309-2340, doi:10.1111/jofi.12080. Avramov, Chordia & Goyal (2006)
(details via survey). De Groot, Huij & Zhou (2012) (details via survey).
Harvey, Liu & Zhu (2016), *RFS* 29(1):5-68, doi:10.1093/rfs/hhv059.
Bailey et al. (2017), *Journal of Computational Finance* (details via survey).
