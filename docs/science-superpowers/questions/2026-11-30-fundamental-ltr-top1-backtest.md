# Fundamental learning-to-rank, top-1 daily long, net of costs (S&P 500, 2022–2026)

**Status:** framing approved by human partner 2026-11-30 (AskUserQuestion: "Approve A").
**Repo:** /home/jintaoxie02/Project_Nov/stock_us (not a git repository; no commit).

**Research question:** Over ~2022-04 → 2026-11, for the current 503 S&P 500 constituents, does a daily cross-sectional learning-to-rank model trained only on point-in-time fundamental features — fully invested in its top-1 ranked stock each day, net of commission and spread — earn a positive mean daily excess return versus an equal-weight universe benchmark under purged walk-forward validation?

**Background / motivation:** Evaluation of whether statement-derived fundamentals contain exploitable cross-sectional signal at a daily ranking horizon, with explicit cost accounting, for general research and evaluation. The answer informs whether further investment (PIT data purchase, broader universe) is justified.

**Hypotheses:**
- H0 (null): mean daily net excess return of the top-1 strategy ≤ 0.
- H1 (alternative, directional): mean daily net excess return > 0.

**Population & unit of analysis:** Current 503 S&P 500 constituents (survivorship-biased universe; see scope). Unit = stock-day. Portfolio = 100% of capital in the model's top-1 pick each day; switch only when the pick changes.

**Key variables (operationalized):**
- Outcome (strategy): daily net portfolio return, `r_net(t) = r_top1(t) − cost·turnover(t)`; benchmark = equal-weight mean return of the available universe that day; excess = `r_net − r_bench`.
- Cost model: commission 1 bp/side + spread 5 bp/side = 6 bp per side, 12 bp round-trip, charged on every position change.
- Predictor features (statements only, all as of the PIT rule below):
  - Profitability: gross/operating/net margin, ROE, ROA, ROIC.
  - Valuation: earnings yield, book-to-price, FCF yield (PIT price × reported share count with statement lag).
  - Growth: YoY and QoQ growth of revenue, net income, EPS, operating cash flow; trailing-4Q aggregates.
  - Balance sheet: debt/equity, net-debt/EBITDA, current and cash ratios, interest coverage, asset turnover.
  - Cash-flow quality: OCF/net income (accruals), capex intensity, payout-related ratios where available.
  - Stability: 8-quarter volatility of growth, trailing margin slope.
  - All features winsorized and cross-sectionally ranked (and sector-neutralized) per date.
  - Sector (GICS from current list) as a static categorical; documented assumption.
- Excluded: all `info`-derived fields (single current vintage → lookahead); all price/momentum/volatility features; anything not available under the PIT rule.

**Point-in-time rule (pre-registered):** a statement is usable at date *t* iff `period_end ≤ t − 45 days`. Sensitivity variants 30/60/90 days are robustness checks, not primary.

**Label:** forward 1-day return `close(t+1)/close(t) − 1`; LTR group = date; per-date label = cross-sectional percentile rank of the forward return.

**Model:** XGBoost `rank:pairwise` (`XGBRanker`). One pre-registered configuration (shallow trees, strong regularization, early stopping on validation NDCG); hyperparameters not tuned against the holdout.

**Validation:** purged walk-forward with an expanding window and embargo at fold boundaries; **final 12 months (≈2025-11 → 2026-11) held out until the single final evaluation**. No iteration on holdout results.

**What counts as an answer:** H1 supported iff net mean daily excess > 0 with a 95% stationary block-bootstrap CI excluding zero AND net Sharpe > equal-weight benchmark Sharpe over the held-out period. Otherwise H1 not supported. Metrics reported regardless: net CAGR, Sharpe, max drawdown, turnover, hit rate.

**Scope & exclusions:** no shorting, no leverage, no intraday execution, no price-derived features, current-constituent universe only (survivorship bias acknowledged and reported as a limitation), 4.5-year sample (low statistical power; top-1 concentration ⇒ high variance).

**Open questions for prior-work survey:**
- Standard fundamental factor definitions (Novy-Marx gross profitability, Asness QMJ, Piotroski F-score) and their point-in-time construction.
- Learning-to-rank for cross-sectional asset selection (LambdaRank/NDCG in finance; common pitfalls, label construction).
- Realistic transaction cost / spread models for large-cap US equities.
- Purged/embargoed cross-validation for overlapping labels (López de Prado).
- Survivorship-bias corrections used when only current constituents are available.

---

## Prior-work synthesis (completed 2026-11-30, before any outcome data was touched)

### Established methods adopted
- **Feature definitions:** GP/A (Novy-Marx), Fama–French operating profitability, ROE/ROA, QMJ-style profitability/growth/safety composites (Asness et al.), Piotroski F-score binaries, FCF/TEV; all winsorized and cross-sectionally ranked per date; sector-neutral variant as sensitivity.
- **PIT rule:** as-of joins keyed to statement availability (`period_end + 45d` primary; 30/60/90d sensitivities). Prior work notes statutory 10-Q deadlines are 40/45 days and 10-K 60/75/90 days, so 45d is aggressive for annual filings — the 90d sensitivity is the conservative bound. Use first-reported values; do not restate.
- **LTR:** group = date; within-date forward-return percentile labels; `rank:pairwise` (pre-registered). Prior work: `rank:ndcg` with 0–9 decile grades is the common alternative; WARNING: NDCG gain is head-only and can reward volatility magnitude. Keep pairwise.
- **Validation:** purged walk-forward with ~1-day purge and an embargo of ~20 trading days (feature memory); nested small pre-registered grid (inner purged CV for early stopping, outer folds for evaluation); **report DSR, PBO, MinBTL** alongside the single holdout evaluation. Effective sample size = dates, not stock-days; rank IC per date with HAC/date-block bootstrap. Keep total configurations ≤ ~20.
- **Costs:** 6 bps/side central case is typical-to-moderately-conservative for S&P 500 in normal markets (median quoted spread ~5–7 bps; cap-weighted spread cost ~4.5 bps one-way; Frazzini ~12 bps/trade realized). Add a pre-registered stress sensitivity at 20 bps/side. Closing-auction execution is cheaper than continuous trading for large caps; signal at close and fill at next close is the pre-registered convention (avoid same-close look-ahead).

### Known confounds / artifacts (must be measured or explicitly bounded)
- **Survivorship/index membership:** current-constituent universes are the canonical leakage error. Membership foresight alone yielded 6.4%/yr vs 2.3%/yr in 2001–06 (Daniel et al. 2009). Mitigation: PIT membership filter from fja05680 dates; delisted names absent (yfinance cannot serve them) ⇒ long-only top-1 result is an **upper bound**. Report equal-weight benchmark as upper bound too; use total-return index as cross-check.
- **Restatement/backfill:** Yahoo statements are restated; filing-lag rule cannot fully fix this. Bound: use first-assigned report date proxy (period_end+lag) and state the limitation.
- **Sector/beta:** rankers can learn volatility/beta instead of alpha (NDCG artifact); report sector exposure and beta of picks; sector-neutral features as sensitivity.
- **Top-1 concentration:** prior work shows top-1 Sharpe ~0.40 vs top-20 ~1.18; one daily top-1 example had 89.5% vol and 86.5% MDD. Pre-registered diagnostic: same model's top-20 equal-weight portfolio (no extra tuning) reported as secondary.
- **Cost/execution:** spreads in stress (April 2025 median 22 bps) dwarf normal averages; 6 bps/side is not stress-robust — report 20 bps/side sensitivity.

### Prior effect sizes (for powering / expectations)
- Monthly factor premia: GP/A ≈ 0.31%/mo L/S; RMW ≈ 0.28%/mo; QMJ CAPM alpha ≈ 0.55%/mo; F-score ≈ 23%/yr (high-B/M, annual); best ML out-of-sample monthly R² ≈ 0.40% all stocks (Gu–Kelly–Xiu) ⇒ forecast-return correlation ≈ 0.06.
- LTR rank IC in favorable studies: 0.079–0.115 (monthly, price/characteristic-heavy); ~0 in a negative study. No published study isolates daily + fundamentals-only.
- With ~4.5 years and SR≈1, MinBTL supports ~30 independent trials; effective fundamental-refresh events ≈ 19 quarters. **Power is low; top-1 variance dominates.** H1 support is unlikely unless the signal is strong.

### Relationship to prior work
This is a direct test of a specification the literature has not isolated (daily, fundamentals-only LTR, top-1, costs), on a small survivorship-biased universe. Contribution = an honest, pre-registered estimate with cost accounting and explicit bounds — **not** a novel alpha claim. Negative or inconclusive results are fully reportable outcomes.
