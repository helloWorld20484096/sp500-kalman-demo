# Daily-frequency Kalman with a minimum hold and cost-based hysteresis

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

