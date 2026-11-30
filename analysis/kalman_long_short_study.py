"""EXPLORATORY long-top1 / short-bottom1 Kalman backtest (weekly, open-to-open, Futu fees).

Primary: dollar-neutral 50% long / 50% short (gross 100%). Stress: 100%/100% (gross 200%).
Borrow cost 5%/yr primary, 20%/yr stress. Short availability/locate/squeeze risk NOT modelled.
Survivor-bounded universe especially biases the short leg; exploratory only.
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
from analysis.adaptive_kalman import replay
from analysis.futu_weekly_kalman_backtest import panel
from analysis.futu_reg_backtest import futu_fee
from analysis.futu_weekly_reg_backtest import CAPITAL_HKD, HKD_USD, HOLD_START, HOLD_END, OUTDIR

BORROW = float(os.environ.get("LS_BORROW", "0.05"))


def predictions():
    f, raw, adj, dates, _ = panel()
    _, _, preds = replay(f, MODEL_FEATURES, prediction_start=HOLD_START)
    return preds, raw, adj, dates


def run(preds, raw, adj, dates, wL, wS, borrow=BORROW, label=""):
    pos = {d: i for i, d in enumerate(dates)}
    by_date = {d: g.sort_values("pred", ascending=False)[["ticker", "pred"]].to_numpy()
               for d, g in preds.groupby("date")}
    eq = CAPITAL_HKD / HKD_USD  # USD equity
    cur_l = cur_s = None
    rows = []
    for s in sorted(by_date):
        s = pd.Timestamp(s); i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        arr = by_date[s]
        top = next((tk for tk, _ in arr
                    if tk in raw.columns and pd.notna(raw.loc[t1, tk]) and pd.notna(adj.loc[t1, tk])
                    and pd.notna(adj.loc[t2, tk])), None)
        bot = next((tk for tk, _ in arr[::-1]
                    if tk in raw.columns and pd.notna(raw.loc[t1, tk]) and pd.notna(adj.loc[t1, tk])
                    and pd.notna(adj.loc[t2, tk]) and tk != top), None)
        if top is None or (wS > 0 and bot is None):
            continue
        fee = 0.0
        def leg_fee(tkr, w, is_sell):
            if tkr is None or w <= 0:
                return 0.0
            px = float(raw.loc[t1, tkr])
            n = max(1, int((w * eq / px)))
            return futu_fee(n * px, n, is_sell)
        if top != cur_l:
            fee += leg_fee(cur_l, wL, True) + leg_fee(top, wL, False)
        if wS > 0 and bot != cur_s:
            fee += leg_fee(cur_s, wS, False) + leg_fee(bot, wS, True)  # cover (buy), short (sell)
        cur_l, cur_s = top, bot if wS > 0 else None
        rL = float(adj.loc[t2, top] / adj.loc[t1, top] - 1)
        rS = float(adj.loc[t2, bot] / adj.loc[t1, bot] - 1) if wS > 0 else 0.0
        borrow_w = borrow / 52 * wS
        r = wL * rL - wS * rS - fee / eq - borrow_w
        eq *= (1 + r)
        rows.append({"date": t2, "equity_hkd": eq * HKD_USD, "ret": r,
                     "fee_hkd": fee * HKD_USD, "long": top, "short": bot if wS > 0 else ""})
    out = pd.DataFrame(rows).drop_duplicates("date").sort_values("date")
    return out, label


def benchmark(raw, adj, dates, preds):
    pos = {d: i for i, d in enumerate(dates)}
    uni = pd.read_parquet(config.DERIVED / "sp500_universe_all_pit.parquet")
    uni = uni[uni["in_universe"]]
    memo = {d: set(g["ticker"]) for d, g in uni.groupby("date")}
    eq = 1.0; rows = []
    for s in sorted(preds["date"].unique()):
        s = pd.Timestamp(s); i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        rets = [adj.loc[t2, tk] / adj.loc[t1, tk] - 1 for tk in memo.get(s, set())
                if tk in adj.columns and pd.notna(adj.loc[t1, tk]) and pd.notna(adj.loc[t2, tk])
                and adj.loc[t1, tk] > 0]
        if rets:
            eq *= (1 + float(np.mean(rets)))
            rows.append({"date": t2, "benchmark_hkd": eq * CAPITAL_HKD})
    return pd.DataFrame(rows).drop_duplicates("date")


def metrics(df, bench, label):
    r = df["ret"]; n = len(r); A = 52
    cagr = (df["equity_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / n) - 1
    sr = r.mean() / r.std(ddof=1) * math.sqrt(A) if r.std(ddof=1) > 0 else np.nan
    dd = (df["equity_hkd"] / df["equity_hkd"].cummax() - 1).min()
    b = df.merge(bench, on="date", how="left")["benchmark_hkd"].pct_change().dropna()
    rr = df["ret"].iloc[-len(b):].reset_index(drop=True)
    beta = float(np.cov(rr, b, ddof=1)[0, 1] / np.var(b, ddof=1)) if len(b) > 2 else np.nan
    br = bench["benchmark_hkd"].pct_change().dropna()
    return {"label": label, "weeks": int(n), "cagr": float(cagr), "sharpe": float(sr),
            "max_dd": float(dd), "beta_vs_benchmark": beta,
            "mean_weekly": float(r.mean()), "fees_hkd": float(df["fee_hkd"].sum()),
            "final_hkd": float(df["equity_hkd"].iloc[-1]),
            "benchmark_cagr": float((bench["benchmark_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / len(bench)) - 1),
            "benchmark_sharpe": float(br.mean() / br.std(ddof=1) * math.sqrt(A))}


def plot(series, bench, path):
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                         "axes.edgecolor": "#d0d4da", "axes.grid": True, "grid.color": "#e8ebef",
                         "font.size": 9.5, "axes.titlesize": 11, "axes.titleweight": "bold"})
    colors = ["#1f4e79", "#c2410c", "#0f766e"]
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.4), constrained_layout=True)
    ax = axes[0]
    for (df, label), c in zip(series, colors):
        ax.plot(df["date"], df["equity_hkd"], lw=1.8, color=c, label=label)
    ax.plot(bench["date"], bench["benchmark_hkd"], color="#6b7280", lw=1.4, label="Benchmark (EW PIT)")
    ax.set_title("Equity — long top-1 / short bottom-1, HK$1M, Futu fees + borrow 5%/yr")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    ax.legend(fontsize=8, frameon=False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax = axes[1]
    for (df, label), c in zip(series, colors):
        dd = df["equity_hkd"] / df["equity_hkd"].cummax() - 1
        ax.plot(df["date"], dd * 100, lw=1.5, color=c, label=label)
    ax.set_title("Drawdown")
    ax.set_ylabel("%")
    ax.legend(fontsize=8, frameon=False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.suptitle("S&P 500 Kalman long-short — EXPLORATORY (survivor-bounded; short locate/squeeze not modelled)",
                 fontsize=11.5, fontweight="bold")
    fig.savefig(path, dpi=220, bbox_inches="tight"); plt.close(fig)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    preds, raw, adj, dates = predictions()
    bench = benchmark(raw, adj, dates, preds)
    results = {"borrow_rate": BORROW, "capital_hkd": CAPITAL_HKD, "holdout": [str(HOLD_START.date()), str(HOLD_END.date())],
               "note": "long top-1 / short bottom-1; short availability, recalls and squeeze risk NOT modelled"}
    series = []
    for wL, wS, label in [(1.0, 0.0, "Long-only top-1"), (0.5, 0.5, "Long-short 50/50 (gross 100%)"),
                          (1.0, 1.0, "Long-short 100/100 (gross 200%)")]:
        df, _ = run(preds, raw, adj, dates, wL, wS, label=label)
        results[label] = metrics(df, bench, label)
        series.append((df, label))
        df.to_parquet(OUTDIR / f"ls_{label.split()[0].replace('-', '_')}_{int(wL*100)}_{int(wS*100)}.parquet", index=False)
    save_json(OUTDIR / "kalman_long_short_results.json", results)
    png = OUTDIR / "kalman_long_short.png"
    plot(series[:2] + [series[2]], bench, png)
    print(json.dumps(results, indent=2, default=str)); print("png:", png)


if __name__ == "__main__":
    main()
