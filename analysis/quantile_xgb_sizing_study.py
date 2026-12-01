"""EXPLORATORY quantile XGBoost (q10/q50/q90) for μ/σ sizing of the top-1 pick.

Target: within-date z-score of log10(1+forward weekly return).
Selection: top-1 by q50. Sizing: w = clip(k * mu_z / sigma_z^2, 0, 2), where
sigma_z = (q90-q10)/(2*1.2816); k calibrated on 2024-11..2025-10 to average exposure 1.
Rolling 5y training, monthly refits, weekly open-to-open, Alpaca-style costs
($0 commission, fractional, 5bp spread/side, SEC/TAF on sells, 6%/yr margin financing).
Survivor-bounded universe; exploratory only.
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
from analysis.alpaca_backtest import SEC_RATE, TAF_PER_SHARE, TAF_MAX

CAL_START = pd.Timestamp("2024-11-01")
CAL_END = pd.Timestamp("2025-10-31")
TRAIN_YEARS = 5
REFIT = "monthly"
SPREAD = 5.0
MARGIN = 0.06
Z_CLIP = 3.0


def prep():
    f, raw, adj, dates, _ = panel()
    y = np.log10(1 + f["fwd_ret"])
    f = f.assign(y=y)
    g = f.groupby("date")["y"]
    f["z"] = ((f["y"] - g.transform("mean")) / g.transform("std")).clip(-Z_CLIP, Z_CLIP)
    f = f[np.isfinite(f["z"])].sort_values(["date", "ticker"]).reset_index(drop=True)
    return f, raw, adj, dates


def cfg(q):
    return dict(objective="reg:quantileerror", quantile_alpha=q, n_estimators=250,
                learning_rate=0.05, max_depth=3, min_child_weight=10, subsample=0.7,
                colsample_bytree=0.7, reg_lambda=1.0, tree_method="hist",
                random_state=config.SEED, n_jobs=4)


def fit_month(s, train):
    return {q: XGBRegressor(**cfg(q)).fit(train[MODEL_FEATURES], train["z"], verbose=False)
            for q in (0.1, 0.5, 0.9)}


def make_predictions(df):
    sig = np.array(sorted(df["date"].unique()))
    preds = []
    models, month = None, None
    for s in sig:
        s = pd.Timestamp(s)
        if s < CAL_START:
            continue
        if models is None or (s.year, s.month) != month:
            lo = s - pd.DateOffset(years=TRAIN_YEARS)
            train = df[(df["date"] >= lo) & (df["date"] <= s - pd.Timedelta(days=20))]
            if len(train) < 5000:
                continue
            models = fit_month(s, train)
            month = (s.year, s.month)
            print(f"fit {s.date()}: {len(train):,} rows", flush=True)
        day = df[df["date"] == s]
        if day.empty:
            continue
        p = day[["date", "ticker"]].copy()
        for q, m in models.items():
            p[f"q{int(q*100)}"] = m.predict(day[MODEL_FEATURES])
        preds.append(p)
    return pd.concat(preds, ignore_index=True)


def pick_top(day, raw, adj, t1, t2):
    arr = day.sort_values("q50", ascending=False)
    for _, r in arr.iterrows():
        tk = r["ticker"]
        if tk in raw.columns and pd.notna(raw.loc[t1, tk]) and pd.notna(adj.loc[t1, tk]) \
                and pd.notna(adj.loc[t2, tk]):
            return r
    return None


def calibrate_k(preds, raw, adj, dates):
    pos = {d: i for i, d in enumerate(dates)}
    ws = []
    for s, g in preds[(preds["date"] >= CAL_START) & (preds["date"] <= CAL_END)].groupby("date"):
        s = pd.Timestamp(s); i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        r = pick_top(g, raw, adj, t1, t2)
        if r is None:
            continue
        sig = max((r["q90"] - r["q10"]) / (2 * 1.2816), 0.05)
        if r["q50"] > 0:
            ws.append(float(r["q50"] / sig ** 2))
    if not ws:
        return 1.0
    ws = np.array(ws)
    lo, hi = 1e-6, 100.0
    for _ in range(80):
        k = (lo + hi) / 2
        if np.clip(k * ws, 0, 2.0).mean() < 1.0:
            lo = k
        else:
            hi = k
    return (lo + hi) / 2


def backtest(preds, raw, adj, dates, mode, k=1.0):
    pos = {d: i for i, d in enumerate(dates)}
    eq = CAPITAL_HKD / HKD_USD
    prev_w = 0.0
    rows = []
    for s, g in preds.groupby("date"):
        s = pd.Timestamp(s)
        if s < pd.Timestamp(HOLD_START):
            continue
        i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        r = pick_top(g, raw, adj, t1, t2)
        if r is None:
            continue
        tk = r["ticker"]
        ret = float(adj.loc[t2, tk] / adj.loc[t1, tk] - 1)
        if mode == "equal":
            w = 1.0
        else:
            sig = max((r["q90"] - r["q10"]) / (2 * 1.2816), 0.05)
            w = float(np.clip(k * r["q50"] / sig ** 2, 0, 2.0)) if r["q50"] > 0 else 0.0
        traded = abs(w - prev_w)
        sell = max(0.0, prev_w - w)
        # spread on traded notional; SEC + TAF approximated as fractions of sold equity
        cost = traded * SPREAD / 1e4 + sell * (SEC_RATE + 0.00002)
        financing = max(0.0, w - 1.0) * MARGIN / 52
        net = w * ret - cost - financing
        eq *= (1 + net)
        prev_w = w
        rows.append({"date": t2, "equity_hkd": eq * HKD_USD, "ret": net,
                     "w": w, "cost_hkd": cost * eq * HKD_USD,
                     "financing_hkd": financing * eq * HKD_USD})
    return pd.DataFrame(rows).drop_duplicates("date").sort_values("date")


def metrics(df, label):
    r = df["ret"]; n = len(r); A = 52
    cagr = (df["equity_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / n) - 1
    sr = r.mean() / r.std(ddof=1) * math.sqrt(A) if r.std(ddof=1) > 0 else np.nan
    return {"label": label, "weeks": int(n), "final_hkd": float(df["equity_hkd"].iloc[-1]),
            "cagr": float(cagr), "sharpe": float(sr),
            "max_dd": float((df["equity_hkd"] / df["equity_hkd"].cummax() - 1).min()),
            "avg_exposure": float(df["w"].mean()), "max_exposure": float(df["w"].max()),
            "cost_hkd": float(df["cost_hkd"].sum()), "financing_hkd": float(df["financing_hkd"].sum())}


def plot(eq, scaled, path):
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                         "axes.grid": True, "grid.color": "#e8ebef", "font.size": 9.5,
                         "axes.titlesize": 11, "axes.titleweight": "bold"})
    fig, axes = plt.subplots(2, 1, figsize=(11.5, 7.2), constrained_layout=True,
                             gridspec_kw={"height_ratios": [2, 1]})
    ax = axes[0]
    ax.plot(eq["date"], eq["equity_hkd"], color="#1f4e79", lw=1.8, label="Quantile top-1, equal weight")
    ax.plot(scaled["date"], scaled["equity_hkd"], color="#0f766e", lw=1.8, label="Quantile top-1, μ/σ² sized")
    ax.set_title("Quantile XGBoost top-1 — equal weight vs μ/σ² sizing (HK$1M, Alpaca costs)")
    ax.set_ylabel("HKD"); ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    ax.legend(fontsize=8.5, frameon=False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax = axes[1]
    ax.plot(scaled["date"], scaled["w"], color="#c2410c", lw=1.4, label="Sized exposure")
    ax.axhline(1.0, color="#6b7280", lw=1, ls="--")
    ax.set_title("Exposure (0 = cash, 1 = fully invested, up to 2× leverage)")
    ax.legend(fontsize=8.5, frameon=False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.savefig(path, dpi=220, bbox_inches="tight"); plt.close(fig)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df, raw, adj, dates = prep()
    preds = make_predictions(df)
    preds.to_parquet(OUTDIR / "quantile_xgb_predictions.parquet", index=False)
    print(f"predictions: {len(preds):,}, dates {preds.date.min().date()}->{preds.date.max().date()}")
    k = calibrate_k(preds, raw, adj, dates)
    print("calibrated k:", k)
    eq = backtest(preds, raw, adj, dates, "equal")
    scaled = backtest(preds, raw, adj, dates, "scaled", k)
    res = {"model": "quantile XGBoost q10/q50/q90, rolling 5y monthly refit",
           "target": "within-date z of log10(1+fwd_ret)", "calibrated_k": k,
           "spread_bps": SPREAD, "margin_rate": MARGIN,
           "equal_weight": metrics(eq, "equal weight top-1"),
           "mu_over_sigma2": metrics(scaled, "mu/sigma^2 sizing")}
    save_json(OUTDIR / "quantile_xgb_sizing_results.json", res)
    plot(eq, scaled, OUTDIR / "quantile_xgb_sizing.png")
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
