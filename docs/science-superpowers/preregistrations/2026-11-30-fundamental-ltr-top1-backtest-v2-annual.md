# Pre-registration v2: Fundamental LTR top-1 daily long (annual statements, max yfinance period)

**Frozen at commit:** 10124ac30bc8e0812b1458f9d16605845151f9f2
**Supersedes:** docs/science-superpowers/preregistrations/2026-11-30-fundamental-ltr-top1-backtest.md (v1; not executed — frozen TTM feature rules were infeasible on available data: Yahoo statements provide only 3–8 quarters per ticker, so TTM features exist only from ~2026-02).
**Question doc:** docs/science-superpowers/questions/2026-11-30-fundamental-ltr-top1-backtest.md
**Plan v2:** docs/science-superpowers/plans/2026-11-30-fundamental-ltr-top1-backtest-v2-annual.md
**Reason for v2:** schema/coverage inspection only (no outcome data touched); annual statements give 3–5 periods per ticker, supporting full feature coverage from 2023-08.

## Hypotheses
- H0: mean daily net excess return of the top-1 strategy versus equal-weight benchmark ≤ 0.
- H1 (directional): mean daily net excess return > 0.

## Primary analysis (exact)
- Model: `XGBRanker(objective="rank:pairwise")`, group = trade date; early stopping on validation `ndcg@1`, `early_stopping_rounds=30`, 500 max trees.
- Configs (all fixed: eta 0.05, subsample 0.7, colsample_bytree 0.7, reg_lambda 1.0):
  - C1: max_depth=3, min_child_weight=10
  - C2: max_depth=4, min_child_weight=30
- Labels: within-date integer decile grade 0–9 of `fwd_ret(t) = adj_close(t+2)/adj_close(t+1) − 1`.
- Features (annual statements only; latest annual usable at date t iff `period_end + 90 days ≤ t`):
  1. `gp_a` = Gross Profit/Total Assets
  2. `op_a` = Operating Income/Total Assets
  3. `net_margin` = Net Income Common Stockholders/Total Revenue
  4. `gross_margin` = Gross Profit/Total Revenue
  5. `opex_ratio` = (Total Revenue − Operating Income)/Total Revenue
  6. `roe` = Net Income/Stockholders Equity
  7. `roa` = Net Income/Total Assets
  8. `roic` = EBIT×(1 − clip(Tax Provision/Pretax Income,0,0.5))/(Total Debt + Stockholders Equity)
  9. `earnings_yield` = Net Income/(close_t × Ordinary Shares Number)
  10. `book_to_price` = Stockholders Equity/(close_t × Ordinary Shares Number)
  11. `fcf_yield` = Free Cash Flow/(close_t × Ordinary Shares Number)
  12. `debt_to_equity` = Total Debt/Stockholders Equity
  13. `net_debt_ebitda` = Net Debt/EBITDA if EBITDA>0 else NaN
  14. `current_ratio` = Current Assets/Current Liabilities
  15. `cash_ratio` = Cash And Cash Equivalents/Current Liabilities
  16. `interest_coverage` = EBIT/Interest Expense if Interest Expense>0 else NaN
  17. `asset_turnover` = Total Revenue/Total Assets
  18. `accruals` = (Net Income − Operating Cash Flow)/Total Assets
  19. `capex_intensity` = abs(Capital Expenditure)/Total Revenue
  20. `ocf_to_ni` = Operating Cash Flow/Net Income if Net Income>0 else NaN
  21. `log_mktcap` = log(close_t × Ordinary Shares Number)
  22. `revenue_growth` = Revenue/Revenue_prev − 1
  23. `ni_growth` = same if both >0 else NaN
  24. `eps_growth` = Diluted EPS growth if both >0 else NaN
  25. `ocf_growth` = OCF growth if both >0 else NaN
  26. `gross_margin_delta` = gross_margin − gross_margin_prev
  27. `roa_vol` = std of annual ROA over available periods (up to 5, min 3)
  28. `f_score` = sum of nine Piotroski binaries (ROA>0; CFO>0; ΔROA>0; CFO>ROA; Δleverage<0; Δcurrent ratio>0; shares not increased; Δgross margin>0; Δasset turnover>0); NaN if <6 components available
  + 10 GICS sector dummies (drop first alphabetically).
  Transforms: winsorize 1st/99th pct within date; percentile rank within date to [0,1]; NaN kept.
- Universe: current 503 tickers filtered to point-in-time membership; require ≥300 valid names per date.
- Execution: signal at close t; fill at close t+1; hold close t+1 → close t+2; cost 6 bp/side, 12 bp per position change.
- Benchmark: equal-weight mean return of the universe over the same interval.
- Sample: development 2023-08-01 → 2025-10-31; holdout 2025-11-01 → 2026-11-27 (single evaluation).
- Development folds (purge 2 days, embargo 20 trading days):
  - A: train 2023-08-01→2024-06-30; val 2024-07-01→2024-12-31; test 2025-01-01→2025-05-31.
  - B: train 2023-08-01→2025-05-31; val 2025-06-01→2025-08-31; test 2025-09-01→2025-10-31.
- Selection: highest mean validation rank IC (vs continuous `fwd_ret`); tie → C1.
- Inference: stationary block bootstrap (block 20, 10,000 reps, seed 20261130) for mean daily net excess; HAC (Newey-West lag 5) t-stat for mean rank IC.

## Prediction
- H1 predicted **not** supported: annual fundamentals update ≈ once/year per stock; top-1 concentration is noise-dominated; costs apply to every pick change. Expected |mean daily net excess| < 0.05%/day; more likely ≤ 0.
- A strongly positive holdout result (mean > 0, 95% CI excluding 0, Sharpe > benchmark) would falsify this prediction.

## Decision rule
- Confirm H1 if **all**: holdout mean daily net excess > 0; 95% block-bootstrap CI excludes 0; net Sharpe > benchmark Sharpe.
- Otherwise H1 is not supported. Exactly one holdout evaluation.

## Sample size & stopping
- Development ~2.25 years; holdout ~12 months (~250 trading days). No optional stopping.
- Power: top-1 daily vol ≈ 2–2.5% ⇒ holdout SE ≈ 0.13–0.16%/day, 80%-power MDE ≈ 0.35–0.45%/day. Very low power; estimation framing.

## Multiplicity
- Confirmatory tests: 1. Model trials reported: 4 development fits + 1 final = 5; DSR with N=5; MinBTL reported; PBO not estimable with 5 trials.

## Secondary & exploratory (labeled)
- Top-20 equal-weight diagnostic; cost stress 20 bp/side; sector distribution and beta of picks; removed-but-missing-names count. Reported separately.

## Planned deviations handling
- Any deviation documented in the report; affected analysis becomes exploratory.
- Pre-freeze note: v1 was frozen, then found infeasible by schema inspection before any outcome data was touched; v2 is a fresh registration, not an edit of v1.

## Frozen data checksums

- data/raw/sp500_github/sp500.csv 2274fd710c67e5c15efa881fe27924ca31a247c6
- data/raw/sp500_github/sp500_ticker_start_end.csv 3ed3b0e8d9e6e63730c153ee1f13ddaf6ed281bb
- data/raw/fundamentals/sp500_statements_long.parquet 90eed326d575f9c869c95a2ca0e0a4046162895a
- data/raw/prices/sp500_daily.parquet 34e0da89000bf40c957c8387dbbba776e041cfa5
