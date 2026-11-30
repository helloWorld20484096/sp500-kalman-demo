# Fundamental LTR top-1 daily long — Analysis Plan v2 (annual statements, max yfinance period)

> **For agentic workers:** pre-registered at docs/science-superpowers/preregistrations/2026-11-30-fundamental-ltr-top1-backtest-v2-annual.md. Execute with science-superpowers:executing-analysis. Steps use checkbox (`- [ ]`) syntax.

**Question:** Same as v1: over 2023-08 → 2026-11, does a daily learning-to-rank model on PIT annual fundamental features, fully invested in its top-1 pick, earn positive net daily excess vs equal-weight after costs?

**Design:** observational longitudinal backtest; development 2023-08-01→2025-10-31; single holdout 2025-11-01→2026-11-27.

**Data:** prices, PIT membership, annual statements (all already on disk). No quarterly TTM features (infeasible — Yahoo provides only 3–8 quarters).

**Primary analysis:** XGBRanker `rank:pairwise`, 28 annual features + 10 sector dummies, decile-grade labels, top-1, 6 bp/side.

**Decision rule:** H1 supported iff holdout mean daily net excess > 0 AND 95% block-bootstrap CI excludes 0 AND net Sharpe > EW benchmark Sharpe.

---

## Locked parameters

Same as v1 except: `DEV_START=2023-08-01`, `LAG_A=90` only, folds A/B as registered, feature list = 28 annual features (formulas exactly as in the v2 pre-registration), minimum 300 valid names/date, all other constants unchanged (costs 6 bp/side; stress 20; bootstrap block 20/10k/seed 20261130; configs C1/C2; trials 5).

## Tasks

### Task 1: PIT universe and sector table
**Artifacts:** `analysis/universe.py` → `data/derived/universe_pit.parquet`.
- [ ] Build daily membership from spells (already implemented); validate daily member count ∈ [300, 520] in window (current-503-only price coverage yields 415→503; the missing ~85 names early is the survivorship gap and is recorded).
- [ ] Record removed-without-prices tickers in `data/derived/removed_missing_prices.json`.

### Task 2: Annual wide panel
**Artifacts:** `analysis/panels.py` → `data/derived/statements_wide_a.parquet` (quarterly panel may still be written for provenance but is unused).
- [ ] Pivot long→wide per (ticker, period_end) for annual statements.
- [ ] Validate AAPL annual row at its actual period_end (2024-09-30): `Total Revenue` equals long-format value; every ticker has ≥3 annual periods; validate mean ≥4.

### Task 3: Annual features
**Artifacts:** `analysis/features.py` → `data/derived/features_daily.parquet`.
- [ ] Per ticker-period compute the 28 features from the v2 pre-registration formulas; availability = `period_end + 90d`.
- [ ] Merge_asof onto daily grid (PIT members only); valuation features use close(t) and Ordinary Shares Number from the available annual report.
- [ ] Winsorize 1st/99th pct within date, percentile-rank within date; NaN kept; add sector dummies.
- [ ] Validate: AAPL `net_margin` at 2024-12-31 equals Net Income/Revenue from its FY2024 annual row; all winsorized values finite where non-NaN; every date 2023-08-01→2026-11-27 has ≥300 rows with ≥20 non-null features (print daily counts).

### Task 4: Labels
Same as v1: `fwd_ret = adj_close(t+2)/adj_close(t+1) − 1`; decile grades 0–9; validate against stored prices.

### Task 5: Simulated ground-truth validation (mandatory)
Same as v1: synthetic panel, known signal, assert mean rank IC > 0.10; null signal assert |IC| < 0.02; backtest closed-form check.

### Task 6: Development walk-forward (4 trials)
Folds exactly as registered; purge 2 days, embargo 20 trading days; C1/C2 per fold; record best_iteration, val/test rank IC (vs continuous fwd_ret), fold-test Sharpe; select by mean val IC; write all trials.

### Task 7: Final fit and single holdout
Refit selected config on 2023-08-01→2025-10-31; predict holdout once; write `holdout_lock.json` (sha256 + timestamp + assertion holdout never in training).

### Task 8: Backtests
Primary top-1 6 bp/side; secondaries top-20, 20 bp/side stress; no lag-sensitivity rerun (only one lag is feasible); store parquets.

### Task 9: Metrics and inference
Holdout CAGR, Sharpe, MDD, turnover, hit rate, mean daily net excess vs EW, rank IC + HAC t; block bootstrap CI; DSR (N=5) and MinBTL; sector/beta diagnostics; mechanical decision rule; write `results.json`.

### Task 10: Report and archive
`report.md` + `archive_manifest.json`; all trials reported; limitations (survivorship upper bound, restated annual statements, ~2.25y development, once-a-year feature updates, single-regime holdout, costs); verify decision-rule text matches the v2 registration.

## Self-review
Coverage: primary decision → Tasks 6–9; secondaries → Tasks 8–9. Degrees of freedom closed by v2 pre-registration. Confounds handled as in v1. No placeholders. Paths/parameters consistent.
