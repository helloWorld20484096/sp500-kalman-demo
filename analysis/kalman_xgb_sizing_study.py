"""EXPLORATORY: Kalman top-1 selection + two-stage XGB μ/σ sizing.

Reuses saved two-stage predictions (mu, sigma). Kalman selects top-1 each week; XGB μ/σ for that
stock determine w = clip(k*mu/sigma^2, 0, 2). k calibrated on 2024-11..2025-10 to avg exposure 1.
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

from analysis import config
from analysis.io import save_json
from analysis.sp500_price_features import MODEL_FEATURES
from analysis.adaptive_kalman import replay
from analysis.futu_weekly_kalman_backtest import panel
from analysis.futu_weekly_reg_backtest import CAPITAL_HKD, HKD_USD, HOLD_START, HOLD_END, OUTDIR
from analysis.alpaca_backtest import SEC_RATE
from analysis.kalman_long_short_study import benchmark

CAL_START, CAL_END = pd.Timestamp("2024-11-01"), pd.Timestamp("2025-10-31")
SPREAD_BPS, MARGIN = 5.0, 0.06
SIG_FLOOR = 0.05


def kalman_preds(raw, adj, dates):
    f, _, _, _, _ = panel()
    _, _, kp = replay(f, MODEL_FEATURES, prediction_start=CAL_START)
    return kp


def pick(day, raw, adj, t1, t2, sort_col):
    for _, r in day.sort_values(sort_col, ascending=False).iterrows():
        tk = r["ticker"]
        if tk in raw.columns and pd.notna(raw.loc[t1, tk]) and pd.notna(adj.loc[t1, tk]) \
                and pd.notna(adj.loc[t2, tk]):
            return r
    return None


def calibrate(df, raw, adj, dates):
    pos = {d: i for i, d in enumerate(dates)}
    ws = []
    for s, g in df[(df["date"] >= CAL_START) & (df["date"] <= CAL_END)].groupby("date"):
        s = pd.Timestamp(s); i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        r = pick(g, raw, adj, dates[i + 1], dates[i + 6], "kpred")
        if r is not None and pd.notna(r["mu"]) and r["mu"] > 0:
            ws.append(float(r["mu"] / max(r["sigma"], SIG_FLOOR) ** 2))
    if not ws:
        return 1.0
    w = np.array(ws); lo, hi = 1e-6, 100.0
    for _ in range(80):
        k = (lo + hi) / 2
        if np.clip(k * w, 0, 2.0).mean() < 1.0:
            lo = k
        else:
            hi = k
    return (lo + hi) / 2


def backtest(df, raw, adj, dates, mode, k):
    pos = {d: i for i, d in enumerate(dates)}
    eq = CAPITAL_HKD / HKD_USD; prev_w = 0.0; rows = []
    for s, g in df.groupby("date"):
        s = pd.Timestamp(s)
        if s < pd.Timestamp(HOLD_START):
            continue
        i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        r = pick(g, raw, adj, t1, t2, "kpred")
        if r is None:
            continue
        ret = float(adj.loc[t2, r["ticker"]] / adj.loc[t1, r["ticker"]] - 1)
        if mode == "equal":
            w = 1.0
        else:
            w = float(np.clip(k * r["mu"] / max(r["sigma"], SIG_FLOOR) ** 2, 0, 2.0)) \
                if pd.notna(r["mu"]) and r["mu"] > 0 else 0.0
        traded = abs(w - prev_w); sell = max(0.0, prev_w - w)
        cost = traded * SPREAD_BPS / 1e4 + sell * (SEC_RATE + 0.00002)
        financing = max(0.0, w - 1.0) * MARGIN / 52
        net = w * ret - cost - financing
        eq *= (1 + net); prev_w = w
        rows.append({"date": t2, "equity_hkd": eq * HKD_USD, "ret": net, "w": w,
                     "cost_hkd": cost * eq * HKD_USD,
                     "financing_hkd": financing * eq * HKD_USD})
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


def plot(eq, sized, path):
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                         "axes.grid": True, "grid.color": "#e8ebef", "font.size": 9.5,
                         "axes.titlesize": 11, "axes.titleweight": "bold"})
    fig, axes = plt.subplots(2, 1, figsize=(11.5, 7.2), constrained_layout=True,
                             gridspec_kw={"height_ratios": [2, 1]})
    ax = axes[0]
    ax.plot(eq["date"], eq["equity_hkd"], color="#1f4e79", lw=1.8, label="Kalman top-1, equal weight")
    ax.plot(sized["date"], sized["equity_hkd"], color="#0f766e", lw=1.8, label="Kalman top-1, XGB μ/σ² sized")
    ax.set_title("Kalman selection + two-stage XGB sizing — HK$1M, Alpaca costs")
    ax.set_ylabel("HKD"); ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    ax.legend(fontsize=8.5, frameon=False); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax = axes[1]
    ax.plot(sized["date"], sized["w"], color="#c2410c", lw=1.4, label="Sized exposure")
    ax.axhline(1.0, color="#6b7280", lw=1, ls="--")
    ax.set_title("Exposure (0 cash, 1 invested, up to 2× leverage)")
    ax.legend(fontsize=8.5, frameon=False); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.savefig(path, dpi=220, bbox_inches="tight"); plt.close(fig)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    f, raw, adj, dates, _ = panel()
    kp = kalman_preds(raw, adj, dates)
    xp = pd.read_parquet(OUTDIR / "xgb_two_stage_predictions.parquet")
    df = kp.rename(columns={"pred": "kpred"}).merge(
        xp[["date", "ticker", "mu", "sigma"]], on=["date", "ticker"], how="left")
    k = calibrate(df, raw, adj, dates); print("k:", k)
    bench = benchmark(raw, adj, dates, df)
    bench = bench[bench["date"] >= pd.Timestamp(HOLD_START)].copy().reset_index(drop=True)
    if len(bench):
        bench["benchmark_hkd"] *= CAPITAL_HKD / bench["benchmark_hkd"].iloc[0]
    eq = backtest(df, raw, adj, dates, "equal", k)
    sized = backtest(df, raw, adj, dates, "sized", k)
    res = {"model": "Kalman top-1 + two-stage XGB mu/sigma sizing", "calibrated_k": k,
           "spread_bps": SPREAD_BPS, "margin_rate": MARGIN,
           "equal_weight": metrics(eq, bench, "equal weight"),
           "mu_over_sigma2": metrics(sized, bench, "mu/sigma^2 sizing")}
    save_json(OUTDIR / "kalman_xgb_sizing_results.json", res)
    plot(eq, sized, OUTDIR / "kalman_xgb_sizing.png")
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
