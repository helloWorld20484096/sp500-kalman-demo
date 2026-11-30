"""S&P 500 max-period price/volume features (current constituents only; PIT membership filter).

Free-data limitation: prices exist only for today's 503 members; delisted/removed names absent.
Start 1996 (>=150 current-name members). Extremely survivorship-biased -> exploratory only.
"""
import os

import numpy as np
import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256

PRICE_FILE = os.environ.get("SP500_PRICE_FILE", str(config.PRICES))
UNIVERSE_FILE = os.environ.get("SP500_UNIVERSE_FILE", str(config.UNIVERSE_PARQUET))
SUFFIX = os.environ.get("SP500_FEATURE_SUFFIX", "")
FEATURES_OUT = config.DERIVED / f"sp500_price_features{SUFFIX}.parquet"
LABELS_OUT = config.DERIVED / f"sp500_price_labels{SUFFIX}.parquet"
PRICE_START = "1994-06-01"   # lookback padding before the 1996 start
MIN_NAMES = 150

PRICE_FEATURES = [
    "mom_21", "mom_63", "mom_126", "mom_252", "mom_12_1", "rev_5", "rev_1",
    "vol_20", "vol_60", "vol_252", "vol_ratio", "sharpe_63", "max_ret_20",
    "skew_63", "kurt_63", "beta_252", "corr_252", "dist_high_252", "dist_low_252",
    "rsi_14", "macd_hist", "atr_14", "volume_ratio_20_60", "log_dollar_vol_20",
    "amihud_60", "gap_vol_60", "range_20", "up_frac_60", "autocorr_60", "log_price",
]
SECTORS = ["Communication Services", "Consumer Discretionary", "Consumer Staples", "Energy",
           "Financials", "Health Care", "Industrials", "Information Technology", "Materials",
           "Real Estate", "Utilities"]
MODEL_FEATURES = PRICE_FEATURES + [f"sector_{s.replace(' ', '_')}" for s in SECTORS[:-1]]


def _winsorize_rank(df, cols):
    for c in cols:
        grp = df.groupby("date")[c]
        lo = grp.transform(lambda s: s.quantile(0.01) if s.notna().sum() >= 100 else np.nan)
        hi = grp.transform(lambda s: s.quantile(0.99) if s.notna().sum() >= 100 else np.nan)
        df[c] = df[c].clip(lo, hi)
        df[c] = df.groupby("date")[c].rank(pct=True)
    return df


def build():
    prices = pd.read_parquet(PRICE_FILE, columns=["date", "ticker", "adj_close", "close",
                                                  "open", "high", "low", "volume"])
    prices = prices[prices["date"] >= pd.Timestamp(PRICE_START)]

    def wide(field):
        return prices.pivot(index="date", columns="ticker", values=field).sort_index()

    adj, close, opn = wide("adj_close").astype("float32"), wide("close").astype("float32"), wide("open").astype("float32")
    high, low, volume = wide("high").astype("float32"), wide("low").astype("float32"), wide("volume").astype("float32")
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
    feats["beta_252"] = ret.rolling(252).cov(market) / market.rolling(252).var()
    feats["corr_252"] = ret.rolling(252).corr(market)
    feats["dist_high_252"] = adj / adj.rolling(252).max() - 1
    feats["dist_low_252"] = adj / adj.rolling(252).min() - 1
    delta = adj.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    feats["rsi_14"] = 100 - 100 / (1 + gain / loss)
    ema12 = adj.ewm(span=12, adjust=False).mean(); ema26 = adj.ewm(span=26, adjust=False).mean()
    macd = (ema12 - ema26) / adj
    feats["macd_hist"] = macd - macd.ewm(span=9, adjust=False).mean()
    tr = pd.DataFrame(np.maximum.reduce([(high - low).to_numpy(),
                                         (high - adj.shift(1)).abs().to_numpy(),
                                         (low - adj.shift(1)).abs().to_numpy()]),
                      index=adj.index, columns=adj.columns)
    feats["atr_14"] = tr.rolling(14).mean() / adj
    feats["volume_ratio_20_60"] = volume.rolling(20).mean() / volume.rolling(60).mean()
    dollar = adj * volume
    feats["log_dollar_vol_20"] = np.log(dollar.rolling(20).mean().where(lambda x: x > 0))
    feats["amihud_60"] = np.log((ret.abs() / dollar).rolling(60).mean().where(lambda x: x > 0))
    feats["gap_vol_60"] = (opn / close.shift(1) - 1).rolling(60).std()
    feats["range_20"] = ((high - low) / close).rolling(20).mean()
    feats["up_frac_60"] = (ret > 0).astype("float32").rolling(60).mean()
    feats["autocorr_60"] = ret.rolling(60).cov(ret.shift(1)) / ret.rolling(60).var()
    feats["log_price"] = np.log(adj.where(adj > 0))

    eligible = (feats["vol_252"].notna() & (close >= 3)).sum(axis=1)
    first = eligible[eligible >= MIN_NAMES].index.min()
    print(f"first date with >={MIN_NAMES} eligible names: {first.date()}", flush=True)

    parts = []
    for name, frame in feats.items():
        s = frame.stack(dropna=True).rename(name)
        s.index.names = ["date", "ticker"]
        parts.append(s)
    feat = pd.concat(parts, axis=1).reset_index()
    feat = feat[feat["date"] >= first]

    liq = dollar.stack(dropna=True).rename("dollar_vol_20")
    liq.index.names = ["date", "ticker"]
    liq = liq.groupby("ticker").transform(lambda s: s.rolling(20).mean()).reset_index()
    liq.columns = ["date", "ticker", "dollar_vol_20"]
    feat = feat.merge(liq, on=["date", "ticker"], how="left")
    feat = feat[feat["dollar_vol_20"] >= 1e6]

    uni = pd.read_parquet(UNIVERSE_FILE)
    uni = uni[uni["in_universe"]][["date", "ticker"]]
    feat = feat.merge(uni, on=["date", "ticker"], how="inner")

    sec = pd.read_csv(config.SP500_CSV, usecols=["Symbol", "GICS Sector"])
    sec["ticker"] = sec["Symbol"].str.replace(".", "-", regex=False)
    feat = feat.merge(sec.rename(columns={"GICS Sector": "sector"})[["ticker", "sector"]],
                      on="ticker", how="left")
    for s in SECTORS:
        feat[f"sector_{s.replace(' ', '_')}"] = (feat["sector"].str.strip() == s).astype("int8")
    feat = feat.drop(columns=["sector"])

    feat = _winsorize_rank(feat, PRICE_FEATURES).replace([np.inf, -np.inf], np.nan)

    fwd = adj.shift(-2) / adj.shift(-1) - 1
    lab = fwd.stack(dropna=True).rename("fwd_ret").reset_index()
    lab.columns = ["date", "ticker", "fwd_ret"]
    lab = lab.merge(uni, on=["date", "ticker"], how="inner")
    counts = lab.groupby("date")["fwd_ret"].transform("size")
    lab = lab[counts >= MIN_NAMES].copy()
    pct = lab.groupby("date")["fwd_ret"].rank(pct=True, method="average")
    lab["label_grade"] = np.clip(np.floor(pct * 10), 0, 9).astype(int)

    per_date = feat.groupby("date")[PRICE_FEATURES].apply(
        lambda d: d.notna().sum(axis=1).ge(20).sum())
    print(f"features: {feat.shape}, dates {feat.date.min().date()}->{feat.date.max().date()}, "
          f"daily >=20-feature names min={per_date.min()} median={int(per_date.median())}; "
          f"labels: {lab.shape}")
    return feat, lab


def main():
    feat, lab = build()
    save_parquet(FEATURES_OUT, feat)
    save_parquet(LABELS_OUT, lab)
    print("sha256 features:", sha256(FEATURES_OUT))
    print("sha256 labels:", sha256(LABELS_OUT))


if __name__ == "__main__":
    main()
