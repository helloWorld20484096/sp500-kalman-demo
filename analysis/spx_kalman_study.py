"""EXPLORATORY S&P 500 index timing with the self-tuning Kalman filter (single time series).

Signal: Friday close features -> execute next open -> hold 5 trading days (open-to-open).
Model: dynamic linear regression, adaptive q/r (same scheme as the stock KF).
Strategy: long the index if predicted return > 0, else cash; costs per switch.
Caveat: perp/CFD funding, leverage, and liquidation are NOT modelled; final-vintage FRED.
"""
import json
import math

import numpy as np
import pandas as pd
import yfinance as yf

from analysis import config
from analysis.io import save_json, save_parquet
from analysis.adaptive_kalman import ALPHA, Q0, R0, Q_MIN, Q_MAX, R_MIN, R_MAX, P0

OUT = config.RESULTS.parent / "2026-12-01-spx-kalman-exploratory"
PRICE = config.RAW / "prices" / "spx_daily.parquet"
HOLD_START, HOLD_END = "2025-11-01", "2026-11-27"
COST_BPS = 5.0


def fetch_index() -> pd.DataFrame:
    if PRICE.exists():
        return pd.read_parquet(PRICE)
    h = yf.Ticker("^GSPC").history(period="max", auto_adjust=False)
    h = h.reset_index().rename(columns={"Date": "date", "Open": "open", "High": "high",
                                        "Low": "low", "Close": "close", "Volume": "volume"})
    h["date"] = pd.to_datetime(h["date"]).dt.tz_localize(None)
    h = h[["date", "open", "high", "low", "close", "volume"]]
    PRICE.parent.mkdir(parents=True, exist_ok=True)
    save_parquet(PRICE, h)
    return h


def build_features(daily: pd.DataFrame) -> pd.DataFrame:
    d = daily.set_index("date").sort_index()
    close, high, low = d["close"], d["high"], d["low"]
    ret = close.pct_change()
    f = pd.DataFrame(index=d.index)
    for w, n in [("4w", 20), ("13w", 65), ("26w", 130), ("52w", 260)]:
        f[f"mom_{w}"] = close / close.shift(n) - 1
    for w, n in [("4w", 20), ("13w", 65), ("52w", 260)]:
        f[f"vol_{w}"] = ret.rolling(n).std()
    delta = close.diff(); gain = delta.clip(lower=0).rolling(14).mean(); loss = (-delta.clip(upper=0)).rolling(14).mean()
    f["rsi_14"] = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    ema12, ema26 = close.ewm(span=12, adjust=False).mean(), close.ewm(span=26, adjust=False).mean()
    macd = (ema12 - ema26) / close
    f["macd_hist"] = macd - macd.ewm(span=9, adjust=False).mean()
    f["dist_high_52w"] = close / close.rolling(260).max() - 1
    f["dist_low_52w"] = close / close.rolling(260).min() - 1
    f["drawdown_52w"] = close / close.rolling(260).max() - 1
    f["up_frac_13w"] = (ret > 0).astype(float).rolling(65).mean()
    f["autocorr_13w"] = ret.rolling(65).cov(ret.shift(1)) / ret.rolling(65).var()
    f["range_13w"] = ((high - low) / close).rolling(65).mean()

    # weekly signal dates: last trading day of each ISO week
    ser = pd.Series(d.index, index=d.index)
    iso = ser.index.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    wd = pd.DatetimeIndex(ser.groupby(key).max().sort_values().values)
    wf = f.reindex(wd)

    # FRED weekly, as-of merge
    fred = pd.read_parquet(config.DERIVED / "fred_weekly.parquet").sort_values("date")
    wm = pd.merge_asof(pd.DataFrame({"date": wd}), fred, on="date", direction="backward")
    wm.index = wd
    macro_cols = [c for c in fred.columns if c != "date"]
    out = pd.concat([wf, wm[macro_cols]], axis=1)
    # expanding z-scores (past + current only), then fill 0
    mean = out.expanding(min_periods=104).mean()
    std = out.expanding(min_periods=104).std()
    out = ((out - mean) / std.replace(0, np.nan)).clip(-3, 3).fillna(0.0)
    out.index.name = "date"
    return out.reset_index()


def weekly_execution(daily: pd.DataFrame, signal_dates: pd.DatetimeIndex):
    d = daily.set_index("date").sort_index()
    idx = pd.DatetimeIndex(d.index)
    pos = {x: i for i, x in enumerate(idx)}
    rows = []
    for s in signal_dates:
        i = pos.get(pd.Timestamp(s))
        if i is None or i + 6 >= len(idx):
            continue
        t1, t2 = idx[i + 1], idx[i + 6]
        o1, o2 = d.loc[t1, "open"], d.loc[t2, "open"]
        if pd.notna(o1) and pd.notna(o2) and o1 > 0:
            rows.append({"date": pd.Timestamp(s), "ret_exec": o2 / o1 - 1})
    return pd.DataFrame(rows)


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    daily = fetch_index()
    feats = build_features(daily)
    signals = pd.DatetimeIndex(feats["date"])
    exec_df = weekly_execution(daily, signals)
    df = feats.merge(exec_df, on="date", how="inner").sort_values("date").reset_index(drop=True)
    feature_cols = [c for c in df.columns if c not in ("date", "ret_exec")]
    print(f"weekly rows: {len(df):,}, features: {len(feature_cols)}, "
          f"dates {df.date.min().date()}->{df.date.max().date()}")

    beta = np.zeros(len(feature_cols) + 1); P = np.eye(len(beta)) * P0
    q, r = Q0, R0
    preds, qr = [], []
    for _, row in df.iterrows():
        x = np.r_[1.0, row[feature_cols].to_numpy(float)]
        y = float(row["ret_exec"])
        pred = float(x @ beta)
        preds.append(pred)
        yw = float(np.clip(y, -0.15, 0.15))
        Pt = P + q * np.eye(len(beta))
        e = yw - pred
        xPx = float(x @ Pt @ x)
        r_est = e * e - xPx
        r = float(np.clip((1 - ALPHA) * r + ALPHA * max(r_est, R_MIN), R_MIN, R_MAX))
        S = xPx + r
        K = Pt @ x / S
        beta_post = beta + K * e
        P_post = Pt - np.outer(K, x @ Pt)
        P_post = 0.5 * (P_post + P_post.T)
        q_est = float(np.mean((beta_post - beta) ** 2) - np.mean(np.diag(Pt - P_post)))
        q = float(np.clip((1 - ALPHA) * q + ALPHA * max(q_est, Q_MIN), Q_MIN, Q_MAX))
        beta, P = beta_post, P_post
        qr.append({"date": row["date"], "q": q, "r": r, "pred": pred, "ret_exec": y})
    df["pred"] = preds
    qr = pd.DataFrame(qr)
    qr.to_parquet(OUT / "spx_kalman_qr.parquet", index=False)

    def evaluate(mask, label):
        d = df[mask].reset_index(drop=True)
        pos = (d["pred"] > 0).astype(int)
        switch = pos.diff().abs().fillna(pos.iloc[0])
        cost = switch * COST_BPS / 1e4
        strat = pos * d["ret_exec"] - cost
        bench = d["ret_exec"]
        n = len(d)
        A = 52
        eq = (1 + strat).cumprod(); beq = (1 + bench).cumprod()
        dd = (eq / eq.cummax() - 1).min()
        sr = strat.mean() / strat.std(ddof=1) * math.sqrt(A) if strat.std(ddof=1) > 0 else np.nan
        bsr = bench.mean() / bench.std(ddof=1) * math.sqrt(A) if bench.std(ddof=1) > 0 else np.nan
        return {"label": label, "weeks": int(n), "hit_rate": float((np.sign(d["pred"]) == np.sign(d["ret_exec"])).mean()),
                "corr_pred_ret": float(np.corrcoef(d["pred"], d["ret_exec"])[0, 1]),
                "cagr": float(eq.iloc[-1] ** (A / n) - 1), "sharpe": float(sr),
                "max_dd": float(dd), "benchmark_cagr": float(beq.iloc[-1] ** (A / n) - 1),
                "benchmark_sharpe": float(bsr), "exposure": float(pos.mean()),
                "switches_per_year": float(switch.sum() / n * A), "cost": str(COST_BPS) + "bp/side"}

    rows = [evaluate(df["date"] >= pd.Timestamp(HOLD_START), "holdout 2025-11..2026-11"),
            evaluate(df["date"] >= pd.Timestamp("2015-01-01"), "walk-forward 2015-2026"),
            evaluate(df["date"] >= pd.Timestamp("2005-01-01"), "walk-forward 2005-2026")]
    results = {"model": "adaptive Kalman DLM on S&P 500 index", "features": len(feature_cols),
               "note": "long/cash; no perp funding/leverage; final-vintage FRED", "results": rows}
    save_json(OUT / "spx_kalman_results.json", results)
    print(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    run()
