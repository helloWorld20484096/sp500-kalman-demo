"""Compact technical-indicator set at weekly signal dates (10 indicators).

Indicators are computed on daily adjusted OHLCV, sampled at each week's last trading day,
then cross-sectionally ranked. Most are correlated with existing momentum/vol/range features;
the study reports redundancy and incremental IC before any model use.
"""
import numpy as np
import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256

OUT = config.DERIVED / "tech_weekly.parquet"
TECH = [
    "bb_pctb_20", "stoch_k_14", "williams_r_14", "cci_20", "obv_slope_20",
    "mfi_14", "donchian_pos_20", "cmf_20", "ulcer_14", "keltner_pos_20",
]


def weekly_dates(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    d = pd.Series(dates)
    iso = d.dt.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    return pd.DatetimeIndex(d.groupby(key).max().sort_values().values)


def build() -> pd.DataFrame:
    p = pd.read_parquet(config.DERIVED / "sp500_combined_prices.parquet",
                        columns=["date", "ticker", "adj_close", "close", "high", "low", "volume"])
    p = p[(p["date"] >= "1994-01-01") & (p["close"] > 0)]
    piv = lambda c: p.pivot(index="date", columns="ticker", values=c).sort_index()
    adj, close, high, low, vol = piv("adj_close"), piv("close"), piv("high"), piv("low"), piv("volume")
    adj = adj.astype("float32"); high = (high * adj / close).astype("float32")
    low = (low * adj / close).astype("float32"); vol = vol.astype("float32").fillna(0)

    feats = {}
    sma20 = adj.rolling(20).mean(); std20 = adj.rolling(20).std()
    feats["bb_pctb_20"] = (adj - sma20) / (2 * std20)
    lo14, hi14 = low.rolling(14).min(), high.rolling(14).max()
    rng14 = (hi14 - lo14).replace(0, np.nan)
    feats["stoch_k_14"] = (adj - lo14) / rng14
    feats["williams_r_14"] = (hi14 - adj) / rng14
    tp = (high + low + adj) / 3
    sma_tp, std_tp = tp.rolling(20).mean(), tp.rolling(20).std()
    feats["cci_20"] = (tp - sma_tp) / (0.015 * std_tp)
    obv = (np.sign(adj.diff()).fillna(0) * vol).cumsum()
    t = pd.Series(np.arange(len(obv)), index=obv.index)
    cov = obv.rolling(20).cov(t); var = t.rolling(20).var()
    feats["obv_slope_20"] = (cov / var) / vol.rolling(20).mean().replace(0, np.nan)
    pos = (tp.diff() > 0) * tp * vol
    neg = (tp.diff() < 0) * tp * vol
    mfr = pos.rolling(14).sum() / neg.rolling(14).sum().replace(0, np.nan)
    feats["mfi_14"] = (100 - 100 / (1 + mfr)) / 100
    lo20, hi20 = low.rolling(20).min(), high.rolling(20).max()
    feats["donchian_pos_20"] = (adj - lo20) / (hi20 - lo20).replace(0, np.nan)
    mfv = ((adj - low) - (high - adj)) / (high - low).replace(0, np.nan)
    feats["cmf_20"] = (mfv * vol).rolling(20).sum() / vol.rolling(20).sum().replace(0, np.nan)
    dd = 100 * (adj / adj.rolling(14).max() - 1)
    feats["ulcer_14"] = np.sqrt((dd ** 2).rolling(14).mean())
    ema20 = adj.ewm(span=20, adjust=False).mean()
    tr = pd.DataFrame(np.maximum.reduce([(high - low).to_numpy(),
                                         (high - adj.shift(1)).abs().to_numpy(),
                                         (low - adj.shift(1)).abs().to_numpy()]),
                      index=adj.index, columns=adj.columns)
    feats["keltner_pos_20"] = (adj - ema20) / (2 * tr.rolling(20).mean())

    wd = weekly_dates(pd.DatetimeIndex(adj.index))
    parts = []
    for name, frame in feats.items():
        fw = frame.reindex(wd).stack(dropna=True).rename(name)
        fw.index.names = ["date", "ticker"]
        parts.append(fw)
    out = pd.concat(parts, axis=1).reset_index()
    for c in TECH:
        grp = out.groupby("date")[c]
        lo = grp.transform(lambda s: s.quantile(0.01) if s.notna().sum() >= 100 else np.nan)
        hi = grp.transform(lambda s: s.quantile(0.99) if s.notna().sum() >= 100 else np.nan)
        out[c] = out[c].clip(lo, hi)
        out[c] = out.groupby("date")[c].rank(pct=True)
    print(f"technical weekly: {out.shape}, dates {out.date.min().date()}->{out.date.max().date()}")
    return out


def main():
    df = build()
    save_parquet(OUT, df)
    print("sha256:", sha256(OUT))


if __name__ == "__main__":
    main()
