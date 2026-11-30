# Fundamental LTR top-1 daily long — Analysis Plan

> **For agentic workers:** REQUIRED SUB-SKILL: pre-register this plan with science-superpowers:preregistering-analysis BEFORE execution. Then use science-superpowers:subagent-driven-analysis (recommended) or science-superpowers:executing-analysis to run it step-by-step. Steps use checkbox (`- [ ]`) syntax for tracking.

**Question:** Over 2022-04 → 2026-11, for the current 503 S&P 500 constituents, does a daily cross-sectional learning-to-rank model trained only on point-in-time fundamental features — fully invested in its top-1 ranked stock each day, net of commission and spread — earn a positive mean daily excess return versus an equal-weight universe benchmark under purged walk-forward validation?

**Design:** Observational longitudinal backtest of a ranking model; development period for model fitting/selection, single untouched 12-month holdout for the confirmatory evaluation.

**Data:** `data/raw/sp500_github/` (membership + sector), `data/raw/prices/sp500_daily.parquet` (yfinance, raw + adj close), `data/raw/fundamentals/sp500_statements_long.parquet` (yfinance statements). Unit = stock-day. Portfolio = 100% in top-1 pick.

**Primary analysis:** XGBoost `rank:pairwise` (XGBRanker) on ~30 PIT fundamental features; daily signal at close *t*; fill at next close (t+1); hold close t+1 → close t+2; switch costs 6 bp/side (12 bp round-trip). Benchmark = equal-weight universe over the same holding period.

**Decision rule:** H1 supported iff, on the holdout, mean daily net excess return > 0 **and** its 95% stationary block-bootstrap CI excludes 0 **and** net Sharpe > benchmark Sharpe. Otherwise H1 is not supported. All outputs reported regardless.

---
**Repo note:** this project is not a git repository. The "commit" steps below are replaced by "write artifact and record SHA-256 in the run log" — no git operations.

---

## Locked parameters (no post hoc changes)

| Parameter | Value |
|---|---|
| Universe | Current 503 tickers, filtered to PIT membership from `sp500_ticker_start_end.csv` |
| Minimum cross-section | ≥ 300 stocks with valid features+label per date; dates below excluded |
| PIT lag | Quarterly statements: `period_end + 45d`; annual statements: `period_end + 90d` (statutory 10-Q/10-K deadlines); sensitivity: all statements `+90d` |
| Feature date window | First date with ≥300 names: expected 2022-04; last price date 2026-11-27 |
| Development period | 2022-04-01 → 2025-10-31 (train/validation only) |
| Holdout | 2025-11-01 → 2026-11-27 (single evaluation at the end, no iteration) |
| Label | `fwd_ret(t) = adj_close(t+2)/adj_close(t+1) − 1` (execution lag convention) |
| LTR label | Within-date decile grade 0–9 of `fwd_ret` (integer relevance required by `ndcg@1` early stopping); rank IC is always computed against the continuous `fwd_ret` |
| Primary objective | `rank:pairwise`, group = date |
| Feature transform | Winsorize 1st/99th pct within date; percentile-rank to [0,1] within date; NaN kept for native missing handling |
| Sector | GICS sector from `sp500.csv` as static one-hot (11 sectors, drop first) |
| Cost central | 6 bp per side; switch = sell+buy = 12 bp of capital |
| Cost stress | 20 bp per side |
| Bootstrap | Stationary block bootstrap, block length 20 trading days, 10,000 resamples, seed 20261130 |
| Model configs | C1: depth 3, min_child_weight 10; C2: depth 4, min_child_weight 30; all else fixed (eta 0.05, subsample 0.7, colsample 0.7, lambda 1.0, 500 trees, early stop 30 on validation `ndcg@1`) |
| Selection metric | Mean validation rank IC across development folds (higher wins; tie → shallower tree C1) |
| Total trials count (DSR) | 4 development fits + 1 final = 5 |

---

## Artifact & data flow

```
data/raw/… (immutable)
   │
   ├─ analysis/universe.py    → data/derived/universe_pit.parquet      (ticker, date, in_universe, sector)
   ├─ analysis/panels.py      → data/derived/statements_wide_q.parquet  (ticker, period_end, item columns)
   │                          → data/derived/statements_wide_a.parquet
   ├─ analysis/features.py    → data/derived/features_daily.parquet     (ticker, date, ~30 features, sector)
   ├─ analysis/labels.py      → data/derived/labels_daily.parquet       (ticker, date, fwd_ret, label_rank)
   ├─ analysis/model.py       → data/derived/dev_predictions.parquet
   │                          → data/derived/final_model.json (config) + holdout_predictions.parquet
   ├─ analysis/backtest.py    → data/derived/backtest_primary.parquet, backtest_top20.parquet,
   │                          → backtest_coststress.parquet, backtest_lag90.parquet
   └─ analysis/report.py      → data/results/2026-11-30-fundamental-ltr-top1/{results.json, report.md, diagnostics.json}
```

Scripts: `analysis/config.py` (all constants above), `analysis/io.py` (load/save/hash helpers), `analysis/universe.py`, `analysis/panels.py`, `analysis/features.py`, `analysis/labels.py`, `analysis/model.py`, `analysis/backtest.py`, `analysis/report.py`, `analysis/simulate.py` (ground-truth harness), `tests/` (pytest).

Validation-data rule: `data/derived/simulated/` is generated with known seed and known signal strength; it is used ONLY for pipeline validation (Task 5, Task 9 CI check).

---

## Confound & validity plan

| Confound | Handling |
|---|---|
| Survivorship / index membership | PIT membership filter; count and report removed-but-missing names in window; results labeled **upper bound** |
| Restatement / backfill | Filing-lag rule; 90d sensitivity (all statements); limitation stated |
| Lookahead in price features | No price-derived model features; market cap uses close(t) only; label/execution lag of one day |
| Sector exposure | Sector one-hot in primary; report sector distribution of picks vs universe |
| Beta/volatility artifact (NDCG) | Report realized beta of picks vs EW; objective is pairwise on percentile labels |
| Top-1 concentration | Pre-registered secondary: same model top-20 equal-weight, no retuning |
| Costs | 6 bp/side central; 20 bp/side stress; report turnover |
| Multiple testing | All 5 trials reported; DSR and MinBTL computed; holdout never re-used |
| Small sample / low power | Estimation framing; report holdout MDE and block-bootstrap CI; no claim beyond holdout regime |

Threats accepted: delisted names unavailable (upward bias); Yahoo statements restated; 4.5-year window is one regime; fundamentals-only daily signal is not established in prior work.

---

## Power / sample size

Fixed sample: development ≈ 3.5 years (~880 trading days), holdout ≈ 12 months (~250 trading days). For a top-1 daily strategy with daily vol ≈ 2–2.5%, holdout SE of mean daily return ≈ 0.13–0.16%, so the 80%-power minimum detectable mean daily excess is ≈ 0.35–0.45%/day (≈ 100%+/yr). Power is very low; the study is an estimation exercise, not a proof. This is accepted and stated in the report.

---

## Tasks

### Task 0: Scaffolding and constants

**Artifacts:** Create `analysis/__init__.py`, `analysis/config.py`, `analysis/io.py`, `tests/__init__.py`.
- [ ] **Step 1:** Write `analysis/config.py` with every value from the "Locked parameters" table as named constants (`UNIVERSE_MIN=300`, `LAG_Q=45`, `LAG_A=90`, `DEV_START="2022-04-01"`, `DEV_END="2025-10-31"`, `HOLDOUT_START="2025-11-01"`, `HOLDOUT_END="2026-11-27"`, `COST_BPS_SIDE=6`, `COST_STRESS_BPS_SIDE=20`, `BT_BLOCK=20`, `BT_N=10000`, `SEED=20261130`, configs C1/C2 dicts, `TRIALS=5`).
- [ ] **Step 2:** Write `analysis/io.py`: `load_parquet`, `save_parquet(path, df)` (creates parent dirs), `sha256(path)`.
- [ ] **Step 3:** Validate: `python -c "from analysis import config; assert config.UNIVERSE_MIN==300 and config.COST_BPS_SIDE==6"`. Expected: exit 0.
- [ ] **Step 4:** Record `sha256` of the four raw inputs in `data/results/2026-11-30-fundamental-ltr-top1/input_hashes.json` (create dir).

### Task 1: PIT universe and sector table

**Artifacts:** Create `analysis/universe.py`; Writes `data/derived/universe_pit.parquet`; Reads `data/raw/sp500_github/sp500_ticker_start_end.csv`, `sp500.csv`, prices date index.
- [ ] **Step 1:** Expand spells `(ticker, start_date, end_date)` to daily rows over trading dates from prices; `in_universe=True` on dates within `[start_date, end_date)` (`end_date` NaN = open). Normalize tickers `.`→`-`.
- [ ] **Step 2:** Attach sector from `sp500.csv` (`Symbol` `.`→`-`).
- [ ] **Step 3:** Validate: print count of in-universe names per date; assert every date 2022-04-01…2026-11-27 has 450–520 members; assert all 503 current tickers are members on 2026-11-27. Expected: pass.
- [ ] **Step 4:** Count and record removal events in the window: tickers with `end_date` in [2022-04-01, 2026-11-27] that have no price rows → `data/derived/removed_missing_prices.json` (expected >0; this quantifies the survivorship gap).
- [ ] **Step 5:** Save parquet; record sha256.

### Task 2: Wide statement panels

**Artifacts:** Create `analysis/panels.py`; Writes `data/derived/statements_wide_q.parquet`, `statements_wide_a.parquet`; Reads `sp500_statements_long.parquet`.
- [ ] **Step 1:** Pivot long → wide per `(ticker, statement, period_end)` with `line_item` columns, separately for `frequency=quarterly` and `annual`.
- [ ] **Step 2:** Validate: AAPL quarterly panel at `period_end=2024-09-30`: `Total Revenue` equals the long-format row (assert exact); AAPL has ≥12 quarterly periods; mean periods per ticker ≥12.
- [ ] **Step 3:** Save both parquets; record shape and sha256.

### Task 3: Fundamental features (intensive set)

**Artifacts:** Create `analysis/features.py`; Writes `data/derived/features_daily.parquet`; Reads panels, prices, universe.
- [ ] **Step 1:** Implement helpers: `ttm(series)` (last 4 quarterly values, all present), `ttm_lag4(series)`, `latest_available(period_end, date, lag_days)` mask.
- [ ] **Step 2:** Compute the 29 numeric features per ticker-date (from latest available quarterly snapshot + TTM flows; F-score from latest annual, 90d lag):
  1. `gp_a` = ttm(Gross Profit)/Total Assets
  2. `op_a` = ttm(Operating Income)/Total Assets
  3. `net_margin` = ttm(Net Income Common Stockholders)/ttm(Total Revenue)
  4. `gross_margin` = ttm(Gross Profit)/ttm(Total Revenue)
  5. `opex_ratio` = (ttm(Total Revenue) − ttm(Operating Income))/ttm(Total Revenue)
  6. `roe` = ttm(Net Income)/((Stockholders Equity + Stockholders Equity at −4 quarters)/2)
  7. `roa` = ttm(Net Income)/((Total Assets + Total Assets at −4 quarters)/2)
  8. `roic` = ttm(EBIT)×(1 − clip(ttm(Tax Provision)/ttm(Pretax Income),0,0.5))/(Total Debt + Stockholders Equity)
  9. `earnings_yield` = ttm(Net Income)/(close_t × Ordinary Shares Number)
  10. `book_to_price` = Stockholders Equity/(close_t × Ordinary Shares Number)
  11. `fcf_yield` = ttm(Free Cash Flow)/(close_t × Ordinary Shares Number)
  12. `debt_to_equity` = Total Debt/Stockholders Equity
  13. `net_debt_ebitda` = Net Debt/ttm(EBITDA) if ttm(EBITDA)>0 else NaN
  14. `current_ratio` = Current Assets/Current Liabilities
  15. `cash_ratio` = Cash And Cash Equivalents/Current Liabilities
  16. `interest_coverage` = ttm(EBIT)/ttm(Interest Expense) if ttm(Interest Expense)>0 else NaN
  17. `asset_turnover` = ttm(Total Revenue)/Total Assets
  18. `accruals` = (ttm(Net Income) − ttm(Operating Cash Flow))/Total Assets
  19. `capex_intensity` = abs(ttm(Capital Expenditure))/ttm(Total Revenue)
  20. `ocf_to_ni` = ttm(Operating Cash Flow)/ttm(Net Income) if ttm(Net Income)>0 else NaN
  21. `revenue_growth` = ttm(Total Revenue)/ttm_lag4(Total Revenue) − 1
  22. `ni_growth` = same for Net Income, only if both >0
  23. `eps_growth` = same for Diluted EPS, only if both >0
  24. `ocf_growth` = same for Operating Cash Flow, only if both >0
  25. `gross_margin_delta` = gross_margin − gross_margin at −4 quarters
  26. `roa_vol_8q` = std of quarterly ROA over last 8 quarters (min 6)
  27. `margin_slope_8q` = OLS slope of quarterly net margin over last 8 quarters (min 6) × 4
  28. `f_score` = sum of nine Piotroski binaries from latest annual vs prior annual (ROA>0; CFO>0; ΔROA>0; CFO>ROA; Δleverage<0; Δcurrent ratio>0; shares not increased; Δgross margin>0; Δasset turnover>0)
  29. `log_mktcap` = log(close_t × Ordinary Shares Number)
- [ ] **Step 3:** Merge sector one-hot (11 GICS sectors, drop first).
- [ ] **Step 4:** Restrict to PIT membership; winsorize each numeric feature at 1st/99th pct within date (≥100 valid); percentile-rank within date to [0,1]; keep NaN.
- [ ] **Step 5:** Validate spot checks (write `tests/test_features.py`): AAPL at 2024-03-31 with lag rule — assert `net_margin` equals ttm(NI)/ttm(Revenue) computed by hand in the test; assert `-10 < gross_margin < 10` after winsorization for all rows; assert 2024-06-28 cross-section has ≥450 non-null `net_margin`.
- [ ] **Step 6:** Validate coverage: assert every date in [2022-04-01, 2026-11-27] has ≥300 rows with ≥20 non-null numeric features; print the daily count table; save.
- [ ] **Step 7:** Save parquet; record sha256.

### Task 4: Labels

**Artifacts:** Create `analysis/labels.py`; Writes `data/derived/labels_daily.parquet`; Reads prices.
- [ ] **Step 1:** For each ticker-date compute `fwd_ret = adj_close(t+2)/adj_close(t+1) − 1`; require both prices present and ticker in PIT universe on `t`.
- [ ] **Step 2:** For each date with ≥300 valid rows, compute integer grade `label_grade = clip(floor(percentile_rank(fwd_ret, method="average") × 10), 0, 9)` (0 = worst decile, 9 = best).
- [ ] **Step 3:** Validate: hand-check AAPL `fwd_ret` on 2024-06-28 equals the ratio of the two stored adj_close values; assert no duplicate `(ticker,date)`; assert labels exist only for dates with prices t+1 and t+2.
- [ ] **Step 4:** Save parquet; record sha256.

### Task 5: Mandatory simulated ground-truth validation

**Artifacts:** Create `analysis/simulate.py`; Writes `data/derived/simulated/sim_features.parquet`, `sim_labels.parquet`, `sim_validation.json`.
- [ ] **Step 1:** Generate 500 synthetic stocks × 400 dates; 10 features iid N(0,1); one signal feature = 0.15×future daily return rank + noise; returns iid N(0,0.02); labels = within-date decile grades; pseudo-random seed 20261130.
- [ ] **Step 2:** Run the exact feature processing (winsorize/rank) and XGBRanker C1 on dates 1–280; predict dates 281–400; compute rank IC per date **against the synthetic continuous returns**; assert mean IC > 0.10. Expected: pass.
- [ ] **Step 3:** Repeat with NO signal (signal coefficient 0); assert |mean IC| < 0.02. Expected: pass. Write both ICs to `sim_validation.json`.
- [ ] **Step 4:** Also validate the backtest engine on synthetic prices with known constant return + prescribed switch schedule; assert capital path matches closed-form within 1e-9.

### Task 6: Development walk-forward training (4 trials)

**Artifacts:** Create `analysis/model.py`; Writes `data/derived/dev_predictions.parquet`, `dev_trials.json`; Reads features+labels.
- [ ] **Step 1:** Build folds on development data: Fold A train 2022-04-01→2023-09-30, val 2023-10-01→2024-03-31, test 2024-04-01→2024-09-30; Fold B train 2022-04-01→2024-09-30, val 2024-10-01→2025-03-31, test 2025-04-01→2025-10-31. Apply purge: remove from train any date whose label window (t+1..t+2) touches val/test; embargo 20 trading days at train end.
- [ ] **Step 2:** Train C1 and C2 per fold (XGBRanker, groups=date sizes, early stopping on val `ndcg@1`). Record best_iteration.
- [ ] **Step 3:** Predict validation and test dates; compute per-fold rank IC (Spearman per date **between predictions and continuous `fwd_ret`**, mean; HAC t-stat using Newey-West lag 5) and top-1/top-20 backtest Sharpe on fold-test dates with 6 bp/side.
- [ ] **Step 4:** Validate: `dev_trials.json` contains all 4 trials with fold, config, best_iteration, val IC, test IC, test Sharpe; assert no NaN predictions; assert group sizes match dates; assert holdout dates appear in NO training set (date-range assertion).
- [ ] **Step 5:** Select config = highest mean validation rank IC (tie → C1). Write `selected_config.json` with the decision and all trial numbers.
- [ ] **Step 6:** Save predictions for development dates; record sha256.

### Task 7: Final fit and single holdout evaluation

**Artifacts:** Extend `analysis/model.py`; Writes `data/derived/final_model.json`, `data/derived/holdout_predictions.parquet`, `holdout_lock.json`.
- [ ] **Step 1:** Refit selected config on all development data (train+val, 2022-04-01→2025-10-31), no early stopping (use median best_iteration from dev folds), fixed seed.
- [ ] **Step 2:** Predict holdout dates once. Write `holdout_predictions.parquet` + `holdout_lock.json` containing sha256, timestamp, and the assertion that holdout dates never appeared in any training range.
- [ ] **Step 3:** Validate: assert prediction count = holdout rows; print top-1 pick per date for the first 5 dates for sanity; **stop here if any issue** — do not re-run with changes.

### Task 8: Backtests (primary + pre-registered secondaries)

**Artifacts:** Create `analysis/backtest.py`; Writes `data/derived/backtest_primary.parquet`, `backtest_top20.parquet`, `backtest_coststress.parquet`, `backtest_lag90.parquet`.
- [ ] **Step 1:** Primary engine: for each signal date t, pick argmax prediction; position held over (t+1, t+2] using adj_close returns; on pick change (or PIT exit) charge `2×COST_BPS_SIDE/10000` of capital; benchmark = EW mean adj_close return of universe names over the same interval.
- [ ] **Step 2:** Validate: assert sum of weights = 1; assert a hand-computed single switch costs exactly 12 bp; assert benchmark and strategy share identical date index; assert no return uses close earlier than t+1.
- [ ] **Step 3:** Secondary top-20: equal-weight the 20 highest predictions; same cost treatment on names entering/leaving the set (12 bp per name change).
- [ ] **Step 4:** Cost stress: rerun primary with 20 bp/side.
- [ ] **Step 5:** Lag sensitivity: rebuild features with 90d lag for ALL statements (Task 3 pipeline), retrain selected config on the same development dates, evaluate holdout once; store separately.
- [ ] **Step 6:** Save 4 parquets; record sha256.

### Task 9: Metrics, inference, diagnostics

**Artifacts:** Create `analysis/report.py`; Writes `data/results/2026-11-30-fundamental-ltr-top1/{results.json, diagnostics.json}`.
- [ ] **Step 1:** Compute holdout metrics: net CAGR, Sharpe (daily mean/std×√252), max drawdown, turnover (switches/yr), hit rate, mean daily net excess vs EW, rank IC mean + HAC t.
- [ ] **Step 2:** Stationary block bootstrap (block 20, 10,000 reps, seed 20261130) → 95% CI for mean daily net excess. Validate the bootstrap on a synthetic AR(1) series: coverage of the true mean within ±2% of nominal.
- [ ] **Step 3:** DSR using the 4 development trial Sharpes + final (N=5); MinBTL = (2 ln N)/SR_final² years; record both. Report that PBO is not estimable with 5 trials (stated as such).
- [ ] **Step 4:** Report sector distribution of picks, realized beta of picks vs EW, and removed-missing-names count from Task 1.
- [ ] **Step 5:** Write `results.json` with every metric for primary/secondaries; apply the pre-registered decision rule mechanically.

### Task 10: Report and archive

**Artifacts:** Create `data/results/2026-11-30-fundamental-ltr-top1/report.md`, `archive_manifest.json`.
- [ ] **Step 1:** Write report: question, design, all trials, primary result, secondaries, diagnostics, decision-rule outcome, limitations (survivorship upper bound, restated statements, low power, single-regime holdout, costs), and reproduction commands.
- [ ] **Step 2:** Archive manifest: sha256 of every derived artifact + raw inputs; config snapshot (copy of `analysis/config.py`).
- [ ] **Step 3:** Final self-check: verify every number in report.md appears in results.json; verify decision rule text matches the pre-registration; verify no holdout iteration occurred (holdout_lock hash matches).

---

## Self-review (completed inline)

1. **Coverage:** Primary question → Tasks 6–9; H1 decision → Task 9 Step 5; all pre-registered secondaries → Tasks 8–9.
2. **Degrees of freedom closed:** features, formulas, lags, transforms, folds, grid, selection metric, costs, bootstrap, trial count, decision rule all fixed above.
3. **Confounds:** every surveyed confound has an explicit handling and a reported diagnostic.
4. **Placeholders:** none; every step names exact code/values/expectations.
5. **Consistency:** names/paths/parameters match across tasks; holdout dates identical everywhere.
