# Daily-frequency Kalman with a minimum hold and cost-based hysteresis

**Status:** Superseded on 2026-12-08 before execution. The prior-work review
found the fixed 1-day signal is the binding constraint, not the holding rule;
the investigation pivoted to the signal-level study (overnight/intraday label
split, label horizon, q/r frequency calibration). No backtest of this framing
was run.

**Research question:** In the daily union Kalman top-1 strategy, does a
single-name portfolio with a 3-trading-day minimum hold and a cost-based μ
switch band (switch only when the challenger's predicted 1-day return exceeds
the incumbent's by more than 10.8 bps, one round trip) beat the weekly 5-day
top-1 benchmark on net CAGR at 5.4 bps per side, on both the full sample and
the holdout?

**Background / motivation:** The prior daily-versus-weekly study found that a
daily 1-day-hold implementation lost **−15.1%** net versus **+43.1%** weekly.
Gross was +8.95% versus +50.5%, annual turnover 461× versus 93×, and the daily
1-day top-1 excess was +0.0104%/day (t 0.24, not significant). That test
bundled a 1-day hold, a daily label/cross-section, and faster state
adaptation. This study isolates one lever — the **portfolio/holding rule** —
while holding the daily signal, label, features, state frequency, and q/r
constants fixed. It informs whether daily decisions can be made competitive
with the weekly book by removing turnover, or whether the daily signal itself
is the binding constraint.

**Hypotheses:**

- **H0:** the daily h=3 band arm's net top-1 CAGR minus the weekly 5-day
  benchmark's net top-1 CAGR is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0, because a minimum
  hold plus a cost-aware switch band removes enough of the 461× turnover to
  preserve a positive daily signal.
- **Secondary:** net-positive daily CAGR; daily h=3 band versus the daily
  1-day baseline; net Sharpe, maximum drawdown, annual turnover.

**Population & unit of analysis:**

- **Unit:** stock-day decision; a single-name portfolio holding at most one
  name at a time.
- **Universe:** S&P 500 PIT + Nasdaq-100 current membership (NDX is a
  look-ahead upper bound), the same union panel as the prior daily study.
- **Period:** daily decisions from 2015-01-01 to 2026-11-27; holdout
  2025-11-01 to 2026-11-27.
- **Signal:** the existing daily-updated, 1-day-label adaptive Kalman
  cross-sectional model; top-1 by μ/σ².

**Key variables (operationalized):**

- **Outcome (primary):** net CAGR of the single-name book at 5.4 bps per side,
  open-to-open, daily-marked, 252-day annualization; turnover 2 on a switch, 1
  on first entry, 0 on a hold.
- **Predictor / exposure:** the holding/switch rule:
  1. **Daily h=3 band (primary):** hold the incumbent at least 3 trading days;
     thereafter, if the incumbent is still rank 1, hold; otherwise switch at
     the open only if `μ_challenger − μ_incumbent > 10.8 bps` (2 × 5.4 bps).
     A switch resets the holding clock.
  2. **Daily h=3 no-band control:** after h days, switch to rank 1 whenever
     the incumbent is no longer rank 1 (band = 0); isolates the μ band.
  3. **Daily 1-day baseline:** the prior daily arm.
  4. **Weekly 5-day benchmark:** the prior weekly top-1 arm on the same union
     panel, period, and 5.4 bps per-side cost.
- **Covariates / controls:** identical daily signal, labels, features, state
  update frequency, q/r constants, universe, period, and costs across the
  daily arms. No feature, label-horizon, or state-frequency change.
- **Execution timing:** scores and μ are computed at the entry open using the
  prior close's features, and a switch executes at that same open (the audited
  open-to-open convention from the prior daily study).
- **Pre-specified sensitivities (reported, not decision-driving):** minimum
  hold h ∈ {2, 5}; band ∈ {5.4, 21.6} bps.

**What counts as an answer:** H1 is supported only if the daily h=3 band arm
beats the weekly 5-day benchmark on full-sample **and** holdout net CAGR, the
full-sample paired stationary-bootstrap 95% CI lower bound is > 0, and Sharpe
does not fall by more than 0.10 while maximum drawdown does not worsen by more
than 5 percentage points. Otherwise the decision is no adoption. Exact rules
will be frozen in pre-registration.

**Scope & exclusions:**

- Out of scope: changing the label horizon, feature set, state-update
  frequency, or q/r calibration; overlapping daily cohorts; portfolio
  optimizers; sector models; intraday data; execution-bridge changes. Those
  are separate investigations.
- The daily 1-day signal is known to be weak (IC t 0.80). If the
  portfolio/holding change alone fails, the binding constraint is the signal,
  not the holding rule; that is a distinct finding and a distinct study.
- Known risks: the μ band depends on μ calibration; a 1-day μ held over three
  days may not represent the three-day opportunity; the control and the
  weekly benchmark differ in more than the holding rule; multiple h/band
  sensitivities; low power.

**Open questions for prior-work survey:**

- Cost-aware trading/hysteresis bands and no-trade regions.
- Holding-period effects and turnover-return trade-offs in cross-sectional
  strategies.
- Daily momentum/reversal and the weak 1-day cross-sectional signal.
- Kalman/state-space frequency calibration (process-noise scaling).
- Turnover-constrained portfolio construction.

## Prior-work survey (2026-12-08)

**Established methods.**

- With proportional costs the optimal policy is a **no-trade band**: hold inside
  a region and trade only at the boundary (Magill & Constantinides 1976;
  Constantinides 1986; Davis & Norman 1990). The band is state-dependent —
  wider with costs and target volatility, narrower with risk aversion and
  horizon. For a two-name switch, theory requires **separate entry and exit
  triggers** with an option-value gap (Dixit 1989); a single symmetric
  threshold is too narrow. Modern work uses partial adjustment (Gârleanu &
  Pedersen 2013) or multi-asset no-trade regions (DeMiguel, Mei & Nogales
  2016).
- The static break-even for a switch is `Δμ > c / H_eff`: at `c = 10.8` bps
  this is **10.8 bps/day at H=1, 3.6 at H=3, 2.2 at H=5**. A single 10.8 bps
  μ band is therefore too conservative for a 3-day hold if alpha persists, and
  can be too aggressive because it ignores option value, risk and μ error.
- The best-evidenced practical form is the **buy/hold spread** (rank
  hysteresis): enter at a strict percentile, exit at a looser one
  (Novy-Marx & Velikov 2016, 2019). Banding cuts costs by 0.9/2.0/4.7 %/yr in
  large/small/micro caps and is the only mitigation with consistent net gains;
  most anomalies with <50% one-sided monthly turnover survive net.
- Holding-period evidence: no direct 3- vs 5-day test exists. The net-optimal
  hold is longer than the gross-optimal one, and daily rebalancing is not
  supported net of costs. At 5.4 bps/side, a 3-day hold (~154×/yr) must earn
  about **0.6%/yr more gross** than a 5-day hold (~92×/yr) to tie.

**Daily-signal evidence.**

- Short-term reversal is real but concentrated in illiquid, high-turnover,
  small-cap names; in US large caps the 1-day sign can be continuation
  (Medhat & Schmeling 2022), and reversal fails value-weighted/NYSE-breakpoint
  replication (Hou, Xue & Zhang 2020).
- A close-to-close 1-day label blends **overnight and intraday components with
  opposite signs** (Lou, Polk & Skouras 2019; Bogousslavsky 2021; Heston,
  Korajczyk & Sadka 2010). Bid-ask bounce and nonsynchronous prices add noise
  (Roll 1984; Blume & Stambaugh 1983; Lo & MacKinlay 1990). The in-house daily
  top-1 excess (~1 bp/day) is inside a large-cap spread.
- Frequency calibration: process variance is a rate per calendar time. For a
  random walk `Q = q Δ`, and `δ_daily = δ_weekly^(1/5)` preserves calendar
  memory. Reusing a weekly q daily makes state variance per week 5× too large
  and the gain about √5 higher; the observed 5× faster adaptation is the
  arithmetic of that, not a data property (Särkkä 2013; Durbin & Koopman
  2012; West & Harrison 1997).

**Prior effect sizes.** In-house: daily net −15.1% (SR −0.199), weekly +43.1%
(SR 1.032); daily gross +8.95%, weekly +50.5%; daily top-1 excess +1.04 bp/day
(t 0.24), weekly +0.742%/week (t 3.3). Large-cap weekly reversal with a buffer
nets 30–50 bps/week (de Groot, Huij & Zhou 2012); large-cap short-term momentum
nets +0.62%/month (Medhat & Schmeling 2022). Implementation shortfall is about
9 bps large-cap and 15 bps value-weighted (Frazzini, Israel & Moskowitz 2018);
5.4 bps/side is at or below median and excludes fees/taxes.

**Relation to prior work.** No in-house hysteresis or minimum-hold study
exists; the prior plan explicitly excluded holding-period scans. This is a new
extension. The fixed-signal scope inherits the daily over-adaptation and
close-to-close noise, so the study bounds the **holding lever**, not an
optimally calibrated daily signal.

**Design implications.**

1. Horizon-adjust the band (3.6 bps/day primary for h=3) or keep 10.8 bps with
   3.6/5.4/21.6 as sensitivities.
2. Add a rank-band buy/hold spread (enter top 10%, exit top 20–30%) as a
   robustness arm; it is less μ-calibration-sensitive.
3. The fixed 1-day signal is the binding constraint. If the holding lever
   fails, the next study is the overnight/intraday split, label horizon, and
   q/r calibration.
4. Report net at 5.4/10.8/21.6 bps, break-even cost, realized holding period,
   and one-sided monthly turnover against the <50% net-survival region.
5. Pre-register the band grid and control for multiple thresholds (Bailey et
   al. 2014; Harvey, Liu & Zhu 2016).

**Key citations.** Magill & Constantinides (1976), *JET* 13(2):245–263,
doi:10.1016/0022-0531(76)90018-1. Constantinides (1986), *JPE*
94(4):842–862, doi:10.1086/261421. Davis & Norman (1990), *Math OR*
15(4):676–713, doi:10.1287/moor.15.4.676. Dixit (1989), *JPE* 97(3):620–638,
doi:10.1086/261619. Gârleanu & Pedersen (2013), *JF* 68(6):2309–2340,
doi:10.1111/jofi.12080. DeMiguel, Mei & Nogales (2016), *JBF* 69:108–120,
doi:10.1016/j.jbankfin.2016.04.002. Novy-Marx & Velikov (2016), *RFS*
29(1):104–147, doi:10.1093/rfs/hhv063; (2019), *FAJ* 75(1):85–102,
doi:10.1080/0015198X.2018.1547057. de Groot, Huij & Zhou (2012), *JBF*
36(2):371–382. Medhat & Schmeling (2022), *RFS* 35(3):1480–1526,
doi:10.1093/rfs/hhab055. Lou, Polk & Skouras (2019), *JFE* 134(1):192–213,
doi:10.1016/j.jfineco.2019.03.011. Bogousslavsky (2021), *JFE*
141(1):172–194, doi:10.1016/j.jfineco.2020.07.020. Heston, Korajczyk & Sadka
(2010), *JF* 65(4):1369–1407, doi:10.1111/j.1540-6261.2010.01573.x. Roll
(1984), *JF* 39(4):1127–1139, doi:10.1111/j.1540-6261.1984.tb03897.x. Blume &
Stambaugh (1983), *JFE* 12(3):387–404,
doi:10.1016/0304-405X(83)90056-9. Lo & MacKinlay (1990), *J Econometrics*
45(1–2):181–211, doi:10.1016/0304-4076(90)90098-E. Hou, Xue & Zhang (2020),
*RFS* 33(5):2019–2133, doi:10.1093/rfs/hhy131. Frazzini, Israel & Moskowitz
(2018), AQR working paper, SSRN 3229719. Bailey et al. (2014), *Notices AMS*
61(5):458–471, doi:10.1090/noti1105. Harvey, Liu & Zhu (2016), *RFS*
29(1):5–68, doi:10.1093/rfs/hhv059. Särkkä (2013), *Bayesian Filtering and
Smoothing*, CUP. Durbin & Koopman (2012), *Time Series Analysis by State
Space Methods*, 2nd ed., OUP. West & Harrison (1997), *Bayesian Forecasting
and Dynamic Models*, 2nd ed., Springer.

