"""EXPLORATORY two-stage XGBoost: mean μ + residual variance σ², for top-1 sizing.

Stage 1: XGBoost mean on within-date z of log10(1+weekly forward return).
Stage 2: XGBoost on log squared training residuals -> sigma_z.
Rolling 5y window, quarterly refits (faster than monthly). Select top-1 by mu; size
w = clip(k*mu/sigma^2, 0, 2); k calibrated on 2024-11..2025-10 to average exposure 1.
Weekly open-to-open, Alpaca-style costs. Survivor-bounded; exploratory only.
"""
import json
import math

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from matplotlib.ticker import FuncFormatter
from xgboost import XGBRegressor

from analysis import config
from analysis.io import save_json
from analysis.sp500_price_features import MODEL_FEATURES
from analysis.futu_weekly_kalman_backtest import panel
from analysis.futu_weekly_reg_backtest import CAPITAL_HKD, HKD_USD, HOLD_START, HOLD_END, OUTDIR
from analysis.alpaca_backtest import SEC_RATE
from analysis.kalman_long_short_study import benchmark

CAL_START, CAL_END = pd.Timestamp("2024-11-01"), pd.Timestamp("2025-10-31")
TRAIN_YEARS = 5
SPREAD_BPS = 5.0
MARGIN = 0.06
Z_CLIP = 3.0
SIG_FLOOR = 0.05


def prep():
    f, raw, adj, dates, _ = panel()
    y = np.log10(1 + f["fwd_ret"])
    f = f.assign(y=y)
    g = f.groupby("date")["y"]
    f["z"] = ((f["y"] - g.transform("mean")) / g.transform("std")).clip(-Z_CLIP, Z_CLIP)
    f = f[np.isfinite(f["z"])].sort_values(["date", "ticker"]).reset_index(drop=True)
    return f, raw, adj, dates


def base_cfg(n=250):
    return dict(n_estimators=n, learning_rate=0.05, max_depth=3, min_child_weight=10,
                subsample=0.7, colsample_bytree=0.7, reg_lambda=1.0,
                tree_method="hist", random_state=config.SEED, n_jobs=4)


def fit_quarter(train):
    mean = XGBRegressor(objective="reg:squarederror", **base_cfg(250))
    mean.fit(train[MODEL_FEATURES], train["z"], verbose=False)
    resid = train["z"].to_numpy() - mean.predict(train[MODEL_FEATURES])
    logvar = np.log(np.maximum(resid ** 2, 1e-6))
    var = XGBRegressor(objective="reg:squarederror", **base_cfg(200))
    var.fit(train[MODEL_FEATURES], logvar, verbose=False)
    return mean, var


def make_predictions(df):
    sig = np.array(sorted(df["date"].unique()))
    preds = []
    models, quarter = None, None
    for s in sig:
        s = pd.Timestamp(s)
        if s < CAL_START:
            continue
        q = (s.year, s.quarter)
        if models is None or q != quarter:
            train = df[(df["date"] >= s - pd.DateOffset(years=TRAIN_YEARS))
                       & (df["date"] <= s - pd.Timedelta(days=20))]
            if len(train) < 5000:
                continue
            models = fit_quarter(train)
            quarter = q
            print(f"fit {s.date()} ({len(train):,} rows)", flush=True)
        day = df[df["date"] == s]
        if day.empty:
            continue
        p = day[["date", "ticker"]].copy()
        p["mu"] = models[0].predict(day[MODEL_FEATURES])
        p["sigma"] = np.sqrt(np.exp(models[1].predict(day[MODEL_FEATURES]))).clip(SIG_FLOOR, 5.0)
        preds.append(p)
    return pd.concat(preds, ignore_index=True)


def pick(day, raw, adj, t1, t2):
    for _, r in day.sort_values("mu", ascending=False).iterrows():
        tk = r["ticker"]
        if tk in raw.columns and pd.notna(raw.loc[t1, tk]) and pd.notna(adj.loc[t1, tk]) \
                and pd.notna(adj.loc[t2, tk]):
            return r
    return None


def calibrate(preds, raw, adj, dates):
    pos = {d: i for i, d in enumerate(dates)}
    raw_w = []
    for s, g in preds[(preds["date"] >= CAL_START) & (preds["date"] <= CAL_END)].groupby("date"):
        s = pd.Timestamp(s); i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        r = pick(g, raw, adj, dates[i + 1], dates[i + 6])
        if r is not None and r["mu"] > 0:
            raw_w.append(float(r["mu"] / max(r["sigma"], SIG_FLOOR) ** 2))
    if not raw_w:
        return 1.0
    w = np.array(raw_w); lo, hi = 1e-6, 100.0
    for _ in range(80):
        k = (lo + hi) / 2
        if np.clip(k * w, 0, 2.0).mean() < 1.0:
            lo = k
        else:
            hi = k
    return (lo + hi) / 2


def backtest(preds, raw, adj, dates, mode, k=1.0):
    pos = {d: i for i, d in enumerate(dates)}
    eq = CAPITAL_HKD / HKD_USD; prev_w = 0.0; rows = []
    for s, g in preds.groupby("date"):
        s = pd.Timestamp(s)
        if s < pd.Timestamp(HOLD_START):
            continue
        i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        r = pick(g, raw, adj, t1, t2)
        if r is None:
            continue
        ret = float(adj.loc[t2, r["ticker"]] / adj.loc[t1, r["ticker"]] - 1)
        w = 1.0 if mode == "equal" else (
            float(np.clip(k * r["mu"] / max(r["sigma"], SIG_FLOOR) ** 2, 0, 2.0))
            if r["mu"] > 0 else 0.0)
        traded = abs(w - prev_w); sell = max(0.0, prev_w - w)
        cost = traded * SPREAD_BPS / 1e4 + sell * (SEC_RATE + 0.00002)
        financing = max(0.0, w - 1.0) * MARGIN / 52
        net = w * ret - cost - financing
        eq *= (1 + net); prev_w = w
        rows.append({"date": t2, "equity_hkd": eq * HKD_USD, "ret": net, "w": w,
                     "cost_hkd": cost * eq * HKD_USD, "financing_hkd": financing * eq * HKD_USD})
    return pd.DataFrame(rows).drop_duplicates("date").sort_values("date")


def metrics(df, bench, label):
    r = df["ret"]; n = len(r); A = 52
    br = bench["benchmark_hkd"].pct_change().dropna()
    return {"label": label, "weeks": int(n), "final_hkd": float(df["equity_hkd"].iloc[-1]),
            "cagr": float((df["equity_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / n) - 1),
            "sharpe": float(r.mean() / r.std(ddof=1) * math.sqrt(A)),
            "max_dd": float((df["equity_hkd"] / df["equity_hkd"].cummax() - 1).min()),
            "avg_exposure": float(df["w"].mean()), "max_exposure": float(df["w"].max()),
            "cost_hkd": float(df["cost_hkd"].sum()), "financing_hkd": float(df["financing_hkd"].sum()),
            "benchmark_cagr": float((bench["benchmark_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / len(bench)) - 1),
            "benchmark_sharpe": float(br.mean() / br.std(ddof=1) * math.sqrt(A))}


def plot(eq, scaled, path):
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                         "axes.grid": True, "grid.color": "#e8ebef", "font.size": 9.5,
                         "axes.titlesize": 11, "axes.titleweight": "bold"})
    fig, axes = plt.subplots(2, 1, figsize=(11.5, 7.2), constrained_layout=True,
                             gridspec_kw={"height_ratios": [2, 1]})
    ax = axes[0]
    ax.plot(eq["date"], eq["equity_hkd"], color="#1f4e79", lw=1.8, label="Two-stage top-1, equal weight")
    ax.plot(scaled["date"], scaled["equity_hkd"], color="#0f766e", lw=1.8, label="Two-stage top-1, μ/σ² sized")
    ax.set_title("Two-stage XGBoost (mean + residual variance) — HK$1M, Alpaca costs")
    ax.set_ylabel("HKD"); ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    ax.legend(fontsize=8.5, frameon=False); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax = axes[1]
    ax.plot(scaled["date"], scaled["w"], color="#c2410c", lw=1.4, label="Sized exposure")
    ax.axhline(1.0, color="#6b7280", lw=1, ls="--")
    ax.set_title("Exposure (0 cash, 1 invested, up to 2× leverage)")
    ax.legend(fontsize=8.5, frameon=False); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.savefig(path, dpi=220, bbox_inches="tight"); plt.close(fig)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df, raw, adj, dates = prep()
    preds = make_predictions(df)
    preds.to_parquet(OUTDIR / "xgb_two_stage_predictions.parquet", index=False)
    print(f"predictions: {len(preds):,}, dates {preds.date.min().date()}->{preds.date.max().date()}")
    k = calibrate(preds, raw, adj, dates); print("k:", k)
    bench = benchmark(raw, adj, dates, preds)
    bench = bench[bench["date"] >= pd.Timestamp(HOLD_START)].copy().reset_index(drop=True)
    if len(bench):
        bench["benchmark_hkd"] *= CAPITAL_HKD / bench["benchmark_hkd"].iloc[0]
    eq = backtest(preds, raw, adj, dates, "equal")
    scaled = backtest(preds, raw, adj, dates, "sized", k)
    res = {"model": "two-stage XGB: mean + log residual variance, rolling 5y quarterly refit",
           "calibrated_k": k, "spread_bps": SPREAD_BPS, "margin_rate": MARGIN,
           "equal_weight": metrics(eq, bench, "equal weight"),
           "mu_over_sigma2": metrics(scaled, bench, "mu/sigma^2 sizing")}
    save_json(OUTDIR / "xgb_two_stage_results.json", res)
    plot(eq, scaled, OUTDIR / "xgb_two_stage_sizing.png")
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
