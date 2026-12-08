# Dynamic TP/SL on the weekly Kalman top-1

**Research question:** Does the weekly Kalman top-1 with intra-week take-profit
and stop-loss levels at μ ± zσ (z_sl = 1, z_tp = 2), a maximum hold of one
week, and re-entry into the same top-1 at the next open after a trigger beat
the fixed weekly top-1 on net CAGR at 5.4 bps per side, on both the full sample
and the holdout?

**Background / motivation:** The fixed weekly top-1 is the only arm with a
proven edge (net CAGR 43.1%, Sharpe 1.032), but it switches the top-1 in 92.9%
of weeks. The daily-frequency levers failed because the daily signal is absent.
This study keeps the weekly signal and lets **risk-realized exits** decide the
holding path inside the week: exit on a large adverse or favorable move and
re-enter the same trend, bounded by a one-week maximum hold. It informs whether
dynamic intra-week risk control improves net performance over the fixed weekly
book.

**Hypotheses:**

- **H0:** the TP/SL arm's net top-1 CAGR minus the fixed weekly benchmark's net
  top-1 CAGR is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0, because exiting
  adverse moves and re-entering the same trend improves net CAGR.
- **Secondary:** net Sharpe, maximum drawdown, annual turnover, and the counts
  of take-profit and stop-loss exits. A gain only in drawdown or only in
  Sharpe does not count as improved performance for the adoption decision.

**Population & unit of analysis:**

- **Unit:** one weekly top-1 position with a daily price path; at most one name
  held at a time.
- **Universe:** S&P 500 PIT + Nasdaq-100 current membership (NDX is a
  look-ahead upper bound), the same union panel as the prior weekly study.
- **Period:** weekly entries from 2015-01-01 to 2026-11-27; holdout
  2025-11-01 to 2026-11-27.
- **Signal:** the audited weekly adaptive Kalman, top-1 by μ/σ², with each
  stock-week's predicted μ and predictive σ.

**Key variables (operationalized):**

- **Levels:** at entry, TP price = `entry_price × (1 + μ + 2σ)`, SL price =
  `entry_price × (1 + μ − σ)`, using the weekly signal's μ and predictive σ
  (return units). The levels are fixed until a trigger or the week's reset.
- **Trigger/execution:** each trading day, check the adjusted high/low against
  the levels. Gap first: if the open is beyond a level, fill at the open;
  otherwise fill at the touched level. If both levels are inside the day's
  range, assume the **stop-loss fired first** (conservative). Exit the whole
  position.
- **Re-entry:** at the next open after an exit, buy the **same weekly top-1**
  with the same weekly μ/σ offsets re-anchored to the new entry price. Repeat
  within the week.
- **Maximum hold:** exit at the next weekly entry open. If the new week's top-1
  is the same name, hold through (no round trip) and reset the levels to the
  new week's μ/σ at the current open.
- **Outcome (primary):** net CAGR at 5.4 bps per side, 252-day annualization.
  Every buy and sell is charged 5.4 bps; a max-hold exit and a same-name
  hold-through follow the same rule. Sensitivities at 0/10/20 bps and a +5 bps
  slippage on triggered exits.
- **Benchmark:** the fixed weekly top-1, five-day hold, same panel and per-side
  cost.
- **Covariates / controls:** identical weekly signal, features, state
  constants, universe, period and costs; no change to the ranking or the model.
- **Pre-specified sensitivities (reported, not decision-driving):** z pairs
  (1/1, 1.5/2.5, 2/2); costs 0/10/20 bps; +5 bps trigger slippage.

**What counts as an answer:** H1 is supported only if the TP/SL arm beats the
fixed weekly benchmark on full-sample **and** holdout net CAGR, the full-sample
paired stationary-bootstrap 95% CI lower bound is > 0, and Sharpe does not fall
by more than 0.10 while maximum drawdown does not worsen by more than 5
percentage points. Otherwise the decision is no adoption. Exact rules are
frozen in pre-registration.

**Scope & exclusions:**

- Out of scope: changing the weekly signal, features, q/r, or ranking; top-k
  re-entry (only the same top-1); daily re-ranking; shorting; sector models;
  execution-bridge changes.
- Risks: the take-profit may truncate the momentum tail that drives the weekly
  return; re-entries multiply costs; the predictive σ is the model's return
  uncertainty, not realized volatility, so the levels may trigger at the wrong
  frequency; intraday path ambiguity is resolved conservatively but is still an
  assumption; low power (the in-house MDE is about 60 pp/yr).

**Open questions for prior-work survey:**

- Stop-loss and take-profit evidence in momentum and long-only top-k books.
- Predictive-quantile stops (μ ± zσ) vs fixed or volatility-scaled levels.
- Intraday TP/SL backtest conventions, gap handling and same-day ambiguity.
- Re-entry after a stop or take-profit; turnover and cost impact.

