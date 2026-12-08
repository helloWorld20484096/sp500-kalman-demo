# Overnight vs intraday daily Kalman: analysis plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with
> `science-superpowers:preregistering-analysis` BEFORE execution. Then use
> `science-superpowers:subagent-driven-analysis` (recommended) or
> `science-superpowers:executing-analysis` to run it step-by-step. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Question:** In the union daily Kalman model, does trading the overnight
(close-to-open) or intraday (open-to-close) component separately beat the
weekly 5-day open-to-open benchmark on net CAGR at 5.4 bps/side, and which
component carries the daily predictability?

**Design:** Observational, longitudinal cross-sectional prediction. Three
daily component books (overnight, intraday, combined open-to-open reference)
are compared with the weekly 5-day benchmark on the same universe, period and
costs. Component rank IC and top-1 excess are the mechanism diagnostics.

**Data:** `data/derived/sp500_ndx_union_prices.parquet` (open, close,
adj_close), `data/derived/sp500_price_features_ndx_union.parquet` (30
features at the daily close), `data/derived/sp500_ndx_union_universe.parquet`
(daily membership). Daily 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
2026-11-27. Unit: stock-day.

**Primary analysis:** Net CAGR of the single-name overnight top-1 book versus
the weekly 5-day benchmark, at 5.4 bps/side, full sample and holdout.

**Decision rule:** The confirmatory family is two tests (overnight vs weekly,
intraday vs weekly). A component is adoptable only if it beats weekly on
full-sample **and** holdout net CAGR, the full-sample paired stationary
bootstrap one-sided 97.5% lower bound (Šidák for two tests) is > 0, and
Sharpe/drawdown tolerances hold. The **pre-specified primary is overnight**
(prior evidence: overnight momentum carries large-cap alpha); intraday is the
second confirmatory test. If only intraday passes, it is reported as a
secondary finding requiring replication. The "better component" label is
descriptive and does not by itself justify a switch.

---

## 0. Fixed conventions

- **Labels and timing** (entry/exit at the stated prices; no same-close
  look-ahead):
  - **Overnight:** label `adj_open[t+1]/adj_close[t] − 1`; features through
    **close t−1**; enter at close t (MOC), exit at open t+1. The state at close
    t is updated only with overnight labels whose exit (open) ≤ close t; the
    most recent is close t−1 → open t, paired with features through close t−2.
  - **Intraday:** label `adj_close[t+1]/adj_open[t+1] − 1`; features at close
    t; enter at open t+1, exit at close t+1. The state at open t+1 is updated
    only with intraday labels whose exit (close) ≤ open t+1; the most recent is
    open t → close t, paired with features through close t−1.
  - **Combined:** the current daily open-to-open arm: features at close t,
    entry open t+1, exit open t+2, label
    `adj_open[t+2]/adj_open[t+1] − 1`; reuse the audited daily replay.
- **Universe/cross-sections:** the union universe; eligible names with valid
  entry/exit prices and features; at least 50 names per daily cross-section for
  the pooled model (same gate as the prior daily study). No sector eligibility
  filter (that was the sector study).
- **Features/model:** the 40 `MODEL_FEATURES` (30 price/volume + 10 sector
  dummies), fillna 0.5; the adaptive Kalman
  with the fixed audited constants (`ALPHA=0.05`, `Q0=1e-6`, `R0=0.0025`,
  `P0=10.0`, same q/r bounds). No feature, label-horizon, or q/r tuning.
- **Portfolio:** single name, top-1 by μ/σ², equal full capital; turnover 2 on
  a switch, 1 on first entry, 0 on a hold.
- **Costs:** 5.4 bps per side = 10.8 bps round trip; sensitivities at 0, 10,
  20 bps/side. MOC slippage sensitivity: add 5 bps to each close-side
  execution (both arms have one close leg per round trip) and report it.
- **Annualization:** 252 trading days; the component return series has one
  observation per day (overnight or intraday), not a daily-marked weekly hold.
- **Benchmark:** the weekly 5-day open-to-open top-1 arm, daily-marked, same
  per-side cost and period (the 43.11% causal arm from the prior study).
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
  `20261208`, HAC `L=10`; MDE from the realized difference series.
- **Multiplicity:** two confirmatory tests (overnight, intraday); Šidák-adjusted
  one-sided α=0.025 each. All other arms/metrics/robustness are secondary or
  exploratory.
- **HARKing guard:** the overnight primary is fixed by prior work, not by the
  result; the "better component" comparison is descriptive.

---

## Task 1: Build the component panel

**Artifacts:**
- Create: `analysis/overnight_intraday_panel.py`
- Reads: `data/derived/sp500_ndx_union_prices.parquet`,
  `data/derived/sp500_price_features_ndx_union.parquet`,
  `data/derived/sp500_ndx_union_universe.parquet`
- Writes: `data/derived/overnight_intraday/panel.parquet`,
  `data/derived/overnight_intraday/calendar.parquet`,
  `data/derived/overnight_intraday/coverage.json`

- [ ] **Step 1: Build the daily price matrices and component labels**

```python
p = pd.read_parquet(PRICES, columns=["date","ticker","open","close","adj_close"])
p = p[(p.open > 0) & (p.close > 0) & p.adj_close.notna()]
p["adj_open"] = p.open * p.adj_close / p.close
op = p.pivot(index="date", columns="ticker", values="adj_open").sort_index()
cl = p.pivot(index="date", columns="ticker", values="adj_close").sort_index()
dates = pd.DatetimeIndex(op.index)
# overnight t -> t+1: op[t+1]/cl[t]-1 ; intraday: cl[t+1]/op[t+1]-1
overnight = op.shift(-1) / cl - 1.0
intraday = cl.shift(-1) / op.shift(-1) - 1.0
combined = op.shift(-2) / op.shift(-1) - 1.0
```

- [ ] **Step 2: Attach features and eligibility**

Merge the 40 features (30 price/volume + 10 dummies) on `(date, ticker)`. For the overnight arm, use the
feature row from the **previous trading day** (`shift(1)` within ticker); for
the intraday and combined arms, use the same-day close features. Merge
`in_universe`; require the entry/exit prices to be finite and the relevant
features to exist. Drop a name if its component label is NaN.

- [ ] **Step 3: Validate structure**

Run `python -m analysis.overnight_intraday_panel --check`. Expected: daily
dates 1996→2026; 40 features; the 1%/99% label quantiles are inside
[−0.5, 0.5] (extremes reported); the compounded identity
`(1 + open_to_open_{t+1→t+2}) = (1 + intraday_{t+1})(1 + overnight_{t+1})`
holds to 1e-10 on non-missing rows; no null entry/exit prices in eligible
rows; the cross-section size ≥50 per date; feature-date < entry-time for every
row. Assert the overnight features are lagged one trading day and the intraday
features are same-day close.

- [ ] **Step 4: Commit**

Commit the panel builder and the `--check` output.

---

## Task 2: Component replays and synthetic validation

**Artifacts:**
- Create: `analysis/overnight_intraday_study.py` (replay/diagnostic section)
- Reads: the panel
- Writes: `data/results/2026-12-08-overnight-intraday/{component}_predictions.parquet`

- [ ] **Step 1: Implement the two component replays**

Adapt the audited daily replay:

```python
# overnight: at close t, score with features through close t-1;
# update the state with the label close t-1 -> open t (exit <= close t)
# intraday: at open t+1, score with features at close t;
# update the state with the label open t -> close t (exit <= open t+1)
```

Each replay records the top-1 pick, μ, variance, score, feature_date,
entry_time, exit_time, and the last applied label's exit. Assert
`last_label_exit <= entry_time` and `feature_date < entry_time` (overnight)
or `feature_date < entry_time` (intraday).

- [ ] **Step 2: Synthetic validation (mandatory)**

Generate a synthetic daily panel with a known overnight-only or
intraday-only signal (e.g., one feature predicts the overnight label with a
known coefficient, zero intraday). Run both replays and confirm:
- the known component's rank IC is recovered (positive, near the true signal);
- the other component's IC is ~0;
- the no-lookahead assertions pass under a future-label perturbation;
- a null synthetic panel yields IC ~0.
If any check fails, stop and report.

Initial synthetic run (seed 20261208) passes all four checks: overnight IC
0.972, intraday IC −0.001, null overnight IC −0.009, no-lookahead true.
Artifact: `data/results/2026-12-08-overnight-intraday/validation_synthetic.json`.

- [ ] **Step 3: Commit**

---

## Task 3: Component diagnostics (mechanism)

**Artifacts:**
- Create: `analysis/overnight_intraday_study.py` (diagnostics section)
- Writes: `data/results/2026-12-08-overnight-intraday/diagnostics.json`

- [ ] **Step 1: Rank IC**

For each day, compute the Spearman correlation between score and the component
label across eligible names (overnight: score at close t, label close t →
open t+1; intraday: score at open t+1, label open t+1 → close t+1; combined:
the audited daily replay). Average over days; HAC `L=10` t-stat; report full
and holdout.

- [ ] **Step 2: Top-1 excess**

For each day, the top-1 component return minus the equal-weight eligible-
universe component return; mean and HAC t; full and holdout. Report the
overnight/intraday decomposition of the combined daily top-1.

- [ ] **Step 3: Validate**

Assert one IC per day and ≥50 names per cross-section; the top-1 ticker is the
argmax of the score; the label used is the component label, not the combined.

- [ ] **Step 4: Commit**

---

## Task 4: Component backtests and costs

**Artifacts:**
- Create: `analysis/overnight_intraday_study.py` (backtest section)
- Writes: `data/results/2026-12-08-overnight-intraday/returns.parquet`,
  `.../metrics.json`

- [ ] **Step 1: Overnight and intraday books**

Single-name top-1; hold from the component entry to exit; turnover 2/1/0;
net = component return − turnover × bps/1e4. Overnight entry at close t, exit
at open t+1; intraday entry at open t+1, exit at close t+1. The combined
reference uses the audited open-to-open daily engine.

- [ ] **Step 2: MOC slippage sensitivity**

Add 5 bps to each close-side execution (overnight entry; intraday exit) and
report the net metrics separately.

- [ ] **Step 3: Metrics**

CAGR, Sharpe, max drawdown, annual turnover, switch rate at 0/5.4/10/20 bps,
full and holdout. The weekly benchmark's metrics from the audited weekly arm.

- [ ] **Step 4: Validate**

Assert the component return series has one observation per trading day; the
first entry turnover is 1, a switch is 2, a hold is 0; the compounded identity
`(1 + open_to_open_{t+1→t+2}) = (1 + intraday_{t+1})(1 + overnight_{t+1})`
holds; no missing price silently filled without logging.

- [ ] **Step 5: Commit**

---

## Task 5: Inference and decision rule

**Artifacts:**
- Create: `analysis/overnight_intraday_study.py` (inference section)
- Writes: `.../bootstrap.json`, `.../decision.json`

- [ ] **Step 1: Paired bootstrap**

For overnight − weekly and intraday − weekly, align the component daily
returns with the daily-marked weekly returns on common dates; paired
stationary bootstrap (`B=10,000`, block 10, seed 20261208) for ΔCAGR and
ΔSharpe, full and holdout; HAC `L=10`; MDE.

- [ ] **Step 2: Apply the decision rule**

A component passes iff:
1. Δ full > 0 and the one-sided 97.5% bootstrap lower bound > 0 (Šidák for two
   tests);
2. Δ holdout > 0;
3. Sharpe_full(component) ≥ Sharpe_full(weekly) − 0.10;
4. MDD_full(component) ≥ MDD_full(weekly) − 0.05.

The overnight component is the pre-specified primary; intraday is the second
confirmatory test. If only intraday passes, label it secondary and requiring
replication. The "better component" comparison is descriptive.

- [ ] **Step 3: Commit**

---

## Task 6: Confounds and robustness

**Artifacts:**
- Create: `analysis/overnight_intraday_robust.py`
- Writes: `.../robustness.json`

- [ ] **Step 1: Microstructure noise**

Exclude the extreme 1% component returns (cross-sectional winsorization at
1%/99%) and rerun the IC/top-1 diagnostics; report whether the sign survives.
State that midquote/bid-to-bid data are unavailable; this is a partial check.

- [ ] **Step 2: MOC execution**

Report the overnight arm at +5 bps close-side slippage; compare with the
base. State the close-auction execution assumption.

- [ ] **Step 3: Cost sensitivity**

Report net at 0/5.4/10/20 bps/side and the break-even cost for each component;
report one-sided monthly turnover against the <50% net-survival region from
the prior work.

- [ ] **Step 4: Label-timing placebo**

Shift the overnight features by an additional day and rerun the overnight IC;
a large drop is expected. Report it as a timing-sensitivity check.

- [ ] **Step 5: Commit**

---

## Task 7: Figures and report

**Artifacts:**
- Create: `analysis/overnight_intraday_figures.py`
- Create: `docs/science-superpowers/reports/2026-12-08-overnight-intraday-split.md`
- Writes: `.../figures/`

- [ ] **Step 1: Figures**

Component IC by year; cumulative component and weekly equity curves; ΔCAGR
bootstrap distributions; overnight/intraday decomposition of the combined
daily top-1; turnover/cost curves.

- [ ] **Step 2: Report**

Bottom line, confirmatory result, mechanism (component IC/excess), robustness,
limitations (q/r fixed, MOC execution, microstructure, NDX, power), deviation
log, reproducibility.

- [ ] **Step 3: Commit**

---

## Task 8: Pre-registration gate

- [ ] **Step 1: Freeze**

Invoke `science-superpowers:preregistering-analysis`; freeze the two
components, the timing/execution rules, the overnight primary, the Šidák
correction, the costs, the decision rule, the bootstrap settings, and the
robustness checks. Execute only after the freeze.

---

## Researcher degrees of freedom closed

- Component labels and feature timings (overnight lagged; intraday same-day).
- Entry/exit prices and the MOC assumption.
- Eligible universe and the 50-name gate.
- Overnight primary, intraday secondary, Šidák correction.
- Primary metric, costs, annualization, bootstrap, seed, HAC.
- Decision rule and tolerances.
- Robustness checks.

## Known limitations accepted

- q/r constants are fixed; the daily filter over-adapts ~5× in calendar time.
- No midquote or bid-ask data; microstructure noise is only partially checked.
- MOC execution is an assumption; close-auction slippage is a sensitivity.
- NDX current membership and sector labels are look-ahead upper bounds.
- Low power (~60 pp MDE); a null is informative about the signal, not proof.
