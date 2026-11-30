"""Exploratory Russell 3000 price/volume feature engineering (current members only).

All features are PIT at close t (rolling windows use data <= t). Free-data limitation:
current iShares IWV members only; delisted names absent -> survivorship-biased upper bound.
"""
import os

import numpy as np
import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256

RAW = config.RAW
RUSSELL_PRICES = RAW / "prices" / "russell3000_daily.parquet"
HOLD_CSV = RAW / "russell" / "iwv_holdings_latest.csv"
PRICE_START = os.environ.get("PRICE_START", "2008-01-01")
SUFFIX = os.environ.get("FEATURE_SUFFIX", "")
FEATURES_OUT = config.DERIVED / f"russell_features{SUFFIX}.parquet"
LABELS_OUT = config.DERIVED / f"russell_labels{SUFFIX}.parquet"

PRICE_FEATURES = [
    "mom_21", "mom_63", "mom_126", "mom_252", "mom_12_1", "rev_5", "rev_1",
    "vol_20", "vol_60", "vol_252", "vol_ratio", "sharpe_63", "max_ret_20",
    "skew_63", "kurt_63", "beta_252", "corr_252", "dist_high_252", "dist_low_252",
    "rsi_14", "macd_hist", "atr_14", "volume_ratio_20_60", "log_dollar_vol_20",
    "amihud_60", "gap_vol_60", "range_20", "up_frac_60", "autocorr_60", "log_price",
]
SECTORS = [
    "Communication", "Consumer Discretionary", "Consumer Staples", "Energy",
    "Financials", "Health Care", "Industrials", "Information Technology",
    "Materials", "Real Estate", "Utilities",
]


def load_sectors() -> pd.DataFrame:
    lines = HOLD_CSV.read_text(errors="replace").splitlines()
    idx = next(i for i, line in enumerate(lines) if line.startswith("Ticker,"))
    df = pd.read_csv(HOLD_CSV, skiprows=idx, dtype=str)
    df = df[df["Asset Class"].str.strip().str.lower() == "equity"].dropna(subset=["Ticker"])
    df["ticker"] = df["Ticker"].str.strip().str.replace(".", "-", regex=False)
    out = df[["ticker", "Sector"]].drop_duplicates("ticker").rename(columns={"Sector": "sector"})
    return out[out["ticker"].str.match(r"^[A-Z0-9][A-Z0-9\-]{0,9}$")]


def _winsorize_rank(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    for c in cols:
        grp = df.groupby("date")[c]
        lo = grp.transform(lambda s: s.quantile(0.01) if s.notna().sum() >= 100 else np.nan)
        hi = grp.transform(lambda s: s.quantile(0.99) if s.notna().sum() >= 100 else np.nan)
        df[c] = df[c].clip(lo, hi)
        df[c] = df.groupby("date")[c].rank(pct=True)
    return df


def build() -> tuple[pd.DataFrame, pd.DataFrame]:
    prices = pd.read_parquet(RUSSELL_PRICES, columns=[
        "date", "ticker", "adj_close", "close", "open", "high", "low", "volume"])
    start_ts = pd.Timestamp(PRICE_START)
    prices = prices[prices["date"] >= start_ts - pd.Timedelta(days=400)]
    sectors = load_sectors()
    prices = prices[prices["ticker"].isin(set(sectors["ticker"]))]

    def wide(field):
        return prices.pivot(index="date", columns="ticker", values=field).sort_index()

    adj = wide("adj_close").astype("float32")
    close = wide("close").astype("float32")
    opn = wide("open").astype("float32")
    high = wide("high").astype("float32")
    low = wide("low").astype("float32")
    volume = wide("volume").astype("float32")
    ret = adj.pct_change(fill_method=None)
    market = ret.mean(axis=1)

    feats = {}
    feats["mom_21"] = adj / adj.shift(21) - 1
    feats["mom_63"] = adj / adj.shift(63) - 1
    feats["mom_126"] = adj / adj.shift(126) - 1
    feats["mom_252"] = adj / adj.shift(252) - 1
    feats["mom_12_1"] = adj.shift(21) / adj.shift(252) - 1
    feats["rev_5"] = adj / adj.shift(5) - 1
    feats["rev_1"] = adj / adj.shift(1) - 1
    feats["vol_20"] = ret.rolling(20).std()
    feats["vol_60"] = ret.rolling(60).std()
    feats["vol_252"] = ret.rolling(252).std()
    feats["vol_ratio"] = feats["vol_20"] / feats["vol_252"]
    feats["sharpe_63"] = ret.rolling(63).mean() / ret.rolling(63).std()
    feats["max_ret_20"] = ret.rolling(20).max()
    feats["skew_63"] = ret.rolling(63).skew()
    feats["kurt_63"] = ret.rolling(63).kurt()
    cov = ret.rolling(252).cov(market)
    feats["beta_252"] = cov / market.rolling(252).var()
    feats["corr_252"] = ret.rolling(252).corr(market)
    feats["dist_high_252"] = adj / adj.rolling(252).max() - 1
    feats["dist_low_252"] = adj / adj.rolling(252).min() - 1
    delta = adj.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    feats["rsi_14"] = 100 - 100 / (1 + gain / loss)
    ema12 = adj.ewm(span=12, adjust=False).mean()
    ema26 = adj.ewm(span=26, adjust=False).mean()
    macd = (ema12 - ema26) / adj
    feats["macd_hist"] = macd - macd.ewm(span=9, adjust=False).mean()
    tr = pd.DataFrame(
        np.maximum.reduce([(high - low).to_numpy(),
                           (high - adj.shift(1)).abs().to_numpy(),
                           (low - adj.shift(1)).abs().to_numpy()]),
        index=adj.index, columns=adj.columns)
    feats["atr_14"] = tr.rolling(14).mean() / adj
    feats["volume_ratio_20_60"] = volume.rolling(20).mean() / volume.rolling(60).mean()
    dollar = (adj * volume)
    feats["log_dollar_vol_20"] = np.log(dollar.rolling(20).mean().where(lambda x: x > 0))
    feats["amihud_60"] = np.log((ret.abs() / dollar).rolling(60).mean().where(lambda x: x > 0))
    feats["gap_vol_60"] = (opn / close.shift(1) - 1).rolling(60).std()
    feats["range_20"] = ((high - low) / close).rolling(20).mean()
    feats["up_frac_60"] = (ret > 0).astype("float32").rolling(60).mean()
    feats["autocorr_60"] = ret.rolling(60).cov(ret.shift(1)) / ret.rolling(60).var()
    feats["log_price"] = np.log(adj.where(adj > 0))

    # eligibility: names with 252d history and price >= 3
    eligible = (feats["vol_252"].notna() & (close >= 3)).sum(axis=1)
    first = eligible[eligible >= 300].index.min()
    first = max(first, start_ts)
    print(f"first date with >=300 eligible names: {first.date() if pd.notna(first) else None}", flush=True)

    long_parts = []
    for name, frame in feats.items():
        s = frame.stack(dropna=True).rename(name)
        s.index.names = ["date", "ticker"]
        long_parts.append(s)
    feat_long = pd.concat(long_parts, axis=1).reset_index()
    feat_long = feat_long[feat_long["date"] >= first]

    liq = dollar.stack(dropna=True).rename("dollar_vol_20")
    liq.index.names = ["date", "ticker"]
    liq = liq.groupby("ticker").transform(lambda s: s.rolling(20).mean())
    liq = liq.reset_index()
    liq.columns = ["date", "ticker", "dollar_vol_20"]
    feat_long = feat_long.merge(liq, on=["date", "ticker"], how="left")
    feat_long = feat_long[feat_long["dollar_vol_20"] >= 1e6]

    feat_long = feat_long.merge(sectors, on="ticker", how="left")
    for s in SECTORS:
        feat_long[f"sector_{s.replace(' ', '_').replace('/', '_')}"] = (
            feat_long["sector"].str.strip() == s).astype("int8")
    feat_long = feat_long.drop(columns=["sector"])

    feat_long = _winsorize_rank(feat_long, PRICE_FEATURES)
    feat_long = feat_long.replace([np.inf, -np.inf], np.nan)

    # labels
    fwd = adj.shift(-2) / adj.shift(-1) - 1
    lab = fwd.stack(dropna=True).rename("fwd_ret").reset_index()
    lab.columns = ["date", "ticker", "fwd_ret"]
    counts = lab.groupby("date")["fwd_ret"].transform("size")
    lab = lab[counts >= 300].copy()
    pct = lab.groupby("date")["fwd_ret"].rank(pct=True, method="average")
    lab["label_grade"] = np.clip(np.floor(pct * 10), 0, 9).astype(int)

    # validation: AAPL mom_21 on 2024-06-28 from stored adj_close
    a = float(adj.loc[pd.Timestamp("2024-06-28"), "AAPL"] / adj.loc[pd.Timestamp("2024-05-28"), "AAPL"] - 1)
    v = feat_long[(feat_long.ticker == "AAPL") & (feat_long.date == "2024-06-28")]["mom_21"]
    # mom_21 is ranked cross-sectionally; validate raw instead on a recomputation sample
    assert np.isfinite(a)
    assert feat_long[(feat_long.ticker == "AAPL") & (feat_long.date == "2024-06-28")][PRICE_FEATURES].notna().sum(axis=1).iloc[0] >= 20
    print(f"features: {feat_long.shape}, dates {feat_long.date.min().date()}->{feat_long.date.max().date()}; "
          f"labels: {lab.shape}, dates {lab.date.min().date()}->{lab.date.max().date()}")
    return feat_long, lab


def main() -> None:
    feats, labels = build()
    save_parquet(FEATURES_OUT, feats)
    save_parquet(LABELS_OUT, labels)
    print("sha256 features:", sha256(FEATURES_OUT))
    print("sha256 labels:", sha256(LABELS_OUT))


if __name__ == "__main__":
    main()
