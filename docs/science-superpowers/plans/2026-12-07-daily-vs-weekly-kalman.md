# Daily vs weekly union Kalman top-1: Analysis Plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with science-superpowers:preregistering-analysis BEFORE execution. Then use science-superpowers:subagent-driven-analysis (recommended) or science-superpowers:executing-analysis to run it step-by-step. Steps use checkbox (`- [ ]`) syntax for tracking.

**Question:** Over 2015-01-02 through 2026-11-27, does a daily-updated union Kalman μ/σ² top-1 strategy with one-trading-day holds produce a higher net CAGR than the causal weekly version with five-trading-day holds, after per-side costs of 0, 5.4, 10 and 20 bps?

**Design:** Observational time-series backtest; paired comparison of two rebalancing frequencies on the same signal, universe and calendar. The treatment is the rebalance/holding frequency, including its causal state-update lag. No randomization.

**Data:** `data/derived/sp500_ndx_union_prices.parquet`, `data/derived/sp500_price_features_ndx_union.parquet`, `data/derived/sp500_ndx_union_universe.parquet`. Union of S&P 500 PIT members and current non-overlapping Nasdaq-100 names; 40 features; daily dates 1996-01-02..2026-11-27, with evaluation 2015-01-02..2026-11-27.

**Primary analysis:** Paired daily net log-return differential between the daily arm and the daily-marked weekly arm; net CAGR difference at 5.4 bps per side; stationary bootstrap 95% CI with common block indices.

**Decision rule:** Daily is better only if `ΔCAGR = CAGR_daily − CAGR_weekly` at 5.4 bps/side is positive, the 95% bootstrap lower bound is above zero, and `ΔCAGR` is also positive at 10 bps/side. Otherwise the weekly model remains the default. All secondary results are reported regardless of sign.

---

## Scope check

One investigation: daily vs weekly rebalancing of the same top-1 model. No top-k scan, no holding-period scan, no intraday/stop-loss overlay. Those are separate questions.

## Artifact and data flow

Raw/derived inputs are immutable:

```
data/derived/sp500_ndx_union_prices.parquet
data/derived/sp500_price_features_ndx_union.parquet
data/derived/sp500_ndx_union_universe.parquet
```

New artifacts (all under `data/results/2026-12-07-daily-vs-weekly-kalman/`):

```
daily_panel.parquet          # date, ticker, adj_open, adj_close, fwd1, in_universe, features
weekly_panel.parquet         # weekly signal date, ticker, fwd5, features
daily_predictions.parquet    # date, ticker, score, mu, var, valid, last_label_date
weekly_predictions.parquet   # signal_date, ticker, score, mu, var, valid, last_label_date
daily_returns.parquet        # date, arm, cost_bps, gross_ret, turnover, net_ret, net_log_ret
weekly_returns.parquet       # week, arm, cost_bps, gross_ret, turnover, net_ret, net_log_ret
bootstrap_results.json
cost_curve.json
diagnostics.json
robustness.json
results.json
validation.json
figures/equity_curves.png, cost_curve.png, drawdown.png, ic_decay.png
```

Scripts, one responsibility each:

```
analysis/daily_vs_weekly_kalman_panel.py   # load + validate + build daily/weekly panels
analysis/daily_vs_weekly_kalman_study.py   # model replay, returns, costs, metrics, inference
analysis/daily_vs_weekly_kalman_validate.py # synthetic recovery, null, lookahead, cost checks
```

The train/test split is fixed by calendar, not tuned:

- Warm-up: 1996-01-02..2014-12-31 (state estimation only; never evaluated).
- Evaluation: 2015-01-02..2026-11-27.
- Secondary consistency window: 2025-11-01..2026-11-27, descriptive only.

## Causal timing (the core design)

The published weekly `predictions()` updates the state after scoring with the same week's forward label, which is a one-week lookahead. The causal rules below are used for **both** arms.

Let `adj_open[t]` be the split/dividend-adjusted open.

### Daily arm
- Signal at close of trading day `t`.
- Entry at open `t+1`; exit at open `t+2`.
- Label `fwd1_t = adj_open[t+2] / adj_open[t+1] - 1`.
- The label `fwd1_t` is realized at open `t+2`.
- At signal `t`, the state may include `fwd1_s` only for `s <= t-2`.
- Implementation: at the start of day `t`, update the state with the cross-section at `t-2` and its `fwd1_{t-2}`; then score at `t`.
- If the pick is unchanged from `t-1`, hold; if changed, sell the old name and buy the new one at open `t+1`.

### Weekly arm
- Signal at the last trading day of ISO week `k` (usually Friday `d_k`).
- Entry at open `d_k+1` (Monday); exit at open `d_k+6` (Monday of the following week; five trading days).
- Label `fwd5_{d_k} = adj_open[d_k+6] / adj_open[d_k+1] - 1`.
- The next signal `d_{k+1}` occurs on Friday `d_k+5`, **before** the exit at `d_k+6`; the label is therefore not known at `d_{k+1}`.
- At signal `d_k`, the state may include `fwd5_{d_s}` only for `s <= k-2`.
- Implementation: at the start of week `k`, update the state with the weekly cross-section at `k-2` and its `fwd5`; then score at `d_k`.
- This two-week lag is causal, not a bug. It is the cost of a five-day hold with a five-day signal interval.

**Lookahead invariant:** for every prediction, record `last_label_date = max(release_date of labels in the state)`. Assert `last_label_date <= signal_date - 1 trading day` for the daily arm and `last_label_date <= d_k - 1 trading day` for the weekly arm. The update at `t` uses `t-2`; the release date of `fwd1_{t-2}` is open `t`, which is before close `t`. The weekly update uses `k-2`; the release date is the Monday before `d_k`. The invariant is checked in code and in a dedicated test.

## Confound and validity plan

| Confound / threat | Handling |
|---|---|
| Cost convention mismatch | Both arms charged **per side**: turnover 2.0 on a switch, 1.0 on first entry, 0 on hold; `cost = turnover * bps/1e4`. The published weekly per-switch number is context only. |
| Open-price premium | Primary execution is open-to-open for both arms. Pre-specified robustness: close-to-close execution for both arms. |
| Short-term reversal vs slow signal | Not adjusted; measured via IC(1/5/10/21d) and reported. It explains, not changes, the primary result. |
| Top-1 concentration and skew | Report largest-|d_t| influence and 1%/99% winsorized sensitivity; bootstrap max drawdown descriptively. |
| NDX current membership | Both arms share the upper-bound universe; absolute levels are not live-PIT. Acknowledged limitation. |
| Multiple testing | One primary contrast at 5.4 bps. Cost levels are one monotone curve, not four tests. No holding-period or top-k scan. Subperiods are descriptive. |
| Lookahead | Causal update invariant; published weekly reproduction as a known-result check; synthetic null validation. |
| Survivorship | S&P side is PIT; NDX side is current membership only. Upper bound, stated. |
| Exit-price filter lookahead | The top-1 is chosen among names with a valid `t+2` (daily) or `d+6` (weekly) exit price, matching the weekly study. This is a mild delisting/halt filter. Both arms share it; report excluded-name counts. Pre-specified entry-only robustness if runtime allows. |
| Evaluation-window mismatch | The last weekly signal with a valid 5-day label is 2026-11-20 (exit 2026-12-01); the daily arm can signal through 2026-11-27. Trim both arms to the common realized-return window ending 2026-12-01; report the excluded daily signal. |
| Low power | MDE reported; decision rule requires the lower bootstrap bound > 0; an inconclusive result is allowed and reported. |

## Power / sample size

The sample is fixed: ~2,800 trading days and ~620 weeks in 2015-2026. Using the paired daily log-return differential, the 80%-power minimum detectable annualized log-return difference is approximately

```
MDE_log_ann = 2.802 * 252 * SE(mean(d_t))
```

where `d_t` is the paired daily log-return difference. Prior work suggests 3-9 CAGR percentage points per year depending on cross-arm correlation. This is a low-power test; a small economic difference may be statistically indistinguishable from zero. The study proceeds as a pre-specified estimation plus decision rule, not a search for significance. The realized MDE is computed and reported after the primary run, not used to change the test.

## Tasks

### Task 1: Build and validate the daily panel

**Artifacts:**
- Create: `analysis/daily_vs_weekly_kalman_panel.py`
- Reads: prices, features, universe (immutable)
- Writes: `data/results/2026-12-07-daily-vs-weekly-kalman/daily_panel.parquet`

- [ ] **Step 1: Load and validate the inputs**

```python
import pandas as pd, numpy as np
from analysis import config
from analysis.sp500_price_features import MODEL_FEATURES

prices = pd.read_parquet(config.DERIVED / "sp500_ndx_union_prices.parquet",
                         columns=["date","ticker","open","close","adj_close"])
prices = prices[(prices["open"] > 0) & (prices["close"] > 0) &
                prices["adj_close"].notna()].copy()
prices["adj_open"] = prices["open"] * prices["adj_close"] / prices["close"]

features = pd.read_parquet(config.DERIVED / "sp500_price_features_ndx_union.parquet")
universe = pd.read_parquet(config.DERIVED / "sp500_ndx_union_universe.parquet")
```

Validation command:

```bash
.venv/bin/python -m analysis.daily_vs_weekly_kalman_panel --check
```

Expected: prices rows match the source schema (~5.9M), features columns include all 40 `MODEL_FEATURES`, dates span 1996-01-02..2026-11-27, no duplicate `(date, ticker)`, and no non-positive `adj_open` for rows used in signals.

- [ ] **Step 2: Build the adjusted-open matrix and forward labels**

```python
adj_open = prices.pivot(index="date", columns="ticker", values="adj_open").sort_index()
adj_close = prices.pivot(index="date", columns="ticker", values="adj_close").sort_index()
dates = pd.DatetimeIndex(adj_open.index)
fwd1 = adj_open.shift(-2) / adj_open.shift(-1) - 1.0   # signal t -> open t+1 .. t+2
```

- [ ] **Step 3: Merge features and universe into a long daily panel**

```python
panel = features.merge(
    universe[["date","ticker","in_universe"]], on=["date","ticker"], how="inner"
).merge(
    prices[["date","ticker","adj_open"]], on=["date","ticker"], how="inner"
)
stack = fwd1.stack(dropna=True).rename("fwd1").reset_index()
stack.columns = ["date","ticker","fwd1"]
panel = panel.merge(stack, on=["date","ticker"], how="left")
panel = panel[panel["date"].between("1996-01-02","2026-11-27")]
```

Validation: for 20 random `(date,ticker)` rows, recompute `fwd1` from raw prices and assert equality within 1e-10; assert no `fwd1` value is derived from a date after 2026-11-27.

- [ ] **Step 4: Save and commit**

```bash
python -m analysis.daily_vs_weekly_kalman_panel
git add analysis/daily_vs_weekly_kalman_panel.py
git commit -m "analysis: build daily/weekly Kalman panels"
```

### Task 2: Build the weekly panel with the causal labels

**Artifacts:**
- Update: `analysis/daily_vs_weekly_kalman_panel.py`
- Writes: `weekly_panel.parquet`

- [ ] **Step 1: Define the weekly signal dates**

```python
dser = pd.Series(dates, index=dates)
iso = dser.index.isocalendar()
key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
signal_dates = pd.DatetimeIndex(dser.groupby(key).max().sort_values().values)
pos = {d:i for i,d in enumerate(dates)}
signal_dates = [d for d in signal_dates if pos[d] + 6 < len(dates)]
```

- [ ] **Step 2: Label the five-day open-to-open return**

```python
i = np.array([pos[d] for d in signal_dates])
fwd5_matrix = adj_open.iloc[i + 6].to_numpy() / adj_open.iloc[i + 1].to_numpy() - 1.0
fwd5_long = (
    pd.DataFrame(fwd5_matrix, index=signal_dates, columns=adj_open.columns)
      .stack(dropna=True)
      .rename("fwd5")
      .reset_index()
)
fwd5_long.columns = ["date", "ticker", "fwd5"]
weekly = (
    features.merge(fwd5_long, on=["date", "ticker"], how="inner")
            .merge(universe[["date", "ticker", "in_universe"]],
                   on=["date", "ticker"], how="inner")
)
```

Validation: for 20 random weekly rows, recompute
`fwd5 = adj_open.loc[d+6, ticker] / adj_open.loc[d+1, ticker] - 1` and assert equality.

### Task 3: Implement the causal daily replay

**Artifacts:**
- Create: `analysis/daily_vs_weekly_kalman_study.py`
- Writes: `daily_predictions.parquet`

- [ ] **Step 1: Build per-date cross-sections**

```python
from analysis.adaptive_kalman import KFState, update_week

def cross_section(day: pd.DataFrame, feature_cols):
    day = day.dropna(subset=["fwd1"]).copy()          # valid 1-day label
    day = day[day["in_universe"]]
    X = np.column_stack([np.ones(len(day)),
                         day[feature_cols].fillna(0.5).to_numpy(float)])
    y = day["fwd1"].to_numpy(float)
    return day["ticker"].to_numpy(), X, y
```

Keep only dates with at least 50 names and finite labels. Store the cross-sections in a dict keyed by date.

- [ ] **Step 2: Replay the state with the two-day lag**

```python
state = KFState.initial(len(MODEL_FEATURES))
by_date = {d: cross_section(g, MODEL_FEATURES) for d, g in panel.groupby("date")}
records = []
for i, d in enumerate(dates):
    if i >= 2 and dates[i-2] in by_date:
        tickers_s, X_s, y_s = by_date[dates[i-2]]
        if len(y_s) >= 50:
            state, _ = update_week(state, X_s, y_s)
    if d < pd.Timestamp("2015-01-01") or d not in by_date:
        continue
    tickers, X, y = by_date[d]
    mu = X @ state.beta
    Pt = state.P + state.q * np.eye(state.P.shape[0])
    var = np.maximum(np.einsum("ij,jk,ik->i", X, Pt, X) + state.r, 1e-8)
    score = mu / var
    valid = np.isfinite(score) & np.isfinite(y)
    if not valid.any():
        continue
    j = int(np.argmax(np.where(valid, score, -np.inf)))
    records.append({
        "date": d, "ticker": tickers[j], "score": score[j],
        "mu": mu[j], "var": var[j], "fwd1": float(y[j]),
        "entry_date": dates[i + 1],
        "last_label_date": dates[i-2] if i >= 2 else pd.NaT,
    })
```

- [ ] **Step 3: Validate the lookahead invariant**

```python
assert all(r["last_label_date"] < r["date"] for r in records if pd.notna(r["last_label_date"]))
```

Also assert that for every record the state update count is `i-1` (or the number of available cross-sections before `i-1`), and that no label from `>= d` is used.

- [ ] **Step 4: Save**

```python
pd.DataFrame(records).to_parquet(RESULTS / "daily_predictions.parquet", index=False)
```

### Task 4: Implement the causal weekly replay

**Artifacts:**
- Update: `analysis/daily_vs_weekly_kalman_study.py`
- Writes: `weekly_predictions.parquet`

- [ ] **Step 1: Build weekly cross-sections**

At each signal date `d_k`, use the features and `fwd5` rows; require at least 50 names.

- [ ] **Step 2: Replay with the two-week lag**

```python
state = KFState.initial(len(MODEL_FEATURES))
records = []
for k, d in enumerate(signal_dates):
    if k >= 2 and signal_dates[k-2] in weekly_by_date:
        tickers_s, X_s, y_s = weekly_by_date[signal_dates[k-2]]
        if len(y_s) >= 50:
            state, _ = update_week(state, X_s, y_s)
    if d < pd.Timestamp("2015-01-01") or d not in weekly_by_date:
        continue
    tickers, X, y = weekly_by_date[d]
    mu = X @ state.beta
    Pt = state.P + state.q * np.eye(state.P.shape[0])
    var = np.maximum(np.einsum("ij,jk,ik->i", X, Pt, X) + state.r, 1e-8)
    score = mu / var
    valid = np.isfinite(score) & np.isfinite(y)
    if not valid.any():
        continue
    j = int(np.argmax(np.where(valid, score, -np.inf)))
    records.append({
        "signal_date": d, "ticker": tickers[j],
        "score": score[j], "mu": mu[j], "var": var[j],
        "fwd5": float(y[j]),
        "entry_date": dates[pos[d] + 1],
        "exit_date": dates[pos[d] + 6],
        "last_label_date": signal_dates[k-2] if k >= 2 else pd.NaT,
    })
```

- [ ] **Step 3: Validate**

Assert `last_label_date < d` for every prediction; assert `last_label_date == signal_dates[k-2]`; assert no weekly label with exit after `d` is in the state.

### Task 5: Build daily return series, turnover, and costs

**Artifacts:**
- Update: `analysis/daily_vs_weekly_kalman_study.py`
- Writes: `daily_returns.parquet`, `weekly_returns.parquet`

- [ ] **Step 1: Daily arm returns**

For each daily prediction at `t`, the trade return is `fwd1_t` for the picked ticker; align it to the entry day `t+1`.

```python
COSTS = [0.0, 5.4, 10.0, 20.0]
rows = []
prev = None
for r in daily_records:
    ticker = r["ticker"]
    turnover = 0.0 if prev == ticker else (1.0 if prev is None else 2.0)
    gross = float(r["fwd1"])
    for bps in COSTS:
        net = gross - turnover * bps / 1e4
        rows.append({
            "date": r["entry_date"], "arm": "daily", "cost_bps": bps,
            "gross_ret": gross, "turnover": turnover,
            "net_ret": net, "net_log_ret": np.log1p(net),
        })
    prev = ticker
daily_returns = pd.DataFrame(rows)
```

- [ ] **Step 2: Weekly arm daily-marked returns**

For each week `k`, hold the weekly pick for the five intervals `d_k+1..d_k+5`; the daily gross return on interval `i` is `adj_open[i+1]/adj_open[i]-1` for the pick. Charge the switch cost on the first interval of the week: turnover 2.0 on a switch, 1.0 on the first entry, 0 on a hold. This produces one daily return per trading day for the weekly arm.

```python
rows = []
prev_week_pick = None
for k, d in enumerate(weekly_signal_dates):
    pick = weekly_pick_by_signal.get(d)
    if pick is None:
        continue
    turnover = 0.0 if pick == prev_week_pick else (1.0 if prev_week_pick is None else 2.0)
    i0 = pos[d] + 1
    for j in range(5):
        day, nxt = dates[i0 + j], dates[i0 + j + 1]
        gross = float(adj_open.loc[nxt, pick] / adj_open.loc[day, pick] - 1.0)
        for bps in COSTS:
            net = gross - (turnover if j == 0 else 0.0) * bps / 1e4
            rows.append({
                "date": day, "arm": "weekly", "cost_bps": bps,
                "gross_ret": gross,
                "turnover": turnover if j == 0 else 0.0,
                "net_ret": net, "net_log_ret": np.log1p(net),
            })
    prev_week_pick = pick
weekly_returns = pd.DataFrame(rows)
```

- [ ] **Step 3: Trim to the common realized-return window**

The last weekly signal with a valid five-day label is 2026-11-20 (exit 2026-12-01); the daily arm can signal through 2026-11-27. Trim both daily series to `min(weekly_returns.date.max(), daily_returns.date.max())` and report the excluded daily signal(s).

```python
common_end = min(weekly_returns["date"].max(), daily_returns["date"].max())
daily_returns = daily_returns[daily_returns["date"] <= common_end]
weekly_returns = weekly_returns[weekly_returns["date"] <= common_end]
```

- [ ] **Step 4: Validate cost accounting**

On a hand-built 3-pick sequence (pick A, A, B), assert the costs are `1*bps` (first entry), `0` (hold), `2*bps` (switch); assert the annualized turnover equals `sum(turnover)/years`.

- [ ] **Step 5: Validate weekly consistency**

For a sample week, assert the product of the five daily gross returns equals `adj_open[d_k+6]/adj_open[d_k+1]`; assert the daily-marked weekly CAGR is within 0.2 pp of the weekly-compounded CAGR at the same cost.

### Task 6: Reproduce the published weekly result (pipeline known-result check)

**Artifacts:**
- Read: `analysis/ndx_union_kalman_study.py`
- Writes: a `published_reproduction` block in `validation.json`

- [ ] **Step 1: Run the existing non-causal weekly study**

Run the existing `analysis.ndx_union_kalman_study.main()` (or its `predictions`/`backtest` functions) on the same data and confirm:

```
k=1 full: CAGR 0.5098, Sharpe 1.146, max_dd -0.5651, avg_turnover 0.9308
```

within 1e-3 if the inputs are byte-identical. If the current data has been
refreshed since the published JSON, report the difference (target < 0.5 pp
CAGR) and reconcile; do not proceed until the difference is explained.

- [ ] **Step 2: Run the causal weekly arm and quantify the lookahead difference**

Report the causal weekly CAGR/Sharpe/MDD/turnover next to the published non-causal result. This difference is a prior-work finding, not the daily-vs-weekly answer.

### Task 7: Metrics and the cost curve

**Artifacts:**
- Update: `analysis/daily_vs_weekly_kalman_study.py`
- Writes: `cost_curve.json`, `results.json`

- [ ] **Step 1: Compute the metrics**

For each arm and each `bps` in `[0, 5.4, 10, 20]`:

```python
cagr = (final_equity) ** (252 / n_days) - 1
sharpe = mean(net_ret) / std(net_ret, ddof=1) * sqrt(252)
max_dd = (equity / equity.cummax() - 1).min()
avg_turnover = mean(turnover)
switch_rate = mean(turnover > 0)
```

The primary point estimate uses the **daily-marked CAGR for both arms** so it
matches the bootstrap estimand. Report the natural-frequency CAGRs (daily 252,
weekly 52) and the weekly-compounded CAGR as consistency context; if the
daily-marked and weekly-compounded weekly CAGRs differ by more than 0.2 pp,
investigate the cost-timing/compounding difference before proceeding.

- [ ] **Step 2: Compute the break-even cost**

Interpolate the per-side cost where `CAGR_daily(bps) - CAGR_weekly(bps) = 0` across the four cost levels. If no crossing is inside `[0,20]`, report `outside_grid`.

### Task 8: Primary inference

**Artifacts:**
- Update: `analysis/daily_vs_weekly_kalman_study.py`
- Writes: `bootstrap_results.json`

- [ ] **Step 1: Build the joint daily net log-return matrix**

Align both arms on the same daily calendar; for each cost level, compute `log(1+net_ret)`. The matrix is `T x (2 arms x 4 costs)`.

- [ ] **Step 2: Stationary bootstrap with common block indices**

```python
def stationary_bootstrap_indices(T, mean_block, rng):
    p = 1.0 / mean_block
    idx = np.empty(T, dtype=int)
    idx[0] = rng.integers(T)
    for t in range(1, T):
        if rng.random() < p:
            idx[t] = rng.integers(T)
        else:
            idx[t] = (idx[t - 1] + 1) % T
    return idx

rng = np.random.default_rng(20261207)
B = 10_000
mean_block = 10  # trading days
delta = np.empty((B, len(COSTS)))
for b in range(B):
    idx = stationary_bootstrap_indices(len(log_ret), mean_block, rng)
    sample = log_ret[idx]  # T x (2 arms x 4 costs)
    mu_d = sample[:, daily_cols].mean(axis=0)
    mu_w = sample[:, weekly_cols].mean(axis=0)
    cagr_d = np.exp(mu_d * 252) - 1
    cagr_w = np.exp(mu_w * 252) - 1
    delta[b] = cagr_d - cagr_w
```

- [ ] **Step 3: Extract the 95% percentile intervals**

Primary: `delta[:, cost_index(5.4)]`. Secondary: all cost levels. Report the point estimate, lower/upper bounds, and the fraction of replicates with `delta > 0`.

- [ ] **Step 4: Break-even cost and its bootstrap interval**

For each replicate `b`, interpolate the per-side cost where `delta[b](c) = 0`
across the four cost levels; take the 2.5/97.5 percentiles. If a replicate has
no crossing inside `[0,20]`, mark it `outside_grid` and report the fraction.

```python
c_star = np.full(B, np.nan)
for b in range(B):
    y = delta[b]
    for j in range(len(COSTS) - 1):
        if (y[j] >= 0) != (y[j + 1] >= 0):
            c_star[b] = np.interp(0, [y[j], y[j + 1]], [COSTS[j], COSTS[j + 1]])
            break
ci = np.nanpercentile(c_star, [2.5, 97.5])
```

- [ ] **Step 5: HAC cross-check and realized MDE**

Run Bartlett/Newey-West on `d_t = log(1+r_daily_t) - log(1+r_weekly_t)` at
5.4 bps, fixed `L=10`; report the t-statistic and sensitivity `L=5,20,40`.
Compute the realized 80%-power MDE:

```python
def hac_se(x, L):
    x = np.asarray(x, dtype=float)
    n = len(x)
    xc = x - x.mean()
    gamma0 = float(np.dot(xc, xc) / n)
    s = gamma0
    for k in range(1, L + 1):
        gk = float(np.dot(xc[k:], xc[:-k]) / n)
        s += 2.0 * (1.0 - k / (L + 1)) * gk
    return float(np.sqrt(max(s, 1e-12) / n))

se = hac_se(d_5p4, L=10)
mde_log_ann = 2.802 * 252 * se
mde_cagr_pp = (1 + cagr_weekly_5p4) * mde_log_ann * 100
```

- [ ] **Step 6: Sharpe difference (secondary)**

Ledoit-Wolf studentized circular block bootstrap on the same daily grid;
`B=10,000`, block 10. Report descriptively.

- [ ] **Step 7: Influence and winsorized sensitivity**

Report the largest `|d_t|` dates and recompute the mean difference after
winsorizing `d_t` at 1%/99%.

### Task 9: Diagnostics

**Artifacts:**
- Writes: `diagnostics.json`

- [ ] **Step 1: Top-1 persistence and turnover**

For each arm: fraction of signals where the pick equals the prior pick, average holding run length, average switch rate, annualized turnover.

- [ ] **Step 2: Cross-sectional IC**

For each day, compute Spearman rank correlation between the μ/σ² score and the forward return at horizons 1, 5, 10 and 21 trading days. Use non-overlapping returns for each horizon where possible; for overlapping windows, report HAC t with lag `>= horizon`. This is descriptive.

- [ ] **Step 3: Validate IC on synthetic data**

On a synthetic panel with a known linear signal, the 1-day IC must be positive; on a null panel, the mean IC must be approximately zero (within 2 standard errors).

### Task 10: Robustness checks (pre-specified, all reported)

**Artifacts:**
- Writes: `robustness.json`

- [ ] **Step 1: Close-to-close execution**

Repeat the primary comparison with close-to-close labels for both arms: signal at close `t`, enter at close `t+1`, exit at close `t+2` (daily) or `t+6` (weekly). Report ΔCAGR and CI at 5.4 bps.

- [ ] **Step 2: Weekly aggregation**

Aggregate the daily arm's daily net returns to non-overlapping Monday-to-Monday weekly returns; aggregate the weekly arm's daily-marked series the same way. Recompute ΔCAGR and the paired weekly bootstrap (block 4 weeks, B=10,000). If the weekly return is the exact five-day compound, the point estimate should match the daily-marked estimate; report any discrepancy.

- [ ] **Step 3: Winsorized primary**

Recompute the primary ΔCAGR after winsorizing the daily net log returns at 1%/99%. Report.

### Task 11: Synthetic pipeline validation

**Artifacts:**
- Create: `analysis/daily_vs_weekly_kalman_validate.py`
- Writes: `validation.json`

- [ ] **Step 1: Known-signal recovery**

Generate 120 names x 500 days with 5 persistent features. Set expected return
`0.02*f1 + 0.01*f2 + N(0,0.02)`. Run the daily and weekly pipelines. Assert the
mean 1-day IC > 0.05, the top-1 gross mean return is positive, and the Kalman β
on `f1` is positive. This confirms the pipeline recovers a known signal.

```python
rng = np.random.default_rng(7)
N, T, K = 120, 500, 5
f = np.zeros((T, N, K))
f[0] = rng.normal(size=(N, K))
for t in range(1, T):
    f[t] = 0.95 * f[t - 1] + 0.05 * rng.normal(size=(N, K))
y = 0.02 * f[..., 0] + 0.01 * f[..., 1] + rng.normal(0, 0.02, size=(T, N))
```

- [ ] **Step 2: Null calibration**

Generate returns independent of features. Run the full daily-vs-weekly comparison at 5.4 bps. Assert the mean ΔCAGR is centered near zero and the 95% bootstrap interval covers zero in the single null run. Repeat 20 times if runtime allows; report coverage.

- [ ] **Step 3: Lookahead audit**

Instrument the state loop to record `last_label_date` for every prediction. Assert for every daily prediction `last_label_date <= date - 1 trading day`, and for every weekly prediction `last_label_date <= signal_date - 1 trading day`. Also assert that no label with exit date after the signal date enters the state.

- [ ] **Step 4: Cost accounting audit**

Use the hand-built 3-pick sequence to assert costs: first entry `1*bps`, hold `0`, switch `2*bps`. Assert the daily and weekly cost functions produce identical charges for identical turnover.

### Task 12: Figures, results, and commit

**Artifacts:**
- Writes: `results.json`, `figures/*`
- Commit: scripts, plan, preregistration; results are regenerable.

- [ ] **Step 1: Figures**

- Equity curves for both arms at 5.4 bps.
- ΔCAGR vs per-side cost with 95% band.
- Drawdown curves.
- IC decay (1/5/10/21 days).
- Turnover and switch rate by arm.

- [ ] **Step 2: Results summary**

`results.json` contains: primary ΔCAGR at 5.4 bps with CI, sign at 10 bps, break-even cost, all cost-level metrics, Sharpe/MDD, turnover, diagnostics, robustness, validation, and the decision (`daily_better` / `weekly_default` / `inconclusive`).

- [ ] **Step 3: Commit**

```bash
git add analysis/daily_vs_weekly_kalman_panel.py \
        analysis/daily_vs_weekly_kalman_study.py \
        analysis/daily_vs_weekly_kalman_validate.py \
        docs/science-superpowers/plans/2026-12-07-daily-vs-weekly-kalman.md
git commit -m "analysis: daily vs weekly Kalman analysis plan and pipeline"
```

## Self-review

- **Coverage:** The primary task answers H1/H0; every cost level, diagnostic and robustness check in the question document has a task.
- **Degrees of freedom:** Timing (daily 2-day lag, weekly 2-week lag), costs (0/5.4/10/20 per side), bootstrap (stationary, block 10, B=10,000, seed 20261207), HAC (L=10), metric (net CAGR), and decision rule are fixed.
- **Confounds:** Cost convention, open premium, reversal, top-1 skew, NDX lookahead, multiple testing, lookahead and survivorship each have a handling plan.
- **Placeholders:** None; every task names the exact file, function, formula or validation.
- **Consistency:** Daily/weekly labels, causal lags, cost units and decision rule match the question document and prior-work note.

## Handoff

This plan is not ready to execute until its predictions and decision rules are locked. Next required skill: `science-superpowers:preregistering-analysis`. Execute only after the pre-registration is committed.
