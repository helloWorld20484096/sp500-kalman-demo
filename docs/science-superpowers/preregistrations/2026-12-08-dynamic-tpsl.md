# Pre-registration: close-based stop-loss on the weekly Kalman top-1

**Frozen at commit:** d0944d27fe25a660dccaf5b6bb0ad4c3ff834163
**Question doc:** `docs/science-superpowers/questions/2026-12-08-dynamic-tpsl-weekly.md`
**Analysis plan:** `docs/science-superpowers/plans/2026-12-08-dynamic-tpsl-weekly.md`

## Hypotheses

- **H0:** the close-based stop arm fails the risk-improvement test, or its net
  CAGR falls more than 5 pp below the fixed weekly benchmark.
- **H1 (directional):** the stop arm improves Sharpe by ≥ 0.05 or improves max
  drawdown by ≥ 5 pp while keeping net CAGR within 5 pp of the fixed weekly
  benchmark, on both the full sample and the holdout.
- **Secondary:** net CAGR, volatility, turnover, stop-exit counts, time in cash.

## Primary analysis (exact)

- **Signal:** the audited `weekly_predictions.parquet` top-1 for each weekly
  signal, with its predicted μ and predictive variance; σ = sqrt(var). The
  weekly ranking and state timing are unchanged.
- **Stop level:** at entry, `SL = entry_adj_open × (1 + μ − 1.5σ)`. The stop
  can sit above the entry in weeks where μ > 1.5σ (4.4% of the signal weeks);
  in those weeks it is a profit-protection barrier, and the close trigger
  applies as written. The level resets at every weekly entry and at a
  same-name hold-through.
- **Trigger:** at each held day's adjusted close, if `close ≤ SL`, exit at the
  next adjusted open. The exit price is the next open (not the SL level); a
  gap below the SL is realized in the open.
- **After a stop:** cash until the next weekly entry; no intra-week re-entry.
- **Maximum hold:** exit at the next weekly entry open. If the next week's
  top-1 is the same name, hold through (no round trip) and reset the stop to
  the new week's levels at the current open.
- **No take-profit.**
- **Costs:** 5.4 bps per side on every buy and sell; daily-marked open-to-open
  returns; 252-day annualization.
- **Benchmark:** the prior weekly top-1 daily-marked arm
  (`weekly_returns.parquet`), same panel and per-side cost.
- **Period:** 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.
- **Inference:** paired stationary bootstrap, `B=10,000`, mean block 10, seed
  `20261208`; HAC `L=10`; MDE from the realized difference series.

## Prediction

Stops are a risk tool: the stop arm should reduce volatility and maximum
drawdown, with mean return roughly unchanged; Sharpe may improve via lower
volatility, and CAGR may fall via cash drag/whipsaw. The risk bar is the
decision-relevant test; a CAGR gain is not required.

## Decision rule

The stop arm is adoptable only if, on **both** the full sample and the
holdout:

1. `Sharpe_stop ≥ Sharpe_weekly + 0.05` **or** `MDD_stop ≥ MDD_weekly + 0.05`
   (max drawdown less negative), and
2. `CAGR_stop ≥ CAGR_weekly − 0.05`.

Otherwise the decision is **no adoption**.

## Sample size and stopping

- N is fixed by the data: 620 weekly signals, 2015-01-01 → 2026-11-27;
  holdout fixed. No optional stopping.
- Power: the in-house MDE is about 60 pp/yr; the risk bar is a practical rule,
  not a significance test. Report bootstrap intervals.

## Multiplicity

- One confirmatory z (1.5). z ∈ {1.0, 2.0}, the intraday-touch variant, cost
  levels, and all other variants are secondary/exploratory. The full z surface
  is reported; no post-hoc z selection.

## Secondary and exploratory (labeled)

- z surface {1.0, 1.5, 2.0}.
- Intraday high/low touch variant (higher whipsaw).
- +5 bps stop-exit slippage; gap share.
- Cost sensitivity 0/10/20 bps; break-even cost.
- σ calibration diagnostic; stop-trigger rate; whipsaw share.
- Stop-exit counts, time in cash, turnover.

## Planned deviations handling

- Any deviation is documented and renders the affected analysis exploratory.
  The z=1.5 stop, close trigger, next-open exit, cash-to-next-week, no
  take-profit, costs, benchmark, and decision rule are frozen.

## Frozen data checksums

(recorded by `prereg.sh freeze`)

## Frozen data checksums

- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_predictions.parquet 0ebe9b743f7743e6a7c2e3d5a580640eef59ec92
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_panel.parquet ffd29af89fe204398e3d4cb13e47c62f0f4ad670
- data/results/2026-12-07-daily-vs-weekly-kalman/adj_open.parquet c4702f68eebda2213bb957ccc32c3c8796b63fa9
- data/results/2026-12-07-daily-vs-weekly-kalman/adj_close.parquet 4dba949c5296744683ef524115330b1fc93bea6e
- data/results/2026-12-07-daily-vs-weekly-kalman/calendar.parquet 3c5686d41048532383e409354ed809bc4bd12603
- data/results/2026-12-07-daily-vs-weekly-kalman/weekly_returns.parquet f2ffff9b9ed1dcf20e888d588522610c683dd2a5
- data/derived/sp500_ndx_union_universe.parquet 0b7d69e496ebcc957521d0d99835a0a7306d7295
