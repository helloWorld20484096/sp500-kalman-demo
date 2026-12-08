# Overnight versus intraday daily Kalman signal

**Research question:** In the union daily Kalman model, does trading the
overnight (close-to-open) or the intraday (open-to-close) component separately
beat the weekly 5-day open-to-open benchmark on net CAGR at 5.4 bps per side,
and which component carries the daily predictability?

**Background / motivation:** The combined daily 1-day signal is weak: the
top-1 excess was +0.0104%/day (t 0.24) and the daily 1-day net CAGR was
−15.1% versus +43.1% weekly. A close-to-close label blends overnight and
intraday components that often have opposite signs, and one-week reversal in
US large caps may even have a continuation sign. Splitting the label tests
whether the daily information exists in one component but cancels in the sum.
The holding/hysteresis study was superseded before execution because it could
not create signal.

**Hypotheses:**

- **H0:** the better component's net top-1 CAGR minus the weekly benchmark's
  net top-1 CAGR is ≤ 0.
- **H1 (alternative, directional):** one component's daily signal is strong
  enough to beat the weekly benchmark after costs.
- **Secondary:** component rank IC and top-1 excess; the overnight share of
  the daily signal; net Sharpe, maximum drawdown, annual turnover.

**Population & unit of analysis:**

- **Unit:** stock-day decision; a single-name top-1 book per component.
- **Universe:** the union of S&P 500 PIT and Nasdaq-100 current membership
  (NDX is a look-ahead upper bound), the same panel as the prior daily study.
- **Period:** daily decisions 2015-01-01 → 2026-11-27; holdout
  2025-11-01 → 2026-11-27.
- **Signal:** the existing daily adaptive Kalman, same 40 features (30
  price/volume + 10 GICS sector dummies) as the prior daily arm, same q/r
  constants, ranked by μ/σ²; only the label and feature timing change by
  component.

**Key variables (operationalized):**

- **Labels and execution:**
  - **Overnight:** `adj_open[t+1] / adj_close[t] − 1`; features through
    **close t−1** (lagged; no same-close look-ahead); enter at close t
    (market-on-close), exit at open t+1.
  - **Intraday:** `adj_close[t+1] / adj_open[t+1] − 1`; features at close t;
    enter at open t+1, exit at close t+1.
  - **Combined (reference):** the current daily open-to-open arm: features at
    close t, entry open t+1, exit open t+2, label
    `adj_open[t+2] / adj_open[t+1] − 1`.
- **Outcome (primary):** net CAGR at 5.4 bps per side, 252-day annualization;
  one round trip per daily component trade. The overnight arm reports a
  close-auction slippage sensitivity (an extra 5 bps on the close side) and is
  labeled accordingly.
- **Predictor / exposure:** label component (overnight vs intraday vs
  combined), with feature timing matched to the component. No feature-set,
  label-horizon, or q/r change.
- **Covariates / controls:** identical universe, 40 features, state constants
  (`ALPHA=0.05`, `Q0`, `R0`, `P0`, q/r bounds), period, and 5.4 bps per-side
  cost across components; the weekly 5-day arm on the same panel and cost is
  the benchmark.
- **State timing:** each component's state is updated only with labels whose
  exit is at or before the component's entry time. The overnight state at
  close t uses overnight labels through open t; the intraday state at open
  t+1 uses intraday labels through close t.

**What counts as an answer:** H1 is supported only if the better component
beats the weekly benchmark on full-sample **and** holdout net CAGR, the
full-sample paired stationary-bootstrap 95% CI lower bound is > 0, and Sharpe
does not fall by more than 0.10 while maximum drawdown does not worsen by more
than 5 percentage points. Otherwise the decision is no adoption. Component IC
and top-1 excess are reported as mechanism regardless.

**Scope & exclusions:**

- Out of scope: q/r frequency calibration, feature-set changes,
  hysteresis/minimum holds, sector models, intraday data, execution-bridge
  changes. These are separate investigations.
- The overnight arm depends on close-auction execution; report the slippage
  sensitivity and label it an execution assumption.
- Low power (the in-house MDE is about 60 pp/yr) and the high beat-weekly bar
  remain binding; a null is informative about this daily signal, not proof
  that no daily edge exists.

**Open questions for prior-work survey:**

- Overnight/intraday return decomposition in US large caps.
- Close-auction execution costs and the same-close look-ahead boundary.
- Short-term reversal vs continuation signs in large caps.
- Label timing and state-update frequency effects.

## Prior-work evidence (from the 2026-12-08 survey)

- **Overnight/intraday decomposition:** many strategies earn profits either
  entirely overnight or entirely intraday, often with opposite signs; overnight
  momentum's large-cap three-factor alpha is about 1.04%/month while the
  intraday component can be negative (Lou, Polk & Skouras 2019). A
  close-to-close label can therefore sum to near zero even when each component
  is predictable (Bogousslavsky 2021; Heston, Korajczyk & Sadka 2010).
- **Daily reversal:** short-term reversal is concentrated in illiquid,
  high-turnover, small-cap names; in US large caps the 1-day sign can be
  continuation (Medhat & Schmeling 2022), and reversal fails value-weighted
  replication (Hou, Xue & Zhang 2020).
- **Microstructure noise:** bid-ask bounce and nonsynchronous prices bias daily
  returns and autocorrelations (Roll 1984; Blume & Stambaugh 1983; Lo &
  MacKinlay 1990); the in-house daily top-1 excess (~1 bp/day) is inside a
  large-cap spread.
- **Frequency calibration:** process variance scales with calendar time
  (`Q = q Δ`; `δ_daily = δ_weekly^(1/5)`); this study holds q/r fixed, so the
  daily over-adaptation remains a stated limitation (Särkkä 2013; West &
  Harrison 1997).
- **Prior in-house effect sizes:** daily 1-day net −15.1% (SR −0.199) vs weekly
  +43.1% (SR 1.032); daily top-1 excess +1.04 bp/day (t 0.24); weekly top-1
  excess +0.742%/week (t 3.3); MDE ~60 pp/yr.
- **Relation:** no in-house overnight/intraday split exists. This study
  isolates the label component, unlike the prior daily-vs-weekly test, which
  bundled the label, frequency and holding period.

**Key citations.** Lou, Polk & Skouras (2019), *JFE* 134(1):192–213,
doi:10.1016/j.jfineco.2019.03.011. Bogousslavsky (2021), *JFE*
141(1):172–194, doi:10.1016/j.jfineco.2020.07.020. Heston, Korajczyk & Sadka
(2010), *JF* 65(4):1369–1407, doi:10.1111/j.1540-6261.2010.01573.x. Medhat &
Schmeling (2022), *RFS* 35(3):1480–1526, doi:10.1093/rfs/hhab055. Hou, Xue &
Zhang (2020), *RFS* 33(5):2019–2133, doi:10.1093/rfs/hhy131. Roll (1984), *JF*
39(4):1127–1139, doi:10.1111/j.1540-6261.1984.tb03897.x. Blume & Stambaugh
(1983), *JFE* 12(3):387–404, doi:10.1016/0304-405X(83)90056-9. Lo & MacKinlay
(1990), *J Econometrics* 45(1–2):181–211, doi:10.1016/0304-4076(90)90098-E.
Särkkä (2013), *Bayesian Filtering and Smoothing*, CUP. West & Harrison
(1997), *Bayesian Forecasting and Dynamic Models*, 2nd ed., Springer.

