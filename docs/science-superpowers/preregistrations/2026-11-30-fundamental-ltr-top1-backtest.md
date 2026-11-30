# Pre-registration: Fundamental LTR top-1 daily long, net of costs (S&P 500, 2022–2026)

**Frozen at commit:** ec5a4dbd51ccbd3594c2b3c8ebfed86e336ca4db
**Question doc:** docs/science-superpowers/questions/2026-11-30-fundamental-ltr-top1-backtest.md
**Analysis plan:** docs/science-superpowers/plans/2026-11-30-fundamental-ltr-top1-backtest.md

## Hypotheses
- H0: mean daily net excess return of the top-1 strategy versus equal-weight benchmark ≤ 0.
- H1 (directional): mean daily net excess return > 0.

## Primary analysis (exact)
- Model: XGBoost `XGBRanker(objective="rank:pairwise")`, group = trade date; early stopping on validation `ndcg@1` with `early_stopping_rounds=30`, 500 max trees.
- Configs (all fixed parameters: eta 0.05, subsample 0.7, colsample_bytree 0.7, reg_lambda 1.0):
  - C1: max_depth=3, min_child_weight=10
  - C2: max_depth=4, min_child_weight=30
- Labels: within-date integer decile grade 0–9 of `fwd_ret(t) = adj_close(t+2)/adj_close(t+1) − 1`.
- Features: 29 statement-derived numeric features + 10 sector dummies (exact formulas in plan Task 3); PIT rule `period_end+45d` quarterly / `+90d` annual; winsorize 1st/99th pct within date; percentile-rank within date; NaN kept.
- Universe: current 503 tickers filtered to point-in-time membership; ≥300 valid names per date.
- Execution: signal at close t; fill at close t+1; hold close t+1 → close t+2. Costs 6 bp/side; every position change charges 12 bp of capital.
- Benchmark: equal-weight mean return of the universe over the same holding interval.
- Validation: development 2022-04-01 → 2025-10-31 (folds A/B, purge + 20-day embargo); final 12 months 2025-11-01 → 2026-11-27 held out and evaluated once.
- Selection: config with highest mean validation rank IC across development folds; tie → C1.
- Inference: stationary block bootstrap (block 20, 10,000 reps, seed 20261130) CI for mean daily net excess; HAC (Newey-West lag 5) t-stat for mean rank IC.

## Prediction
- Direction: H1 is predicted **not** to be supported — prior work gives no basis for a positive daily, fundamentals-only, net-of-cost edge; monthly factor premia are 0.28–0.55%/mo gross and top-1 concentration is noise-dominated (prior top-1 example Sharpe ≈ 0.40, MDD −69%).
- Expected magnitude if any: |mean daily net excess| < 0.05%/day (≈ 12%/yr), with a very wide CI; more likely negative after costs.
- A strongly positive holdout result (mean daily net excess > 0 with 95% CI excluding 0 and Sharpe > benchmark) would falsify this prediction.

## Decision rule
- Confirm H1 if **all**: holdout mean daily net excess > 0; 95% block-bootstrap CI excludes 0; net Sharpe > benchmark Sharpe.
- Otherwise H1 is not supported. Exactly one holdout evaluation; no re-runs with changed settings.

## Sample size & stopping
- N fixed: development ~3.5 years; holdout ~12 months (~250 trading days). No optional stopping, no peeking-and-extending.
- Power: with top-1 daily vol ≈ 2–2.5%, holdout SE of mean daily return ≈ 0.13–0.16% ⇒ 80%-power MDE ≈ 0.35–0.45%/day. Very low power; framed as estimation.

## Multiplicity
- Confirmatory tests: 1 (primary decision rule).
- Total model trials reported: 4 development fits (2 configs × 2 folds) + 1 final = 5. DSR computed with N=5; MinBTL reported. PBO not estimable with 5 trials (stated in report).

## Secondary & exploratory (labeled)
- Top-20 equal-weight portfolio from the same predictions (diagnostic of concentration, no retuning).
- Cost stress 20 bp/side (robustness).
- PIT lag sensitivity: all statements +90d, same config/development/holdout (robustness).
- Sector distribution and beta of picks; removed-but-missing-names count (diagnostics).
All secondaries reported separately; only the primary decision rule can confirm H1.

## Planned deviations handling
- Any deviation (feature change, fold change, cost change, extra trial) is documented in the report and renders the affected analysis exploratory; the primary confirmatory claim remains bound to this registration.
- Known pre-freeze deviation from the approved plan: labels changed from float percentile to integer decile grades 0–9 after an API smoke test showed `ndcg@1` requires integer relevance; rank IC is evaluated against continuous `fwd_ret`. This change was made before any outcome data was touched.
- Repository is not a git repository; the freeze mechanism and its audit limitation are documented in the run log.

## Frozen data checksums

- data/raw/sp500_github/sp500.csv 2274fd710c67e5c15efa881fe27924ca31a247c6
- data/raw/sp500_github/sp500_ticker_start_end.csv 3ed3b0e8d9e6e63730c153ee1f13ddaf6ed281bb
- data/raw/fundamentals/sp500_statements_long.parquet 90eed326d575f9c869c95a2ca0e0a4046162895a
- data/raw/prices/sp500_daily.parquet 34e0da89000bf40c957c8387dbbba776e041cfa5
