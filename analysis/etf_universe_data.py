"""ETF universe data: download, adjusted prices, weekly features, check."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from analysis import config

TICKERS = {
    "SPY": "equity", "QQQ": "equity", "IWM": "equity", "DIA": "equity",
    "EFA": "equity", "EEM": "equity",
    "TLT": "bond", "IEF": "bond", "SHY": "bond", "LQD": "bond",
    "HYG": "bond", "TIP": "bond", "BND": "bond", "EMB": "bond",
    "GLD": "commodity", "SLV": "commodity", "USO": "commodity",
    "DBC": "commodity", "DBA": "commodity", "GSG": "commodity",
    "VNQ": "real_estate", "IYR": "real_estate",
    "UUP": "currency", "FXE": "currency", "FXY": "currency",
}
CLASSES = ["bond", "commodity", "real_estate", "currency"]  # equity is baseline
RAW = config.RAW / "prices" / "etf_universe_daily.parquet"
META = config.RAW / "prices" / "etf_universe_daily.metadata.json"


def download() -> pd.DataFrame:
    import yfinance as yf
    raw = yf.download(list(TICKERS), start="1990-01-01", end="2026-12-01",
                      auto_adjust=False, group_by="ticker", threads=True,
                      progress=False)
    rows = []
    for t in TICKERS:
        if t not in raw.columns.get_level_values(0):
            continue
        d = raw[t].dropna(how="all")
        d = d.reset_index().rename(columns={
            "Date": "date", "Open": "open", "High": "high", "Low": "low",
            "Close": "close", "Adj Close": "adj_close", "Volume": "volume"})
        d["ticker"] = t
        d["asset_class"] = TICKERS[t]
        rows.append(d[["date", "ticker", "open", "high", "low", "close",
                       "adj_close", "volume", "asset_class"]])
    out = pd.concat(rows, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"]).dt.tz_localize(None)
    out = out.dropna(subset=["adj_close", "close"]).reset_index(drop=True)
    out.to_parquet(RAW, index=False)
    META.write_text(json.dumps({
        "source": "yfinance", "as_of": "2026-12-08",
        "tickers": list(TICKERS), "rows": int(len(out)),
        "first": str(out["date"].min().date()),
        "last": str(out["date"].max().date()),
    }, indent=2))
    return out


PRICE_START = "1994-06-01"
UNION = config.PRICES
UNIVERSE = config.UNIVERSE_PARQUET
FEATURES_OUT = config.DERIVED / "etf_universe" / "etf_weekly.parquet"
SIGNAL = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"


def _wide(prices, field):
    return prices.pivot(index="date", columns="ticker", values=field).sort_index()


def _features(prices, market):
    adj, close, opn = (_wide(prices, f).astype("float32") for f in ("adj_close", "close", "open"))
    high, low, volume = (_wide(prices, f).astype("float32") for f in ("high", "low", "volume"))
    ret = adj.pct_change(fill_method=None)
    f = {}
    f["mom_21"] = adj / adj.shift(21) - 1
    f["mom_63"] = adj / adj.shift(63) - 1
    f["mom_126"] = adj / adj.shift(126) - 1
    f["mom_252"] = adj / adj.shift(252) - 1
    f["mom_12_1"] = adj.shift(21) / adj.shift(252) - 1
    f["rev_5"] = adj / adj.shift(5) - 1
    f["rev_1"] = adj / adj.shift(1) - 1
    f["vol_20"] = ret.rolling(20).std()
    f["vol_60"] = ret.rolling(60).std()
    f["vol_252"] = ret.rolling(252).std()
    f["vol_ratio"] = f["vol_20"] / f["vol_252"]
    f["sharpe_63"] = ret.rolling(63).mean() / ret.rolling(63).std()
    f["max_ret_20"] = ret.rolling(20).max()
    f["skew_63"] = ret.rolling(63).skew()
    f["kurt_63"] = ret.rolling(63).kurt()
    f["beta_252"] = ret.rolling(252).cov(market) / market.rolling(252).var()
    f["corr_252"] = ret.rolling(252).corr(market)
    f["dist_high_252"] = adj / adj.rolling(252).max() - 1
    f["dist_low_252"] = adj / adj.rolling(252).min() - 1
    delta = adj.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    f["rsi_14"] = 100 - 100 / (1 + gain / loss)
    ema12 = adj.ewm(span=12, adjust=False).mean()
    ema26 = adj.ewm(span=26, adjust=False).mean()
    macd = (ema12 - ema26) / adj
    f["macd_hist"] = macd - macd.ewm(span=9, adjust=False).mean()
    tr = pd.DataFrame(np.maximum.reduce([(high - low).to_numpy(),
                                         (high - adj.shift(1)).abs().to_numpy(),
                                         (low - adj.shift(1)).abs().to_numpy()]),
                      index=adj.index, columns=adj.columns)
    f["atr_14"] = tr.rolling(14).mean() / adj
    f["volume_ratio_20_60"] = volume.rolling(20).mean() / volume.rolling(60).mean()
    dollar = adj * volume
    f["log_dollar_vol_20"] = np.log(dollar.rolling(20).mean().where(lambda x: x > 0))
    f["amihud_60"] = np.log((ret.abs() / dollar).rolling(60).mean().where(lambda x: x > 0))
    f["gap_vol_60"] = (opn / close.shift(1) - 1).rolling(60).std()
    f["range_20"] = ((high - low) / close).rolling(20).mean()
    f["up_frac_60"] = (ret > 0).astype("float32").rolling(60).mean()
    f["autocorr_60"] = ret.rolling(60).cov(ret.shift(1)) / ret.rolling(60).var()
    f["log_price"] = np.log(adj.where(adj > 0))
    parts = []
    for name, frame in f.items():
        ser = frame.stack(dropna=True).rename(name)
        ser.index.names = ["date", "ticker"]
        parts.append(ser)
    return pd.concat(parts, axis=1).reset_index()


def _market():
    prices = pd.read_parquet(UNION, columns=["date", "ticker", "adj_close"])
    prices = prices[prices["date"] >= pd.Timestamp(PRICE_START)]
    adj = _wide(prices, "adj_close")
    return adj.pct_change(fill_method=None).mean(axis=1)


def _stock_raw():
    prices = pd.read_parquet(UNION, columns=["date", "ticker", "adj_close", "close",
                                             "open", "high", "low", "volume"])
    prices = prices[prices["date"] >= pd.Timestamp(PRICE_START)]
    feat = _features(prices, _market())
    uni = pd.read_parquet(UNIVERSE)
    uni = uni[uni["in_universe"]][["date", "ticker"]]
    feat = feat.merge(uni, on=["date", "ticker"], how="inner")
    dollar = _wide(prices, "adj_close") * _wide(prices, "volume")
    liq = dollar.stack(dropna=True).rename("dv")
    liq.index.names = ["date", "ticker"]
    liq = liq.groupby("ticker").transform(lambda s: s.rolling(20).mean()).reset_index()
    liq.columns = ["date", "ticker", "dv"]
    feat = feat.merge(liq, on=["date", "ticker"], how="left")
    return feat[feat["dv"] >= 1e6]


def build_weekly():
    from analysis.sp500_price_features import PRICE_FEATURES
    signal = pd.DatetimeIndex(
        pd.read_parquet(SIGNAL / "weekly_signal_dates.parquet")["signal_date"])
    calendar = pd.DatetimeIndex(pd.read_parquet(SIGNAL / "calendar.parquet")["date"])
    pos = {d: i for i, d in enumerate(calendar)}
    stock_raw = _stock_raw()
    stock_raw = stock_raw[stock_raw["date"].isin(set(signal))]
    stock_raw["date"] = pd.to_datetime(stock_raw["date"])

    etf = pd.read_parquet(RAW)
    etf["adj_open"] = etf["open"] * etf["adj_close"] / etf["close"]
    etf_feat = _features(etf, _market())
    etf_feat = etf_feat[etf_feat["date"].isin(set(signal))]
    etf_feat["date"] = pd.to_datetime(etf_feat["date"])
    etf_ao = _wide(etf, "adj_open")

    rows = []
    for d, g in etf_feat.groupby("date", sort=True):
        sg = stock_raw[stock_raw["date"] == d]
        if len(sg) < 50:
            continue
        i = pos.get(pd.Timestamp(d))
        if i is None or i + 6 >= len(calendar):
            continue
        for _, r in g.iterrows():
            t = r["ticker"]
            if t not in etf_ao.columns:
                continue
            try:
                p1 = etf_ao.iloc[i + 1][t]
                p6 = etf_ao.iloc[i + 6][t]
            except (KeyError, IndexError):
                continue
            if not (np.isfinite(p1) and np.isfinite(p6) and p1 > 0):
                continue
            rec = {"date": pd.Timestamp(d), "ticker": t,
                   "fwd5": float(p6 / p1 - 1.0), "asset_class": TICKERS.get(t, "other")}
            for f in PRICE_FEATURES:
                v = r.get(f, np.nan)
                s = sg[f].dropna()
                if len(s) < 50 or not np.isfinite(v):
                    rec[f] = np.nan
                    continue
                lo, hi = np.quantile(s, [0.01, 0.99])
                sc = s.clip(lo, hi)
                rec[f] = float((sc <= v).mean())
            for c in CLASSES:
                rec[f"class_{c}"] = 1.0 if TICKERS.get(t) == c else 0.0
            for s in ["Communication_Services", "Consumer_Discretionary",
                      "Consumer_Staples", "Energy", "Financials", "Health_Care",
                      "Industrials", "Information_Technology", "Materials", "Real_Estate"]:
                rec[f"sector_{s}"] = 0.0
            rows.append(rec)
    FEATURES_OUT.parent.mkdir(parents=True, exist_ok=True)
    out = pd.DataFrame(rows)
    t = out.pop("ticker")
    out.insert(1, "ticker", t)
    out.to_parquet(FEATURES_OUT, index=False)
    return out


def check() -> dict:
    d = pd.read_parquet(RAW)
    out = {
        "rows": int(len(d)),
        "tickers": int(d["ticker"].nunique()),
        "first": str(d["date"].min().date()),
        "last": str(d["date"].max().date()),
        "per_ticker_first": {
            t: str(g["date"].min().date())
            for t, g in d.groupby("ticker")
        },
    }
    assert out["tickers"] == 25
    return out


if __name__ == "__main__":
    if not RAW.exists():
        print("downloading...")
        download()
    print(json.dumps(check(), indent=2)[:2000])
    w = build_weekly()
    print("weekly ETF rows", len(w), "dates", w["date"].nunique(),
          "first", w["date"].min().date(), "last", w["date"].max().date())
    print("per-date count", w.groupby("date").size().describe().to_dict())
