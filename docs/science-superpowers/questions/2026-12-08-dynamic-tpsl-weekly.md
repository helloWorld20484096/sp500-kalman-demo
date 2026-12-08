# Close-based stop-loss on the weekly Kalman top-1

**Research question:** Does the weekly Kalman top-1 with a close-based
stop-loss at μ − z_sl·σ (z_sl = 1.5 primary; 1.0/2.0 sensitivities), **no
take-profit**, exit at the next open, cash until the next weekly rebalance
after a stop, and a maximum hold of one week improve risk-adjusted performance
(Sharpe and/or max drawdown) without materially lowering net CAGR versus the
fixed weekly top-1?

**Background / motivation:** The fixed weekly top-1 earns 43.1% net with
Sharpe 1.032 and max drawdown −57.4%. The daily-frequency levers failed
because the daily signal is absent. The prior-work review says stop-losses are
a risk tool, not a return tool: on the long-only leg, the best momentum stop
leaves mean return roughly unchanged while cutting volatility and drawdown,
and take-profit has no peer-reviewed support and truncates the right tail that
drives a top-1 book. Close-based triggers avoid daily-OHLC path ambiguity, and
immediate re-entry is the highest-whipsaw variant, so a cooldown to the next
weekly rebalance is the evidence-aligned design. The question informs whether
a disciplined intra-week risk exit should be added to the live weekly model.

**Hypotheses:**

- **H0:** the stop arm fails the risk-improvement test, or its net CAGR falls
  materially below the fixed weekly benchmark.
- **H1 (directional):** the stop arm improves Sharpe or max drawdown while
  keeping net CAGR within the non-inferiority margin, on both the full sample
  and the holdout.
- **Secondary:** net CAGR, volatility, turnover, stop-exit counts, time in
  cash. A CAGR gain alone without risk improvement does not satisfy this
  question's risk bar (it would be a different finding).

**Population & unit of analysis:**

- **Unit:** one weekly top-1 position with a daily close path; at most one name
  held at a time.
- **Universe:** S&P 500 PIT + Nasdaq-100 current membership (NDX is a
  look-ahead upper bound), the same union panel as the prior weekly study.
- **Period:** weekly entries 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.
- **Signal:** the audited weekly adaptive Kalman top-1 by μ/σ², with the
  stock-week's predicted μ and predictive σ.

**Key variables (operationalized):**

- **Stop level:** at entry, `SL = entry_price × (1 + μ − 1.5σ)`. The same
  weekly μ and σ are used; the level is re-anchored at each weekly entry and at
  a same-name hold-through.
- **Trigger:** check the **daily close**; if `close ≤ SL`, exit at the next
  open. If the next open is below the SL, fill at the open (gap fill).
- **After a stop:** hold cash until the next weekly entry. No intra-week
  re-entry.
- **Maximum hold:** exit at the next weekly entry open. If the new week's
  top-1 is the same name, hold through (no round trip) and reset the stop to
  the new week's levels.
- **Take-profit:** none.
- **Outcome (primary):** net Sharpe and net max drawdown at 5.4 bps per side,
  252-day annualization; net CAGR as the non-inferiority constraint. Every buy
  and sell is charged 5.4 bps; a weekly hold-through is 0 turnover.
- **Benchmark:** the fixed weekly top-1, five-day hold, same panel and
  per-side cost.
- **Covariates / controls:** identical weekly signal, features, state
  constants, universe, period and costs; no change to the ranking or model.
- **Pre-specified sensitivities (reported, not decision-driving):** z_sl ∈
  {1.0, 2.0}; costs 0/10/20 bps; +5 bps exit slippage; an intraday high/low
  touch variant as a robustness note.

**What counts as an answer:** The stop arm is adoptable only if, on **both**
the full sample and the holdout:
1. it improves Sharpe by at least **+0.05** or improves max drawdown by at
   least **5 pp** versus the fixed weekly benchmark, and
2. its net CAGR is not more than **5 pp** below the fixed weekly benchmark.
Otherwise the decision is no adoption. Exact thresholds are frozen in
pre-registration.

**Scope & exclusions:**

- Out of scope: take-profit, immediate same-day re-entry, intraday high/low
  triggers in the primary, top-k re-entry, daily re-ranking, shorting, sector
  models, execution-bridge changes.
- Risks: cash drag and whipsaw can lower CAGR; the predictive σ is the model's
  return uncertainty, not realized volatility, so the stop may trigger at the
  wrong frequency; the close trigger acts one day late; multiple z/cooldown
  choices; low power (about 60 pp/yr MDE).

**Open questions for prior-work survey:** stop-loss evidence in long-only
momentum and top-k; take-profit evidence; predictive-quantile vs
volatility-scaled stops; close-based vs intraday backtest conventions; gap
fills, delisting returns, re-entry and cost accounting.

## Prior-work survey (2026-12-08)

**Stops are risk-reduction tools, not return enhancers.** The central
framework is Kaminski & Lo (2014): under a random walk a 0/1 stop lowers
expected return; with positive serial correlation it can add value. On monthly
US equities certain stops added 50–100 bp/month during stop-out periods, and
on daily index futures one calibration raised return ~1.5%, cut volatility
~5%, and raised Sharpe by up to 20% (abstract-level summaries). Lo & Remorov
(2017) show tight stops lose to costs and need sufficiently high return
autocorrelation. Han, Zhou & Zhu (2016) is the most-cited momentum
application: a 10% intra-month stop on WML raises mean 0.99→1.69%/month, cuts
vol 6.01→4.58%, and cuts the worst month from −49.79% to −11.36% — but this is
long-short, and the benefit is mostly short-leg crash avoidance. On the
long-only winner leg, mean return is roughly unchanged (1.20→1.24%/month) while
volatility falls (7.82→6.14). Lei & Li (2009) find stops neither reduce nor
increase losses except for wide trailing stops; Clare et al. (2013) find
stop-loss rules add no value on the S&P 500 and that frequent trading damages
wealth; Macrae (2005) notes stops can raise portfolio volatility and require
leverage.

**Take-profit has no supportive peer-reviewed momentum evidence.**
Warburton & Zhang (2006) call take-profit barriers "theoretically
unattractive"; Osler (2005) shows take-profit orders are negative-feedback
trades (a reversal bet against momentum); Bessembinder (2018) shows ~4% of
stocks create all net wealth, so a +2σ target truncates the right tail that
drives a top-1 book; Grinblatt & Han (2005) link momentum to premature
winner-selling. This is why the revised design has no take-profit.

**Calibration.** μ ± zσ is a quantile rule only if the predictive distribution
is calibrated (z=1 ≈ 16th percentile; z=2 ≈ 97.7th). Volatility scaling is
better supported for sizing: Barroso & Santa-Clara (2015) raise momentum
Sharpe from 0.53 to 0.97 and cut max drawdown from 83% to 54% (summary
figures); Moreira & Muir (2017) find vol-managed portfolios add about 25% to
market Sharpe, with later replication caveats. Han, Liu, Xu & Zhou (2025, WP)
find Sharpe-ratio (mean/variance) timing beats vol timing, and a stop adds
further, supporting joint μ/σ conditioning, but only in market timing. Quantile
stop implementations are confined to theses/conference work. The z values are
pre-specified, not tuned.

**Backtest methodology.** Daily OHLC tells whether a price traded, not in what
order or at what fill. The academic stop literature evaluates at period
boundaries (Kaminski & Lo 2014), which is why the revised primary uses a
close-based trigger. Han–Zhou–Zhu use a daily close-triggered stop with
re-entry delayed to month-end; Klement (2013) shows the re-entry rule
materially changes conclusions, so the cooldown-to-next-week is part of the
treatment. Osler (2005) shows stop orders trigger in cascades, so the trigger
price is not a guaranteed fill; gap fills and slippage matter. Sullivan,
Timmermann & White (1999), Bailey et al. (2014, 2017) and Arnott, Harvey &
Markowitz (2019) impose multiple-testing, deflated-Sharpe and PBO discipline on
the z surface. Shumway (1997) and Shumway & Warther (1999) show missing
delisting returns average about −30% (NYSE/AMEX) and −55% (Nasdaq
performance delistings), a left-tail bias that matters for a stop rule.
Blume & Stambaugh (1983) warn that close-price returns carry bid-ask bounce.
Novy-Marx & Velikov (2016) and Frazzini, Israel & Moskowitz (2018) set the cost
context: high-turnover rules rarely survive, and large-cap implementation
shortfall is about 9–15 bps.

**Relation to prior work.** No in-house stop-loss or take-profit study exists.
This study is an extension of the weekly model to risk-managed holding, and it
is explicitly a risk-improvement test, not a return-enhancement test.

**Design implications adopted.**

1. Stop-only, no take-profit.
2. Close-based trigger, exit at the next open; intraday touch is a robustness
   note, not the primary.
3. Wide stop (z_sl = 1.5 primary; 1.0/2.0 sensitivities) to avoid whipsaw.
4. Cooldown: cash until the next weekly rebalance, no intra-week re-entry.
5. Risk-improvement success bar (Sharpe +0.05 or MDD +5 pp) with a 5 pp CAGR
   non-inferiority margin.
6. Report the full z surface, cost sensitivity, stop-exit counts, time in cash,
   and a close-only/next-open slippage check.

**Key citations.** Kaminski & Lo (2014), *J Financial Markets* 18:234–254,
doi:10.1016/j.finmar.2013.07.001. Lo & Remorov (2017), *J Financial Markets*
34:1–15, doi:10.1016/j.finmar.2017.02.003. Han, Zhou & Zhu (2016), SSRN
2407199 (journal publication unconfirmed). Lei & Li (2009); Clare, Seaton,
Smith & Thomas (2013) (details via survey; citations unverified). Macrae
(2005), *AIMA Journal* (industry). Warburton & Zhang (2006), *Computers &
Operations Research* 33(1):32–42, doi:10.1016/j.cor.2004.06.001. Osler (2005),
*J International Money and Finance* 24(2):219–241,
doi:10.1016/j.jimonfin.2004.12.002. Bessembinder (2018), *J Financial
Economics* 129(3):440–457, doi:10.1016/j.jfineco.2018.06.004. Grinblatt & Han
(2005), *J Financial Economics* 78(2):311–339 (DOI unverified). Barroso &
Santa-Clara (2015), *J Financial Economics* (details via survey). Moreira &
Muir (2017), *Journal of Finance*. Han, Liu, Xu & Zhou (2025, working paper;
summary). Klement (2013), *Journal of Trading* 8(4):44–53,
doi:10.3905/jot.2013.8.4.044. Sullivan, Timmermann & White (1999), *Journal of
Finance*. Bailey et al. (2014), *Notices AMS* 61(5):458–471,
doi:10.1090/noti1105; Bailey et al. (2017), *Journal of Computational
Finance*. Shumway (1997), *Journal of Finance*. Shumway & Warther (1999),
*Journal of Finance*. Blume & Stambaugh (1983), *J Financial Economics*
12(3):387–404, doi:10.1016/0304-405X(83)90056-9. Novy-Marx & Velikov (2016),
*RFS* 29(1):104–147, doi:10.1093/rfs/hhv063. Frazzini, Israel & Moskowitz
(2018), SSRN 3229719. Platform stop/target conventions: TradingView Pine
strategy broker emulator, backtesting.py docs, vectorbt portfolio API,
Backtrader order execution, Zipline (documentation; details via survey).
