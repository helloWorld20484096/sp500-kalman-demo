# Close-based stop-loss on the weekly Kalman top-1: analysis plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with
> `science-superpowers:preregistering-analysis` BEFORE execution. Then use
> `science-superpowers:subagent-driven-analysis` (recommended) or
> `science-superpowers:executing-analysis` to run it step-by-step. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Question:** Does the weekly Kalman top-1 with a close-based stop-loss at
μ − 1.5σ (z_sl primary 1.5; 1.0/2.0 sensitivities), no take-profit, exit at
the next open, cash until the next weekly rebalance, and a one-week maximum
hold improve Sharpe and/or max drawdown without a materially lower net CAGR
versus the fixed weekly top-1?

**Design:** Observational, longitudinal; the stop arm and the fixed weekly
benchmark are compared on the same weekly signal, universe, period and costs.
The stop changes only the intra-week exit path; the ranking is unchanged.

**Data:** `data/results/2026-12-07-daily-vs-weekly-kalman/weekly_panel.parquet`
(weekly cross-sections and labels), `adj_open.parquet`, `adj_close.parquet`,
`calendar.parquet`, `weekly_signal_dates.parquet` (daily price path and signal
dates); `data/derived/sp500_ndx_union_universe.parquet` for membership.
Period 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27. Unit: one
weekly top-1 position with a daily open/close path.

**Primary analysis:** Net daily-marked Sharpe and max drawdown of the
close-based stop arm (z_sl = 1.5) versus the fixed weekly top-1, at 5.4 bps per
side; net CAGR is the non-inferiority constraint.

**Decision rule:** The stop arm is adoptable only if, on both the full sample
and the holdout: (1) Sharpe improves by ≥ 0.05 **or** max drawdown improves by
≥ 5 pp, and (2) net CAGR is no more than 5 pp below the fixed weekly benchmark.
Otherwise no adoption.

---

## 0. Fixed conventions

- **Signal:** the audited weekly Kalman top-1; the stock-week's predicted μ
  (5-day return) and predictive σ = sqrt(predictive variance) at the signal
  date. The ranking and the state timing are unchanged.
- **Entry:** next trading-day open after the weekly signal (`adj_open`).
- **Stop level:** `SL = entry_price × (1 + μ − z_sl·σ)` with z_sl = 1.5.
  Levels reset at every weekly entry and at a same-name hold-through.
- **Trigger:** each held day, check the adjusted close; if `close ≤ SL`, exit
  at the next day's open. The exit price is the next open (not the SL level).
  If the next open is below the SL, the gap is realized in the open price.
- **After a stop:** cash until the next weekly entry; no intra-week re-entry.
- **Maximum hold:** exit at the next weekly entry open. If the next week's
  top-1 is the same name, hold through (no round trip) and reset the stop to
  the new week's levels at the current open.
- **No take-profit.**
- **Costs:** 5.4 bps per side on every buy and sell; 0/10/20 bps sensitivity;
  +5 bps slippage on stop exits as a secondary check.
- **Daily marking:** both arms are daily-marked open-to-open; a held name earns
  `adj_open[t+1]/adj_open[t] − 1`; cash earns 0. Trade costs are charged on the
  day of the trade. 252-day annualization.
- **Benchmark:** the fixed weekly top-1 with the audited continuous-hold
  turnover (0 on a hold, 1 on first entry, 2 on a switch).
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
  `20261208`; HAC `L=10`; MDE from the realized difference series.
- **Multiplicity:** one confirmatory z (1.5); z ∈ {1.0, 2.0} and all other
  variants are secondary/exploratory. The full z surface is reported.

---

## Task 1: Build the weekly signal table (top-1 with μ and σ)

**Artifacts:**
- Create: `analysis/weekly_tpsl_signals.py`
- Reads: `data/results/2026-12-07-daily-vs-weekly-kalman/weekly_panel.parquet`,
  `weekly_signal_dates.parquet`, `calendar.parquet`
- Writes: `data/derived/weekly_tpsl/signals.parquet`

- [ ] **Step 1: Replay the audited weekly state and record the top-1 μ/σ**

Reuse the `replay_weekly` timing from
`analysis/daily_vs_weekly_kalman_study.py:136-199`. At each signal date,
compute the cross-section, use `score_state` (mu, var, score), pick the
argmax score, and record `signal_date, ticker, mu, sigma=sqrt(var), score,
entry_date, exit_date, last_label_date, last_label_exit_date`.

- [ ] **Step 2: Validate against the prior weekly signal**

The top-1 ticker and signal dates must match
`data/results/2026-12-07-daily-vs-weekly-kalman/weekly_predictions.parquet`
exactly; if any date or ticker differs, stop and report the first mismatch.
Assert `last_label_exit_date <= entry_date` for every row, one row per signal
date, and no NaN μ/σ.

- [ ] **Step 3: Commit**

Commit the signal builder and the validation output.

---

## Task 2: Build the daily path and the stop backtest engine

**Artifacts:**
- Create: `analysis/weekly_tpsl_study.py` (engine section)
- Reads: `adj_open.parquet`, `adj_close.parquet`, `calendar.parquet`,
  `signals.parquet`
- Writes: `data/results/2026-12-08-dynamic-tpsl/stop_path.parquet`

- [ ] **Step 1: Implement the stop engine**

For each week:
1. If the top-1 differs from the prior week's holding (or the prior week was
   stopped), sell at the entry open and buy the new top-1 at the same open
   (turnover 2; first entry turnover 1).
2. If the same name and not stopped, hold through (turnover 0) and reset the
   stop to the new week's `μ − 1.5σ` at the current open.
3. Set `SL = entry_price × (1 + μ − 1.5σ)`.
4. For each held day after the entry, if `adj_close[t] ≤ SL`, exit at
   `adj_open[t+1]`; from then to the next weekly entry, hold cash.
5. At the next weekly entry open, exit (if still held) at the open.

Record per day: held ticker or cash, gross return, turnover, stop flag,
close-vs-SL gap, and whether the next open gapped below the SL.

- [ ] **Step 2: Validate on synthetic paths (mandatory)**

Generate synthetic daily paths with known stop triggers:
- a path that never approaches SL: the engine must hold the full week and
  match the benchmark;
- a path that closes below SL on day 2: the engine must exit at day-3 open and
  hold cash to the next weekly entry;
- a path that closes below SL but the next open gaps down: the gap must be
  realized in the exit price;
- a same-name next week: no round trip and the stop resets.
Assert the trades, cash days, turnover and costs match the hand-computed
values. If any check fails, stop and report.

- [ ] **Step 3: Commit**

---

## Task 3: Run the stop arm and the benchmark

**Artifacts:**
- Create: `analysis/weekly_tpsl_study.py` (run section)
- Writes: `.../stop_returns.parquet`, `.../metrics.json`

- [ ] **Step 1: Run the primary z_sl = 1.5**

Build the daily-marked net return series at 0/5.4/10/20 bps; the benchmark is
the prior `weekly_returns.parquet` daily-marked series. Align on common dates.

- [ ] **Step 2: Metrics**

CAGR, Sharpe, max drawdown, volatility, turnover, time in cash, stop-exit
counts, and the share of stop exits where the next open gapped below SL. Full
and holdout.

- [ ] **Step 3: Validate**

The benchmark metrics must match the prior weekly daily-marked metrics within
rounding (`CAGR 43.11%`, `Sharpe 1.032`, `MDD −57.4%`). The stop arm's return
series must be one row per trading day, with cash days 0 gross. Assert the
cost accounting: each buy/sell side charged once.

- [ ] **Step 4: Commit**

---

## Task 4: Inference and decision

**Artifacts:**
- Create: `analysis/weekly_tpsl_study.py` (inference section)
- Writes: `.../bootstrap.json`, `.../decision.json`

- [ ] **Step 1: Paired bootstrap**

Stop vs weekly for ΔCAGR, ΔSharpe and ΔMDD, full and holdout; HAC `L=10`;
MDE. Report the Sharpe/MDD differences with bootstrap intervals.

- [ ] **Step 2: Apply the decision rule**

The stop arm is adoptable iff, on both full and holdout:
1. `ΔSharpe ≥ 0.05` **or** `ΔMDD ≥ 0.05` (MDD improvement, i.e., less
   negative);
2. `ΔCAGR ≥ −0.05` (no more than 5 pp below weekly).

Otherwise no adoption. The exact rule is frozen in pre-registration.

- [ ] **Step 3: Commit**

---

## Task 5: Robustness and confounds

**Artifacts:**
- Create: `analysis/weekly_tpsl_robust.py`
- Writes: `.../robustness.json`

- [ ] **Step 1: z surface**

Run z_sl ∈ {1.0, 1.5, 2.0}; report all metrics; the primary is 1.5. Do not
select the best z.

- [ ] **Step 2: Intraday-touch variant**

Using the adjusted high/low, trigger if the low touches the SL; exit the next
open; report as a robustness note. This is the higher-whipsaw variant from the
prior work.

- [ ] **Step 3: Gap and slippage**

Report the share of stop exits with a gap below SL; add +5 bps on stop exits;
report.

- [ ] **Step 4: σ calibration diagnostic**

Compare the realized 5-day (entry-to-exit-open) return distribution of the
top-1 to the predicted μ and σ; report the stop-trigger rate, the realized
return at the trigger, and the share of weeks where the stop triggered but
the 5-day return would have been positive (whipsaw). State the calibration
limitation: the predictive σ is the model's return uncertainty, not realized
volatility.

- [ ] **Step 5: Cost sensitivity**

0/10/20 bps; break-even cost; one-sided monthly turnover.

- [ ] **Step 6: Multiple-testing note**

Report the full z surface and the primary's bootstrap; no post-hoc z
selection. A deflated-Sharpe/PBO calculation is optional; state if omitted.

- [ ] **Step 7: Commit**

---

## Task 6: Figures and report

**Artifacts:**
- Create: `analysis/weekly_tpsl_figures.py`
- Create: `docs/science-superpowers/reports/2026-12-08-dynamic-tpsl.md`
- Writes: `.../figures/`

- [ ] **Step 1: Figures**

Equity curves (stop vs weekly) full/holdout; drawdown paths; z-surface
Sharpe/CAGR/MDD; stop-exit markers; time in cash.

- [ ] **Step 2: Report**

Bottom line, confirmatory result, mechanism (stop exits, cash drag, gap),
robustness, limitations, deviation log, reproducibility.

- [ ] **Step 3: Commit**

---

## Task 7: Pre-registration gate

- [ ] **Step 1: Freeze**

Invoke `science-superpowers:preregistering-analysis`; freeze the close-based
stop at z_sl=1.5, no take-profit, cash-to-next-week, costs, daily-marked
metrics, the Sharpe/MDD + CAGR-tolerance decision rule, bootstrap settings,
and the z/intraday/cost robustness. Execute only after the freeze.

---

## Researcher degrees of freedom closed

- z_sl primary, stop levels, close trigger, next-open exit, gap treatment.
- No take-profit; cash-to-next-week; same-name hold-through and stop reset.
- Weekly signal/μ/σ source and state timing.
- Universe, period, costs, daily marking, annualization.
- Decision rule and tolerances.
- Robustness set and the no-post-hoc-z-selection rule.

## Known limitations accepted

- The predictive σ is the model's return uncertainty, not realized volatility;
  the stop may trigger at the wrong frequency.
- The close trigger acts one day late; intraday-touch is a robustness note.
- Delisting/survivorship and NDX current membership remain as in the prior
  weekly study.
- Low power (~60 pp/yr MDE); the risk bar is a practical rule, not a
  significance test.
- Same-name hold-through means a "one-week maximum hold" is a weekly review,
  not a forced close.
