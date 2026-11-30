"""EXPLORATORY pooled adaptive Kalman filter (dynamic linear regression), weekly, HK$1M.

State: beta_t (intercept + 38 price features), random walk beta_t = beta_{t-1} + w, w~N(0,qI).
Observation: weekly cross-sectional returns y = X beta + e, e~N(0,r).
Self-tuning: innovation-based updates of r (mean squared prediction error) and q (mean squared
posterior coefficient change), exponential smoothing alpha=0.05, with floors.
Online from 1996 through the holdout (no refits; state updated with each week's realised returns).
Top-1 PIT member; execute next open; hold 5 trading days; Futu fees; whole shares; HK$1M.
Survivor-bounded universe -> exploratory only.
"""
import json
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
from analysis.futu_reg_backtest import futu_fee
from analysis.futu_weekly_reg_backtest import (
    CAPITAL_HKD, HKD_USD, HOLD_START, HOLD_END, OUTDIR, weekly_panel,
    engine, metrics,
)

ALPHA = 0.05
R0, Q0 = 0.0025, 1e-6
R_FLOOR, Q_FLOOR = 1e-6, 1e-10
P0 = 10.0


def panel():
    lab, raw, adj, dates, valid = weekly_panel()
    f = pd.read_parquet(config.DERIVED / "sp500_price_features_combined.parquet")
    f = f[f["date"].isin(set(valid))]
    f = f.merge(lab, on=["date", "ticker"], how="inner")
    f = f.sort_values(["date", "ticker"])
    for c in MODEL_FEATURES:
        f[c] = f[c].fillna(0.5)
    return f, raw, adj, dates, valid


def kalman_predict(f, valid):
    beta = np.zeros(len(MODEL_FEATURES) + 1)
    P = np.eye(len(beta)) * P0
    r, q = R0, Q0
    records = []
    dates = sorted(f["date"].unique())
    for s in dates:
        day = f[f["date"] == s]
        if len(day) < 50:
            continue
        X = np.column_stack([np.ones(len(day)), day[MODEL_FEATURES].to_numpy(float)])
        y = day["fwd_ret"].to_numpy(float)
        # winsorize y cross-sectionally
        lo, hi = np.quantile(y, [0.01, 0.99])
        yw = np.clip(y, lo, hi)
        # predict
        pred = X @ beta
        if pd.Timestamp(s) >= HOLD_START:
            records.append(pd.DataFrame({"date": pd.Timestamp(s), "ticker": day["ticker"].to_numpy(),
                                         "pred": pred}))
        # adapt r from prior innovations
        e = yw - pred
        r = float(np.clip((1 - ALPHA) * r + ALPHA * np.mean(e ** 2), R_FLOOR, 1.0))
        # information-form update
        Pt = P + q * np.eye(len(beta))
        A = np.linalg.inv(Pt + 1e-9 * np.eye(len(beta)))
        A_post = A + (X.T @ X) / r
        b = A @ beta + (X.T @ yw) / r
        P_post = np.linalg.inv(A_post + 1e-9 * np.eye(len(beta)))
        beta_post = P_post @ b
        dbeta = beta_post - beta
        q = float(np.clip((1 - ALPHA) * q + ALPHA * np.mean(dbeta ** 2), Q_FLOOR, 1e-2))
        beta, P = beta_post, P_post
    return pd.concat(records, ignore_index=True)


def plot(eq0, eq10, m0, m10, path):
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                         "axes.edgecolor": "#d0d4da", "axes.grid": True, "grid.color": "#e8ebef",
                         "grid.linewidth": 0.8, "font.size": 9.5, "axes.titlesize": 11,
                         "axes.titleweight": "bold"})
    blue, teal, orange, gray = "#1f4e79", "#0f766e", "#c2410c", "#6b7280"
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 8.8), constrained_layout=True)
    ax = axes[0, 0]
    ax.plot(eq0["date"], eq0["equity_hkd"], color=blue, lw=2, label="KF + Futu fees")
    ax.plot(eq10["date"], eq10["equity_hkd"], color=orange, lw=1.3, ls="--",
            label="KF + Futu + 10bp spread")
    ax.plot(eq0["date"], eq0["benchmark_hkd"], color=gray, lw=1.5, label="Benchmark (EW PIT)")
    ax.set_title(f"Equity — HK${CAPITAL_HKD:,.0f}, weekly, open-to-open")
    ax.set_ylabel("HKD"); ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    ax.legend(loc="upper left", fontsize=8.3, frameon=False)
    ax.text(0.99, 0.02, f"CAGR {m0['cagr']:.1%}  Sharpe {m0['sharpe']:.2f}  MDD {m0['max_dd']:.1%}\n"
            f"Benchmark CAGR {m0['benchmark_cagr']:.1%}  Sharpe {m0['benchmark_sharpe']:.2f}",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=8.3, color="#374151")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))

    ax = axes[0, 1]
    for data, color, ls, label in [(eq0, blue, "-", "Futu fees"), (eq10, orange, "--", "Futu + 10bp")]:
        dd = data["equity_hkd"] / data["equity_hkd"].cummax() - 1
        ax.plot(data["date"], dd * 100, color=color, lw=1.6, ls=ls, label=label)
    ax.set_title("Drawdown"); ax.set_ylabel("%"); ax.legend(loc="lower left", fontsize=8.3, frameon=False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))

    ax = axes[1, 0]
    r0 = eq0["equity_hkd"].pct_change().dropna() * 100
    r10 = eq10["equity_hkd"].pct_change().dropna() * 100
    bins = np.linspace(min(r0.min(), r10.min()), max(r0.max(), r10.max()), 21)
    ax.hist(r0, bins=bins, color=blue, alpha=0.55, label="Futu fees")
    ax.hist(r10, bins=bins, color=orange, alpha=0.45, label="Futu + 10bp spread")
    ax.set_title("Weekly returns"); ax.set_xlabel("% per week"); ax.set_ylabel("weeks")
    ax.legend(fontsize=8.3, frameon=False)

    ax = axes[1, 1]
    ax.plot(eq0["date"], eq0["cum_fees_hkd"], color=blue, lw=1.8, label="Cumulative Futu fees")
    ax.plot(eq10["date"], eq10["cum_fees_hkd"], color=orange, lw=1.2, ls="--", label="Cumulative + spread")
    ax.set_title("Execution cost & turnover")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    monthly = eq0.assign(m=eq0["date"].dt.to_period("M")).groupby("m")["switched"].sum()
    ax2 = ax.twinx()
    ax2.bar(monthly.index.to_timestamp(), monthly.values, width=14, color=teal, alpha=0.30)
    ax2.set_ylabel("Switches / month"); ax2.grid(False)
    ax.legend(loc="upper left", fontsize=8.0, frameon=False)
    ax.text(0.98, 0.04, f"Futu fees: HK${m0['fees_hkd']:,.0f} · sides {m0['trades']}\n"
            f"Futu+10bp: HK${m10['fees_hkd']:,.0f} · sides {m10['trades']}",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=8.2, color="#374151")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))

    fig.suptitle(f"Adaptive Kalman filter (pooled dynamic regression), weekly — Futu fees, "
                 f"HK${CAPITAL_HKD:,.0f} (EXPLORATORY)", fontsize=12.2, fontweight="bold")
    fig.text(0.01, -0.01, "State: beta_t on 38 features (random walk); innovation-adaptive q/r; online from 1996, "
             "no refits; execute next open, hold 5 days. Survivor-bounded universe; not a confirmatory result.",
             fontsize=7.6, color="#6b7280")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=220, bbox_inches="tight"); plt.close(fig)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    f, raw, adj, dates, valid = panel()
    preds = kalman_predict(f, valid)
    print(f"KF predictions: {len(preds):,} rows, {preds.date.nunique()} weeks")
    eq0, m0 = engine(preds, raw, adj, dates, 0)
    eq10, m10 = engine(preds, raw, adj, dates, 10)
    met0, met10 = metrics(eq0), metrics(eq10)
    res = {"capital_hkd": CAPITAL_HKD, "frequency": "weekly", "model": "adaptive Kalman (pooled DL regression)",
           "state": "beta_t random walk", "adaptive": {"alpha": ALPHA, "r0": R0, "q0": Q0},
           "holdout": [str(HOLD_START.date()), str(HOLD_END.date())],
           "futu_fees_only": {**met0, **m0}, "futu_plus_10bp_spread": {**met10, **m10}}
    tag = f"{int(round(CAPITAL_HKD/1000))}k"
    save_json(OUTDIR / f"futu_weekly_kalman_hk{tag}_results.json", res)
    png = OUTDIR / f"futu_weekly_kalman_hk{tag}.png"
    plot(eq0, eq10, {**met0, **m0}, {**met10, **m10}, png)
    eq0.to_parquet(OUTDIR / f"futu_weekly_kalman_hk{tag}_equity.parquet", index=False)
    print(json.dumps(res, indent=2, default=str)); print("png:", png)


if __name__ == "__main__":
    main()
