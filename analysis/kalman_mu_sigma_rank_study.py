"""EXPLORATORY: rank stocks by Kalman mu, mu/sigma, and mu/sigma^2.

Predictive mean: mu_i = x_i beta.
Predictive variance: sigma_i^2 = x_i (P + qI) x_i' + r (coefficient uncertainty + obs noise).
Weekly open-to-open top-1, equal weight, Alpaca-style costs. Survivor-bounded; exploratory.
"""
import json
import math
import os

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
from analysis.adaptive_kalman import KFState, update_week
from analysis.futu_weekly_kalman_backtest import panel
from analysis.futu_weekly_reg_backtest import CAPITAL_HKD, HKD_USD, HOLD_START, HOLD_END, OUTDIR
from analysis.alpaca_backtest import SEC_RATE
from analysis.kalman_long_short_study import benchmark

SPREAD_BPS = 5.0
VAR_FLOOR = 1e-8
RECORD_START = pd.Timestamp(os.environ.get("RANK_START", HOLD_START))


def predictions_with_uncertainty(df):
    state = KFState.initial(len(MODEL_FEATURES))
    rows = []
    for s in sorted(df["date"].unique()):
        day = df[df["date"] == s]
        if len(day) < 50:
            continue
        X = np.column_stack([np.ones(len(day)), day[MODEL_FEATURES].fillna(0.5).to_numpy(float)])
        y = day["fwd_ret"].to_numpy(float)
        mask = np.isfinite(y); X, y = X[mask], y[mask]
        lo, hi = np.quantile(y, [0.01, 0.99]); yw = np.clip(y, lo, hi)
        mu = X @ state.beta
        Pt = state.P + state.q * np.eye(state.P.shape[0])
        var = np.einsum("ij,jk,ik->i", X, Pt, X) + state.r
        var = np.maximum(var, VAR_FLOOR)
        if pd.Timestamp(s) >= RECORD_START:
            rows.append(pd.DataFrame({"date": pd.Timestamp(s),
                                      "ticker": day["ticker"].to_numpy()[mask],
                                      "mu": mu, "var": var}))
        state, _ = update_week(state, X, yw)
    out = pd.concat(rows, ignore_index=True)
    out["sigma"] = np.sqrt(out["var"])
    out["mu_sigma"] = out["mu"] / out["sigma"]
    out["mu_var"] = out["mu"] / out["var"]
    return out


def pick(day, raw, adj, t1, t2, score):
    for _, r in day.sort_values(score, ascending=False).iterrows():
        tk = r["ticker"]
        if tk in raw.columns and pd.notna(raw.loc[t1, tk]) and pd.notna(adj.loc[t1, tk]) \
                and pd.notna(adj.loc[t2, tk]):
            return r
    return None


def backtest(preds, raw, adj, dates, score):
    pos = {d: i for i, d in enumerate(dates)}
    eq = CAPITAL_HKD / HKD_USD; prev_w = 0.0; rows = []
    for s, g in preds.groupby("date"):
        s = pd.Timestamp(s); i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        r = pick(g, raw, adj, t1, t2, score)
        if r is None:
            continue
        ret = float(adj.loc[t2, r["ticker"]] / adj.loc[t1, r["ticker"]] - 1)
        w = 1.0
        traded = abs(w - prev_w); sell = max(0.0, prev_w - w)
        cost = traded * SPREAD_BPS / 1e4 + sell * (SEC_RATE + 0.00002)
        net = w * ret - cost
        eq *= (1 + net); prev_w = w
        rows.append({"date": t2, "equity_hkd": eq * HKD_USD, "ret": net,
                     "cost_hkd": cost * eq * HKD_USD})
    return pd.DataFrame(rows).drop_duplicates("date").sort_values("date")


def metrics(df, bench, label, start=None):
    d = df.copy(); b = bench.copy()
    if start is not None:
        d = d[d["date"] >= pd.Timestamp(start)].copy()
        b = b[b["date"] >= pd.Timestamp(start)].copy()
    if len(d) < 2 or len(b) < 2:
        return {"label": label, "weeks": int(len(d))}
    d["equity_hkd"] *= CAPITAL_HKD / d["equity_hkd"].iloc[0]
    b["benchmark_hkd"] *= CAPITAL_HKD / b["benchmark_hkd"].iloc[0]
    r = d["ret"]; n = len(r); A = 52
    br = b["benchmark_hkd"].pct_change().dropna()
    return {"label": label, "weeks": int(n), "final_hkd": float(d["equity_hkd"].iloc[-1]),
            "cagr": float((d["equity_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / n) - 1),
            "sharpe": float(r.mean() / r.std(ddof=1) * math.sqrt(A)),
            "max_dd": float((d["equity_hkd"] / d["equity_hkd"].cummax() - 1).min()),
            "cost_hkd": float(d["cost_hkd"].sum()),
            "benchmark_cagr": float((b["benchmark_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / len(b)) - 1),
            "benchmark_sharpe": float(br.mean() / br.std(ddof=1) * math.sqrt(A))}


def plot(series, path):
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                         "axes.grid": True, "grid.color": "#e8ebef", "font.size": 9.5,
                         "axes.titlesize": 11, "axes.titleweight": "bold"})
    fig, ax = plt.subplots(figsize=(12.5, 5.6), constrained_layout=True)
    for (df, label), c in zip(series, ["#1f4e79", "#0f766e", "#c2410c"]):
        ax.plot(df["date"], df["equity_hkd"], lw=1.8, color=c, label=label)
    ax.set_title("Kalman ranking by μ vs μ/σ vs μ/σ² — HK$1M, Alpaca costs (EXPLORATORY)")
    ax.set_ylabel("HKD"); ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    ax.legend(fontsize=8.5, frameon=False); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.savefig(path, dpi=220, bbox_inches="tight"); plt.close(fig)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    f, raw, adj, dates, _ = panel()
    preds = predictions_with_uncertainty(f)
    preds.to_parquet(OUTDIR / "kalman_mu_sigma_predictions.parquet", index=False)
    bench = benchmark(raw, adj, dates, preds)
    bench = bench[bench["date"] >= RECORD_START].copy().reset_index(drop=True)
    res = {"capital_hkd": CAPITAL_HKD, "spread_bps": SPREAD_BPS, "record_start": str(RECORD_START.date()),
           "note": "Kalman predictive variance x(P+qI)x'+r; survivor-bounded; exploratory"}
    series = []
    for score, label in [("mu", "Rank by μ"), ("mu_sigma", "Rank by μ/σ"), ("mu_var", "Rank by μ/σ²")]:
        df = backtest(preds, raw, adj, dates, score)
        res[score] = {"full": metrics(df, bench, label + " full"),
                      "holdout": metrics(df, bench, label + " holdout", start=HOLD_START)}
        series.append((df, label))
    save_json(OUTDIR / "kalman_mu_sigma_results.json", res)
    plot(series, OUTDIR / "kalman_mu_sigma.png")
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
