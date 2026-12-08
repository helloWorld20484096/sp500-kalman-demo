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

## Prior-work survey (2026-12-08)

**Bottom line.** The literature supports cross-asset momentum/trend as a
**diversified, volatility-scaled** strategy; it does not support picking one
best asset each week. For the 25-ETF extension, the decisive risks are
optimizer's-curse selection bias in the top-1, survivorship in the current ETF
list, and per-ETF costs that 5.4 bps understates. The user keeps the top-1
primary; the top-k (3/5/10), per-ETF costs, optimizer's-curse, and
survivorship diagnostics are reported, and any beat is explicitly a
survivor-set upper bound.

**Cross-asset trend.** Moskowitz, Ooi & Pedersen (2012) find return
persistence at 1-12 months in 58 liquid futures across equity, currency,
commodity and bond markets; a diversified TSMOM portfolio earns abnormal
returns with little standard-factor exposure [S]. Asness, Moskowitz &
Pedersen (2013) find value and momentum "everywhere" with a common factor
structure and global funding-liquidity risk; asset-class dummies will not
absorb the common factor. Hurst, Ooi & Pedersen (2017) report 11.0% annualized
net, Sharpe 0.76, positive in every decade for a diversified 67-market,
volatility-targeted TSMOM [S]. Huang, Li, Wang & Zhou (2020) replicate MOP
asset-by-asset: 47/55 assets have t < 1.65, mean R^2 ~0.39%, out-of-sample R^2
negative for 45/55; the pooled t = 4.34 falls below bootstrap critical values;
TSMOM is indistinguishable from a historical-mean strategy. Asset-level trend
is weak; a weekly top-1 model claims much more than the data support.
Pitkajarvi, Suominen & Vaittinen (2020) find bond-equity cross-asset signals:
past bond returns positively predict equity returns and past equity returns
negatively predict bond returns; the cross-asset Sharpe is 45% above TSMOM
[S]. The ETF cross-section has momentum: Li, Teo & Yang (2020) find a
value-weighted long-short Carhart alpha up to 1.20%/month, orthogonal to stock
momentum, concentrated in high-idiosyncratic-volatility ETFs [S]; Gong &
Muller (2026) find a long-short decile spread of 0.76%/month (t = 2.76),
stronger in less liquid ETFs [S]. These are diversified deciles, not top-1.

**Survivorship.** Sherrill & Stark (2018) find one in four ETFs ever created
has liquidated (549/2,115, 2006-2016) [S]; US closures were about 246-253 in
2023, 186 in 2024, and 217 by mid-August 2025 (ETF.com/Barron's, Morningstar
[S]). Blitz & Vidojevic (2021), using a survivorship-bias-free US equity ETF
sample, find ETFs collectively lag the market by about as much as active
funds, and most factor ETFs fail to beat it [S]. The current 25-name list is
the survivor set; its full-sample CAGR is an upper bound. Yahoo Finance has
no closed ETFs, so this is a data gap; point-in-time options are CRSP's
survivorship-bias-free fund database, Morningstar closed funds, and
Bloomberg/FactSet delisted securities [S]. The adjusted close is
current-vintage total-return adjusted, not point-in-time, and carries no
delisting return or NAV premium/discount; the universe bias dominates the
price-adjustment issue.

**Costs.** SEC (2019) time-weighted quoted spreads: US equity 3 bp, taxable
bond 4 bp, commodities 6 bp, international equity 7 bp, muni 10 bp, allocation
21 bp [S]. Marshall, Nguyen & Visaltanachoti (2018) average effective spreads:
currency 11.5 bp, US equity 13.9 bp, taxable bond 15.0 bp, commodity 15.8 bp,
allocation 39.1 bp [S]. Petajisto (2017) finds average ETF premiums of 6-14
bp with ~50 bp volatility; international equity and illiquid corporate/muni
bonds 50-160 bp; stress widens further (March 2020 IG bond ETF discounts ~300
bp) [S]. 5.4 bps per side is plausible for SPY/QQQ/TLT/IEF/LQD/GLD, too low
for EMB/HYG/DBA/GSG/USO/FXE/FXY, and fails in stress. At 5.4 bps one-way,
100% weekly replacement costs ~5.6%/yr; 50% replacement ~2.8%.

**Design.** The optimizer's curse (Smith & Winkler 2006) makes the maximum of
noisy estimates upward biased; with 25 exchangeable assets the expected max is
~2 standard deviations above the mean. Report top-k (3/5/10) and a deflated
Sharpe/reality check (Bailey et al. 2014). Asset-class dummies plus asset
fixed effects and class-specific slopes; Hjalmarsson (2010) shows pooled
fixed-effects inference is badly oversized. mu/sigma^2 is an unconstrained
weight, so SHY/IEF/FXE can dominate; rank by mu/sigma or vol-normalize and cap
leverage. Require a point-in-time universe, per-ETF costs, and a holdout; the
common sample starts ~2007 (HYG/BND/EMB/DBA/UUP/FXY), covering one inflation
shock. On the beat-CAGR bar, a full-sample beat driven by 2008/2022 is
concentration risk; the defensible claim is top-1 beating top-k out-of-sample
net of asset-specific costs.

**Relation to prior work.** No in-house ETF/multi-asset study exists; the
stock-only weekly arm is the benchmark. The ETF extension is new and its
current-list survivorship is accepted as an upper-bound limitation.

**Key citations.** Moskowitz, Ooi & Pedersen (2012), *JFE* 104(2):228-250.
Asness, Moskowitz & Pedersen (2013), *Journal of Finance* 68(3):929-985.
Hurst, Ooi & Pedersen (2017), *Journal of Portfolio Management* (details via
survey). Huang, Li, Wang & Zhou (2020), *JFE* (details via survey).
Pitkajarvi, Suominen & Vaittinen (2020), *JFE* (details via survey). Li, Teo
& Yang (2020), working paper. Gong & Muller (2026), *Journal of Empirical
Finance* (details via survey). Sherrill & Stark (2018), *JEF* 48:357-373,
doi:10.1016/j.jempfin.2018.07.007. Blitz & Vidojevic (2021), *JAI*
23(3):81-99, doi:10.3905/jai.2020.1.116. Elton, Gruber & Blake (1996), *RFS*
9(4):1097-1120, doi:10.1093/rfs/9.4.1097. Marshall, Nguyen &
Visaltanachoti (2018), *JIFMIM* 55:94-111,
doi:10.1016/j.intfin.2018.02.011. Petajisto (2017), *FAJ* 73(1):24-54.
Smith & Winkler (2006), *Management Science* 52(3):311-322,
doi:10.1287/mnsc.1050.0451. Hjalmarsson (2010), *JFQA* 45(1):49-80.
Bailey et al. (2014), *Notices of the AMS* 61(5):458-471. ICI (2025);
SEC (2019) Exchange-Traded Funds release (details via survey).
