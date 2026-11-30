"""Task 3 (v2): annual-statement PIT fundamental features on a daily grid.

Pre-registered feature list and lag rule:
docs/science-superpowers/preregistrations/2026-11-30-fundamental-ltr-top1-backtest-v2-annual.md
"""
import numpy as np
import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256

LEVEL_FEATURES = [
    "gp_a", "op_a", "net_margin", "gross_margin", "opex_ratio", "roe", "roa",
    "roic", "debt_to_equity", "net_debt_ebitda", "current_ratio", "cash_ratio",
    "interest_coverage", "asset_turnover", "accruals", "capex_intensity", "ocf_to_ni",
]
VALUATION_FEATURES = ["earnings_yield", "book_to_price", "fcf_yield", "log_mktcap"]
GROWTH_FEATURES = ["revenue_growth", "ni_growth", "eps_growth", "ocf_growth", "gross_margin_delta"]
EXTRA_FEATURES = ["roa_vol", "f_score"]
NUMERIC_FEATURES = LEVEL_FEATURES + VALUATION_FEATURES + GROWTH_FEATURES + EXTRA_FEATURES
SECTOR_DUMMIES = [
    "sector_Communication_Services", "sector_Consumer_Discretionary",
    "sector_Consumer_Staples", "sector_Energy", "sector_Financials",
    "sector_Health_Care", "sector_Industrials", "sector_Information_Technology",
    "sector_Materials", "sector_Real_Estate", "sector_Utilities",
]
MODEL_FEATURES = NUMERIC_FEATURES + SECTOR_DUMMIES[:-1]  # drop alphabetically last as reference


def _num(df: pd.DataFrame, name: str) -> pd.Series:
    if name in df.columns:
        return pd.to_numeric(df[name], errors="coerce")
    return pd.Series(np.nan, index=df.index, dtype=float)


def _safe_div(a, b) -> pd.Series:
    out = pd.to_numeric(a, errors="coerce") / pd.to_numeric(b, errors="coerce").replace(0, np.nan)
    return out.replace([np.inf, -np.inf], np.nan)


def _bin(cond: pd.Series, valid: pd.Series) -> pd.Series:
    return pd.Series(np.where(valid, cond.astype(float), np.nan), index=cond.index)


def compute_period_features(panel: pd.DataFrame) -> pd.DataFrame:
    """Per (ticker, period_end) annual features that do not need the daily price."""
    p = panel.sort_values(["ticker", "period_end"]).copy().reset_index(drop=True)

    revenue, gp, oi = _num(p, "Total Revenue"), _num(p, "Gross Profit"), _num(p, "Operating Income")
    ni, assets = _num(p, "Net Income Common Stockholders"), _num(p, "Total Assets")
    equity, debt = _num(p, "Stockholders Equity"), _num(p, "Total Debt")
    ebit, ebitda = _num(p, "EBIT"), _num(p, "EBITDA")
    pretax, tax = _num(p, "Pretax Income"), _num(p, "Tax Provision")
    ocf, capex = _num(p, "Operating Cash Flow"), _num(p, "Capital Expenditure")
    interest, ndebt = _num(p, "Interest Expense"), _num(p, "Net Debt")
    ca, cl = _num(p, "Current Assets"), _num(p, "Current Liabilities")
    cash, eps, shares = _num(p, "Cash And Cash Equivalents"), _num(p, "Diluted EPS"), _num(p, "Ordinary Shares Number")

    p["gp_a"] = _safe_div(gp, assets)
    p["op_a"] = _safe_div(oi, assets)
    p["net_margin"] = _safe_div(ni, revenue)
    p["gross_margin"] = _safe_div(gp, revenue)
    p["opex_ratio"] = _safe_div(revenue - oi, revenue)
    p["roe"] = _safe_div(ni, equity)
    p["roa"] = _safe_div(ni, assets)
    tax_rate = _safe_div(tax, pretax).clip(0, 0.5).fillna(0.21)
    p["roic"] = _safe_div(ebit * (1 - tax_rate), debt + equity)
    p["debt_to_equity"] = _safe_div(debt, equity)
    p["net_debt_ebitda"] = _safe_div(ndebt, ebitda.where(ebitda > 0))
    p["current_ratio"] = _safe_div(ca, cl)
    p["cash_ratio"] = _safe_div(cash, cl)
    p["interest_coverage"] = _safe_div(ebit, interest.where(interest > 0))
    p["asset_turnover"] = _safe_div(revenue, assets)
    p["accruals"] = _safe_div(ni - ocf, assets)
    p["capex_intensity"] = _safe_div(capex.abs(), revenue)
    p["ocf_to_ni"] = _safe_div(ocf, ni.where(ni > 0))
    p["shares"] = shares

    # Lagged values AFTER level features exist (prev inherits all computed columns)
    prev = p.groupby("ticker", group_keys=False).shift(1)
    rev_prev = _num(prev, "Total Revenue")
    ni_prev = _num(prev, "Net Income Common Stockholders")
    eps_prev = _num(prev, "Diluted EPS")
    ocf_prev = _num(prev, "Operating Cash Flow")
    gm_prev = pd.to_numeric(prev["gross_margin"], errors="coerce")

    p["revenue_growth"] = _safe_div(revenue, rev_prev) - 1
    p["ni_growth"] = pd.Series(np.where((ni > 0) & (ni_prev > 0), _safe_div(ni, ni_prev) - 1, np.nan), index=p.index)
    p["eps_growth"] = pd.Series(np.where((eps > 0) & (eps_prev > 0), _safe_div(eps, eps_prev) - 1, np.nan), index=p.index)
    p["ocf_growth"] = pd.Series(np.where((ocf > 0) & (ocf_prev > 0), _safe_div(ocf, ocf_prev) - 1, np.nan), index=p.index)
    p["gross_margin_delta"] = p["gross_margin"] - gm_prev

    # Piotroski F-score (NaN where a component is not computable)
    lev = _safe_div(debt, assets)
    lev_prev = _safe_div(_num(prev, "Total Debt"), _num(prev, "Total Assets"))
    ta_prev = _safe_div(rev_prev, _num(prev, "Total Assets"))
    roa_prev = pd.to_numeric(prev["roa"], errors="coerce")
    cr_prev = pd.to_numeric(prev["current_ratio"], errors="coerce")
    sh_prev = _num(prev, "Ordinary Shares Number")
    comp = pd.DataFrame(index=p.index)
    comp["roa_pos"] = _bin(p["roa"] > 0, p["roa"].notna())
    comp["cfo_pos"] = _bin(ocf > 0, ocf.notna())
    comp["droa_pos"] = _bin(p["roa"] > roa_prev, p["roa"].notna() & pd.Series(roa_prev).notna())
    comp["cfo_gt_roa"] = _bin(ocf > ni, ocf.notna() & ni.notna())
    comp["dlev_neg"] = _bin(lev < lev_prev, lev.notna() & lev_prev.notna())
    comp["dcur_pos"] = _bin(p["current_ratio"] > cr_prev, p["current_ratio"].notna() & pd.Series(cr_prev).notna())
    comp["no_issue"] = _bin(shares <= sh_prev, shares.notna() & pd.Series(sh_prev).notna())
    comp["dgm_pos"] = _bin(p["gross_margin"] > gm_prev, p["gross_margin"].notna() & pd.Series(gm_prev).notna())
    comp["dturn_pos"] = _bin(p["asset_turnover"] > ta_prev, p["asset_turnover"].notna() & ta_prev.notna())
    p["f_score"] = comp.sum(axis=1, skipna=True).where(comp.notna().sum(axis=1) >= 6)

    # ROA volatility across available annual history (last 5, min 3)
    p["roa_vol"] = p.groupby("ticker")["roa"].transform(lambda s: s.rolling(5, min_periods=3).std())

    p["avail_date"] = p["period_end"] + pd.Timedelta(days=config.LAG_A)
    keep = (["ticker", "period_end", "avail_date", "shares"]
            + LEVEL_FEATURES + GROWTH_FEATURES + EXTRA_FEATURES)
    return p[keep].copy()


def _winsorize_rank(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    out = df.copy()
    for c in cols:
        grp = out.groupby("date")[c]
        lo = grp.transform(lambda s: s.quantile(0.01) if s.notna().sum() >= 100 else np.nan)
        hi = grp.transform(lambda s: s.quantile(0.99) if s.notna().sum() >= 100 else np.nan)
        out[c] = out[c].clip(lo, hi)
        out[c] = out.groupby("date")[c].rank(pct=True)
    return out


def build_features() -> pd.DataFrame:
    panel = pd.read_parquet(config.PANEL_A)
    period_feats = compute_period_features(panel)

    universe = pd.read_parquet(config.UNIVERSE_PARQUET)
    prices = pd.read_parquet(config.PRICES, columns=["date", "ticker", "close"])
    grid = universe[universe["in_universe"]][["date", "ticker", "sector"]].merge(
        prices, on=["date", "ticker"], how="left")
    grid = grid.sort_values(["date", "ticker"])

    merged = pd.merge_asof(
        grid, period_feats.sort_values(["avail_date", "ticker"]),
        left_on="date", right_on="avail_date", by="ticker",
        direction="backward", allow_exact_matches=True,
    )

    raw = panel[["ticker", "period_end", "Net Income Common Stockholders",
                 "Stockholders Equity", "Free Cash Flow"]].copy()
    raw["avail_date"] = raw["period_end"] + pd.Timedelta(days=config.LAG_A)
    merged = pd.merge_asof(
        merged.sort_values(["date", "ticker"]),
        raw.sort_values(["avail_date", "ticker"]),
        left_on="date", right_on="avail_date", by="ticker",
        direction="backward", allow_exact_matches=True,
        suffixes=("", "_raw"),
    )

    mktcap = merged["close"] * merged["shares"]
    merged["earnings_yield"] = _safe_div(merged["Net Income Common Stockholders"], mktcap)
    merged["book_to_price"] = _safe_div(merged["Stockholders Equity"], mktcap)
    merged["fcf_yield"] = _safe_div(merged["Free Cash Flow"], mktcap)
    merged["log_mktcap"] = np.log(mktcap.where(mktcap > 0))

    for s in SECTOR_DUMMIES:
        merged[s] = (merged["sector"] == s.replace("sector_", "").replace("_", " ")).astype(int)

    # Validation (pre-transform): AAPL 2024-12-31 must use FY2024 annual values
    check = merged[(merged["ticker"] == "AAPL") & (merged["date"] == "2024-12-31")]
    assert len(check) == 1, "AAPL 2024-12-31 missing pre-transform"
    fy24 = panel[(panel["ticker"] == "AAPL") & (panel["period_end"] == "2024-09-30")].iloc[0]
    ref_nm = float(fy24["Net Income Common Stockholders"] / fy24["Total Revenue"])
    assert abs(float(check["net_margin"].iloc[0]) - ref_nm) < 1e-9, "AAPL net_margin formula mismatch"

    merged = merged.dropna(subset=["close"])
    merged = _winsorize_rank(merged, NUMERIC_FEATURES)
    merged = merged.replace([np.inf, -np.inf], np.nan)
    drop_cols = ["period_end", "period_end_raw", "avail_date", "avail_date_raw", "shares",
                 "close", "sector", "Net Income Common Stockholders", "Stockholders Equity",
                 "Free Cash Flow"]
    merged = merged.drop(columns=[c for c in drop_cols if c in merged.columns])
    return merged


def main() -> None:
    feats = build_features()
    window = feats[(feats["date"] >= pd.Timestamp(config.DEV_START)) &
                   (feats["date"] <= pd.Timestamp(config.HOLDOUT_END))]
    per_date = window.groupby("date")[NUMERIC_FEATURES].apply(
        lambda d: d.notna().sum(axis=1).ge(20).sum())
    assert per_date.min() >= config.UNIVERSE_MIN, f"coverage below 300: min={per_date.min()}"
    print(f"features: {feats.shape}, dates {feats.date.min().date()}->{feats.date.max().date()}, "
          f"valid>=20 non-null daily min={per_date.min()}, median={int(per_date.median())}")

    ranked = feats[NUMERIC_FEATURES]
    assert ranked.min().min() >= 0 and ranked.max().max() <= 1, "rank transform out of [0,1]"
    assert feats[(feats.ticker == "AAPL") & (feats.date == "2024-12-31")]["net_margin"].notna().all()

    save_parquet(config.FEATURES, feats)
    print("sha256:", sha256(config.FEATURES))


if __name__ == "__main__":
    main()
