# Stocks + multi-asset ETFs in the weekly Kalman top-1

**Research question:** Does the pooled weekly Kalman top-1 across US large-cap
stocks plus a pre-specified liquid multi-asset ETF list (equity, bonds,
commodities, real estate, currency), with asset-class dummies, beat the fixed
weekly stock-only top-1 on net CAGR at 5.4 bps per side, on both the full
sample and the holdout?

**Background / motivation:** The stock-only top-1 earns 43.1% net with Sharpe
1.032. Adding bond, commodity, real estate and currency ETFs gives the same
cross-sectional model assets whose trends can be strong when equities are
weak. The union panel currently contains only GLD; the ETF history must be
downloaded (yfinance 1.5.1 available). The current ETF list is a
**survivorship look-ahead**, and several ETFs start in 2004–2007.

**Hypotheses:**

- **H0:** the pooled model's net top-1 CAGR minus the stock-only benchmark's
  is ≤ 0.
- **H1 (alternative, directional):** the difference is > 0 on both the full
  sample and the holdout, because cross-asset trends add eligible high-score
  names in equity-weak periods.
- **Secondary:** net Sharpe, max drawdown, turnover, the ETF share of top-1
  picks.

**Population & unit of analysis:**

- **Unit:** one weekly top-1 position, which may be a stock or an ETF; weekly
  rebalance.
- **Universe:** the union stock panel (S&P 500 PIT + Nasdaq-100 current
  membership) plus the 25 ETFs below.
- **Period:** weekly entries 2015-01-01 → 2026-11-27; holdout 2025-11-01 →
  2026-11-27.

**Key variables (operationalized):**

- **ETF universe (pre-specified, 25):** equity SPY, QQQ, IWM, DIA, EFA, EEM;
  bonds TLT, IEF, SHY, LQD, HYG, TIP, BND, EMB; commodities GLD, SLV, USO,
  DBC, DBA, GSG; real estate VNQ, IYR; currency UUP, FXE, FXY.
  Asset class is a categorical dummy (equity is the dropped baseline; bond,
  commodity, real estate, currency = 4 dummies). The stock sector dummies are
  0 for ETFs; the stock asset-class dummy is equity.
- **Data:** yfinance daily adjusted OHLCV for the ETF list; the current list
  is fixed and pre-specified; the stock universe and NDX caveats unchanged.
- **Features:** the same 30 price/volume features computed on the ETF
  adjusted prices (momentum, volatility, `beta_252` against the same market
  proxy, drawdown distance, volume, etc.), plus the 10 stock sector dummies
  (zero for ETFs) and the 4 asset-class dummies; 44 features plus intercept.
- **Model:** the audited pooled adaptive Kalman; the same target `fwd5`,
  audited weekly timing, weekly rebalance, and 5.4 bps per side.
- **Outcome (primary):** net CAGR at 5.4 bps; the benchmark is the fixed
  weekly stock-only top-1. Sharpe and max drawdown are secondary.
- **Covariates / controls:** identical target, timing, execution and costs
  for stocks and ETFs; the only change is the ETF universe and the
  asset-class dummies.
- **Pre-specified sensitivities (reported, not decision-driving):** the
  minimal 10-ETF list; a stocks-only + ETF-proxy-feature variant; costs
  0/10/20 bps.

**What counts as an answer:** The pooled model is adoptable only if it beats
the stock-only benchmark on net CAGR on **both** the full sample and the
holdout, with the full-sample paired stationary-bootstrap 95% CI lower bound
> 0. Risk improvements alone do not satisfy this bar. Exact rules are frozen
in pre-registration.

**Scope & exclusions:**

- Out of scope: a point-in-time ETF universe (not available; the current list
  is the limitation); ETF-only trading; separate ETF models; shorting;
  changes to the stock features, timing, costs, or rebalance.
- Risks: current-list survivorship; yfinance adjusted-price current-vintage;
  the thin ETF cross-section (25 names vs ~500 stocks) and the pooled
  coefficients dominated by stocks; ETF spreads (HYG/EMB wider than 5.4
  bps); ETF inception dates; the winner's curse in top-1 selection; NDX
  current membership; low power.

**Open questions for prior-work survey:** cross-asset momentum/trend evidence
(bonds, commodities, currencies); multi-asset top-1 vs diversified
portfolios; ETF-universe survivorship; asset-class dummies and pooled
stock+ETF cross-sections; net-of-cost effect sizes.
