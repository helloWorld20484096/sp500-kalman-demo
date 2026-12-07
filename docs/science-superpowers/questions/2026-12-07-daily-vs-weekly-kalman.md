# Does daily trading beat weekly trading for the union Kalman top-1 model?

**Date:** 2026-12-07
**Status:** Framing approved. Prior-work survey complete. Analysis design pending.

## Research question

Over **2015-01-02 through 2026-11-27**, does a daily-updated version of the
S&P 500 + Nasdaq-100 union Kalman μ/σ² **top-1** strategy, holding each pick
for **one trading day** (buy at the next open, sell at the following open),
produce a higher **net CAGR** than the same model rebalanced **weekly** with
five-trading-day holds, after per-side costs of **0, 5.4, 10, and 20 bps**?

## Background / motivation

The live Futu paper strategy is weekly: signal after Friday's close, buy the
top-ranked name at the next Monday open, hold five trading days, then rebalance.
The user asks whether trading the same model daily would improve performance.
Daily trading may react faster to new features, but it also multiplies turnover
and transaction costs and may trade on noise rather than durable cross-sectional
alpha. The answer decides whether the execution bridge should move from a
weekly rebalance to a daily rebalance. This is a paper-trading research question,
not a live-money decision.

## Hypotheses

- **H0 (null):** Daily net CAGR is less than or equal to weekly net CAGR at
  5.4 bps per side, or any apparent advantage is not robust (the 95% block
  bootstrap interval covers zero, or the sign does not survive 10 bps per side).
- **H1 (alternative):** Daily net CAGR is greater than weekly net CAGR at
  5.4 bps per side, with a 95% block-bootstrap lower bound above zero, and the
  sign remains positive at 10 bps per side.
- **Directional prior:** Daily will have materially higher turnover and cost
  drag. Whether its gross alpha is large enough to overcome that is the open
  question; the framing does not assume it is.

## Population and unit of analysis

- **Universe:** the union of S&P 500 point-in-time members and current
  non-overlapping Nasdaq-100 names already used by the weekly model. The NDX
  side is current-membership-only and is therefore a look-ahead upper bound.
- **Period:** 2015-01-02 through 2026-11-27 for the primary test.
  2025-11-01 through 2026-11-27 is a secondary consistency check, with no
  tuning on it.
- **Signal unit:** stock-day cross-section; one stock is held at a time.
- **Return unit:** portfolio-day (daily arm) or portfolio-week (weekly arm).

## Key variables (operationalized)

### Outcome
- **Primary:** net CAGR of the daily arm minus net CAGR of the weekly arm.
- **Reported alongside:** gross CAGR, Sharpe ratio, maximum drawdown, average
  turnover, and the per-side cost at which the ranking flips (break-even cost).

### Treatment
- **Daily arm:** one-trading-day holding period.
- **Weekly arm:** five-trading-day holding period.
- Everything else is held fixed: same 40 daily features, same universe, same
  valid-price filters, same top-1 selection, same cost model.

### Causal timing (both arms)
The published weekly `predictions()` updates the Kalman state with the same
week's forward label after scoring, which can embed a one-week lookahead. For a
fair head-to-head, both arms use a causal schedule:

- **Daily:** at each open, update the state with the realized 1-day
  open-to-open return from the prior day. At each close, score features and
  rank by μ/σ². Buy the top-1 valid name at the next open; sell at the
  following open. The trade return enters the state only after it is realized.
- **Weekly:** at Monday's open, update the state with the prior
  Monday-to-Monday open return. Score at Friday's close. Buy Monday's open;
  hold five trading days. The trade return enters the state only after it is
  realized.
- The published weekly result is shown as context only, not as the benchmark.

### Costs
- Per-side cost applied to traded notional: **0, 5.4, 10, and 20 bps**.
- Turnover is the sum of absolute weight changes.
- The primary cost level is **5.4 bps per side**, matching the existing weekly
  study's all-in spread + SEC + slippage assumption. The other levels are
  robustness checks.

## What counts as an answer

- Daily is "better" only if the net CAGR difference at 5.4 bps is positive,
  the 95% block-bootstrap lower bound is above zero, and the sign is positive
  at 10 bps.
- Otherwise the weekly model remains the default.
- If daily wins on CAGR but loses on Sharpe or maximum drawdown, that trade-off
  is reported explicitly. The user chose net CAGR as the primary decision
  metric, but the risk trade-off is material.
- The break-even cost is reported: daily is only worth considering if the
  break-even cost is above the realistic Futu friction.
- No significance claim is made from a single point estimate. The net return
  difference is bootstrapped with blocks long enough to capture
  autocorrelation (initially 10 trading days, 10,000 resamples).

## Scope and exclusions

- Long-only, top-1, no leverage, no shorting.
- No intraday execution, no stop-loss/take-profit overlay, no rank-based
  intraweek exit.
- No taxes, borrow costs, or market impact beyond the per-side cost; no
  fractional shares.
- NDX current membership remains a look-ahead upper bound; results are upper
  bounds, not live point-in-time estimates.
- Top-k, holding-period scans, and the weekly-state/daily-execution hybrid are
  out of scope for this test and would be follow-ups.
- The primary period is 2015+; earlier data is not part of the primary answer.
- Paper-trading research only; no live-money action follows from this test
  without a separate decision.

## Open questions for the prior-work survey

- How quickly does daily cross-sectional alpha decay in this model, and is
  there short-term reversal that daily rebalancing would harvest or fight?
- What transaction-cost drag is plausible at daily top-1 turnover in US large
  caps, and what does that imply for the break-even cost?
- Does the adaptive Kalman q/r tuning behave differently at daily frequency
  (over-reacting to daily noise, or adapting usefully)?
- What block-bootstrap or HAC approach is appropriate for comparing a daily
  and a weekly equity curve over the same calendar?
- What do the repository's existing studies (`kalman_topk_study`,
  `ndx_union_holding_study`, `ndx_union_dynamic_hold_study`,
  `ndx_union_tech_study`) already imply about signal decay and turnover?
- What safeguards are needed against data snooping if the cost levels or
  subperiods are inspected after the primary result?

## Prior-work survey (2026-12-07)

### Established methods adopted

- Compare the two arms as a **paired daily log-return differential**, not as
  two independent samples. Put both arms on the same daily calendar, simulate
  the weekly arm with deterministic 5-day holds marked daily, and bootstrap the
  joint net-return vector with common block indices.
- Primary inference: stationary bootstrap of the joint daily net returns,
  expected block length 10 trading days (sensitivity 20), B = 10,000. Compute
  the CAGR difference inside each replicate and take the percentile interval.
  Cross-check with Bartlett/Newey-West HAC on the mean log-return difference,
  fixed L = 10 (sensitivity 5, 20, 40).
- Sharpe difference: Ledoit-Wolf studentized circular block bootstrap, same
  daily grid; Sharpe remains secondary because net CAGR is the decision metric.
- Four cost levels are one monotone cost curve, not four independent tests.
  Report the break-even per-side cost with a bootstrap interval. Do not use
  White Reality Check / Hansen SPA for the single pre-specified contrast; those
  are for selecting among many model variants.
- Report the largest-|d_t| influence and a winsorized sensitivity. Bootstrap
  maximum drawdown descriptively, not as a confirmatory test.

### Known confounds and artifacts

- **Cost-convention mismatch (material).** The published union μ/σ² weekly
  headline charges `COST = 5.0bp + SEC + 2bp = 5.406 bp` per *switch*
  (`analysis/ndx_union_kalman_study.py:29,110-111`). A top-1 switch is a sell
  plus a buy, so this is roughly one side per switch, not 5.406 bps per side.
  The holding study charges 10 bps per side, 20 bps per switch
  (`analysis/ndx_union_holding_study.py:18,64-66`). The head-to-head must use a
  common **per-side** cost; the published weekly headline is context only.
- **Open-price premium.** Buying at the open can be systematically expensive,
  especially in high-attention names, while momentum-type returns accrue
  overnight (Berkman et al. 2012; Lou, Polk & Skouras 2019). The daily arm pays
  the open 5x more often than the weekly arm. A close-to-close execution
  robustness check is therefore pre-specified.
- **Short-term reversal vs slow signal.** Daily/weekly cross-sectional
  predictability is predominantly reversal/liquidity provision, while the
  model's features are slower momentum/technical signals (Lehmann 1990;
  Jegadeesh 1990; Nagel 2012). Daily sampling may resample noise or fight
  reversal rather than create new alpha.
- **Top-1 concentration and skew.** A few days can dominate the mean; top-1
  also carries estimation-error and skewness risk (DeMiguel, Garlappi & Uppal
  2009; Bessembinder 2018). The test is low-powered; report influence and
  winsorized sensitivity.
- **NDX current membership.** Both arms share the same upper-bound universe, so
  the comparison is internally valid, but absolute levels are not live-PIT.
- **Multiple testing.** One primary contrast; cost levels and subperiods are
  secondary. No holding-period scan in this study.

### Prior effect sizes

Repository evidence (verified from JSONs):

| Arm / study | Period | CAGR | Sharpe | Max DD | Turnover / cost |
|---|---|---|---|---|---|
| Union μ/σ² weekly top-1, published | 2015-2026 | 50.98% | 1.146 | −56.51% | 0.931; 5.406 bp per switch |
| Same, holdout | 2025-11→2026-11 | 287.49% | 3.236 | −15.30% | 0.964 |
| Holding study H=1 weekly, 10 bp/side | 2015-2026 | 39.75% | 0.970 | −62.27% | 20 bp per switch |
| Same, holdout | 2025-11→2026-11 | 259.95% | 3.074 | −15.44% | — |
| S&P-only weekly top-1 | 2015-2026 | 46.05% | 1.090 | −53.15% | 0.942 |
| S&P-only top-5 | 2015-2026 | 24.93% | 0.929 | — | 0.853 |
| Daily XGBoost 1-day hold (analogue) | holdout | 13.44% fees / 2.30% +10bp | 0.583 / 0.464 | −57.56% / −59.49% | 182 sides / 266 days |
| Weekly XGBoost 5-day hold | holdout | 81–93% fees / 61–71% +10bp | 1.165 / 1.032 | −60.16% | 71 sides / 53–54 weeks |

The daily XGBoost analogue is a different model, but it is the closest
repository evidence on 1-day holds: its holdout alpha is almost entirely
consumed by realistic costs. The tech-feature studies add no holdout alpha and
the indicators are largely redundant short-term reversal.

External evidence (survey summaries; verify before publication):

- Daily-rebalanced cross-sectional ML typically shows large gross alpha and
  approximately zero net alpha: Krauss/Do/Huck (2017) 0.33–0.45%/day gross;
  Fischer & Krauss (2018) 0.46%/day gross but ~zero net post-2010; Kottas
  (2026) daily top-1 Nasdaq gross CAGR 34.9% with 89.5% vol and −86.5% MDD,
  net CAGR 4.8% at 5 bp/leg (p=0.297); Avramov/Cheng/Metzker (2023) show ML
  profits deteriorate with realistic turnover costs.
- Cost estimates: S&P 500 mean effective spread ~6.1 bp (half-spread ~3 bp) in
  Jahan-Parvar & Zikes (2019); institutional large-cap live trades ~8.9 bp
  average impact but with patient multi-day execution (Frazzini/Israel/
  Moskowitz 2018); retail round-trip costs 7–46 bp across brokers (Schwarz et
  al. 2025). A 5.4 bp/side assumption is realistic for continuous-session
  mega-caps, but optimistic for daily open-to-open top-1 trading.
- Illustrative arithmetic from the survey: at 5.4 bp/side, a daily full
  replacement of a top-1 portfolio costs roughly 26–52%/yr if both legs are
  charged; at 10 bp/side, 48–97%/yr. Actual turnover will be measured, not
  assumed.
- Power: with ~11 years and top-1 volatility, the 80%-power minimum detectable
  net CAGR difference is roughly 3–9 pp/yr depending on cross-arm correlation.
  The test may be inconclusive even if one arm is economically better.

### Relationship to prior work

There is no direct same-signal daily-vs-weekly horse race in the literature or
the repository. This is a new test, not a replication. Adjacent evidence points
toward daily net CAGR ≤ weekly unless (a) the model's IC decays almost entirely
within one to two days, (b) per-side costs are ~1–2 bp, or (c) the #1 name is
highly persistent. The repository's daily 1-day XGBoost result is consistent
with cost fragility, but it is a different model and only an analogue.

### Design implications

1. Re-run both arms with **per-side** costs (0/5.4/10/20 bp); the published
   weekly per-switch result is context only.
2. Simulate both arms on the same daily calendar; paired stationary bootstrap
   with common block indices; HAC cross-check.
3. Pre-specify diagnostics: top-1 name persistence, daily cross-sectional IC at
   1/5/10/21 days, and measured turnover. These explain the result; they are not
   additional decision tests.
4. Pre-specify one execution robustness: close-to-close instead of open-to-open,
   to quantify the opening-price premium.
5. Keep the decision rule: daily net CAGR > weekly at 5.4 bp/side with a 95%
   bootstrap lower bound > 0, and positive at 10 bp/side; otherwise weekly
   remains the default.
6. Report the break-even per-side cost, influence/winsorized sensitivity,
   Sharpe and max drawdown. State the low-power limitation explicitly.

### Sources

Repository: `analysis/ndx_union_kalman_study.py`,
`analysis/ndx_union_holding_study.py`, `analysis/kalman_topk_study.py`,
`analysis/ndx_union_dynamic_hold_study.py`, `analysis/ndx_union_tech_study.py`,
`analysis/ndx_union_tech_subset_study.py`, `analysis/futu_reg_backtest.py`,
`analysis/futu_weekly_reg_backtest.py`, `analysis/adaptive_kalman.py`, and the
JSONs under `data/results/2026-11-30-sp500-ndx-union-exploratory/` and
`data/results/2026-11-30-sp500-past-members-exploratory/`.

External (selected): Lehmann (1990) QJE; Jegadeesh (1990) JF; Jegadeesh &
Titman (1993) JF; Novy-Marx (2012) JFE; Lou, Polk & Skouras (2019) JFE;
Bogousslavsky (2016) JF; Heston, Korajczyk & Sadka (2010) JF; Berkman et al.
(2012) JFQA; Novy-Marx & Velikov (2016) RFS; Korajczyk & Sadka (2004) JF;
Krauss, Do & Huck (2017) EJOR; Fischer & Krauss (2018) EJOR; Kottas (2026)
Economies; Blitz et al. (2023) JFDS; Avramov, Cheng & Metzker (2023) Management
Science; DeMiguel, Garlappi & Uppal (2009) RFS; Bessembinder (2018) JFE; Dangl &
Halling (2012) JFE; Khandani & Lo (2007) JOIM; Nagel (2012) RFS;
Jahan-Parvar & Zikes (2019) FEDS 2019-051; Frazzini, Israel & Moskowitz (2018)
SSRN 3229719; Schwarz et al. (2025) JF. Inference: Künsch (1989); Politis &
Romano (1994); Newey & West (1987); Andrews (1991); Lo (2002); Ledoit & Wolf
(2008); Hansen & Hodrick (1980); White (2000); Hansen (2005); Romano & Wolf
(2005); Bailey & López de Prado (2014).
