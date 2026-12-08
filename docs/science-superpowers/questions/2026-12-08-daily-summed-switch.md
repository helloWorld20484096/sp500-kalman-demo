# Daily-summed predictability with cost-aware mid-week switches

**Research question:** Does the daily log10 Kalman (the 40 features, the 1-day
log10 target, the daily adaptive filter) summed over the remaining week and
re-picked mid-week with a cost-aware switch beat the fixed weekly top-1 on net
CAGR at 5.4 bps per side, on both the full sample and the holdout?

**Background / motivation:** The weekly log10 return is the sum of the daily
log10 returns, so a daily model can be summed to a weekly prediction and
re-scored every day. The prior daily-vs-weekly study found the daily signal
itself absent (the daily top-1 underperformed); the overnight/intraday study
also failed; the weekly top-1's edge (43.1% net) is the only proven one. The
mid-week switch pays a round trip (~10.8 bps) that the remaining-week
predicted edge must clear. The log10 target's prior: the weekly log10 arm beat
the full sample by +3.3 pp but failed the holdout and CI.

**Hypotheses:**

- **H0:** the daily-summed arm's net top-1 CAGR minus the fixed weekly
  benchmark's is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0 on both the full
  sample and the holdout, because the daily updates and the cost-aware
  mid-week switches add information and avoid weak holds.
- **Secondary:** net Sharpe, max drawdown, the switch count, turnover, the
  cash/partial weeks.

**Population & unit of analysis:**

- **Unit:** one weekly book (the Monday-entry top-1) with at most one
  intraday-close-triggered switch per day, executed at the next open; the
  weekly rebalance resets the book.
- **Universe:** the union S&P 500 PIT + Nasdaq-100 current membership panel
  (NDX is a look-ahead upper bound).
- **Period:** 2015-01-01 → 2026-11-27; holdout 2025-11-01 → 2026-11-27.

**Key variables (operationalized):**

- **Daily model:** the 40 `MODEL_FEATURES`; the target `log10(1+fwd1)`; the
  audited adaptive Kalman (self-tuned q/r); the daily score `mu/sigma^2`; the
  predicted daily log10 mean `mu_d`; daily updates at the close; the warm-up
  from 1996.
- **Remaining-week prediction:** at day `d`, the sum of the predicted daily
  log10 returns over the remaining days. The unknown future days use the
  current features, so the sum is `mu_d × n_remaining`; the ranking is by the
  daily score (the common horizon factor does not change the ranking); the
  current holding's sum is computed the same way.
- **Switch rule:** if the new top-1's remaining-week sum minus the current
  holding's sum exceeds the round-trip cost (2×5.4 bps) plus a pre-specified
  margin, sell the current and buy the new at the next open; at most one
  switch per day; the weekly rebalance resets the book (the Friday-signal
  top-1 at Monday's open).
- **Outcome (primary):** net CAGR at 5.4 bps; the benchmark is the fixed
  weekly top-1. Sharpe and max drawdown are secondary.
- **Covariates / controls:** identical features, universe, timing, execution
  and costs; the only change is the daily-summed switch arm.
- **Pre-specified sensitivities (reported, not decision-driving):** the
  margin (0/10/20 bps), the switch frequency, the score vs mean ranking,
  simple vs log target, costs 0/10/20 bps, and a cash-after-switch variant.

**What counts as an answer:** The daily-summed arm is adoptable only if it
beats the fixed weekly benchmark on net CAGR on **both** the full sample and
the holdout, with the full-sample paired stationary-bootstrap 95% CI lower
bound > 0. Risk improvements alone do not satisfy this bar. Exact rules are
frozen in pre-registration.

**Scope & exclusions:**

- Out of scope: changing the 40 features; replacing the weekly model;
  the overnight/intraday split; the regime models; the ETF universe;
  shorting.
- Risks: the daily signal's absent edge (the prior daily-vs-weekly result);
  the summed daily noise; the mid-week stale features (the future days use
  the current features); the round-trip costs; the switch turnover/whipsaw;
  the log-target holdout failure; the winner's curse; NDX current membership;
  low power.

**Open questions for prior-work survey:** daily return predictability and
intra-week rebalancing evidence; horizon decomposition (daily sums vs the
direct weekly); the daily Kalman's absent edge; the cost-aware switching;
prior effect sizes.
