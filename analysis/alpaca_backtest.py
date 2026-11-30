"""EXPLORATORY Kalman backtest under Alpaca-style conditions.

Alpaca assumptions: $0 commission; fractional LONG orders (short leg whole shares only, because
Alpaca does not allow fractional shorts); SEC fee + FINRA TAF on sells; ETB borrow $0 base,
HTB borrow stress; spread/slippage scenarios. Data are still Yahoo/consolidated, not Alpaca IEX.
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
from analysis.kalman_long_short_study import predictions, benchmark, OUTDIR
from analysis.futu_weekly_reg_backtest import CAPITAL_HKD, HKD_USD, HOLD_START, HOLD_END

SEC_RATE = 0.0000206       # $20.60 per $1M, sells only
TAF_PER_SHARE = 0.000166   # max $8.30 per trade
TAF_MAX = 8.30


def reg_fee(value, shares, is_sell):
    if not is_sell:
        return 0.0
    return SEC_RATE * value + min(TAF_PER_SHARE * shares, TAF_MAX)


def run(preds, raw, adj, dates, wL, wS, borrow, spread_bps, label):
    pos = {d: i for i, d in enumerate(dates)}
    by_date = {d: g.sort_values("pred", ascending=False)[["ticker", "pred"]].to_numpy()
               for d, g in preds.groupby("date")}
    eq = CAPITAL_HKD / HKD_USD
    cur_l = cur_s = None
    rows = []
    for s in sorted(by_date):
        s = pd.Timestamp(s); i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        arr = by_date[s]
        top = next((tk for tk, _ in arr if tk in raw.columns and pd.notna(raw.loc[t1, tk])
                    and pd.notna(adj.loc[t1, tk]) and pd.notna(adj.loc[t2, tk])), None)
        bot = next((tk for tk, _ in arr[::-1] if tk in raw.columns and pd.notna(raw.loc[t1, tk])
                    and pd.notna(adj.loc[t1, tk]) and pd.notna(adj.loc[t2, tk]) and tk != top), None)
        if top is None or (wS > 0 and bot is None):
            continue
        cost = 0.0
        def trade(tkr, notional, is_sell, px):
            nonlocal cost
            if tkr is None or notional <= 0:
                return
            shares = notional / px
            cost += notional * spread_bps / 1e4 + reg_fee(notional, shares, is_sell)

        # long leg: fractional, full wL notional
        if top != cur_l:
            if cur_l is not None:
                trade(cur_l, wL * eq, True, float(raw.loc[t1, cur_l]))
            trade(top, wL * eq, False, float(raw.loc[t1, top]))
        # short leg: whole shares only
        s_eff = 0.0
        if wS > 0:
            px = float(raw.loc[t1, bot])
            n = int((wS * eq) / px)
            if bot != cur_s:
                if cur_s is not None:
                    # cover old short: buy
                    trade(cur_s, abs(prev_n * float(raw.loc[t1, cur_s])), False,
                          float(raw.loc[t1, cur_s]))
                trade(bot, n * px, True, px)  # short sale
            s_eff = (n * px) / eq
            prev_n = n
        cur_l, cur_s = top, bot if wS > 0 else None

        rL = float(adj.loc[t2, top] / adj.loc[t1, top] - 1)
        rS = float(adj.loc[t2, bot] / adj.loc[t1, bot] - 1) if wS > 0 else 0.0
        borrow_w = borrow / 52 * s_eff
        r = wL * rL - s_eff * rS - cost / eq - borrow_w
        eq *= (1 + r)
        rows.append({"date": t2, "equity_hkd": eq * HKD_USD, "ret": r,
                     "cost_hkd": cost * HKD_USD, "borrow_hkd": borrow_w * eq * HKD_USD,
                     "long": top, "short": bot if wS > 0 else ""})
    out = pd.DataFrame(rows).drop_duplicates("date").sort_values("date")
    return out, label


def metrics(df, bench, label):
    r = df["ret"]; n = len(r); A = 52
    cagr = (df["equity_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / n) - 1
    sr = r.mean() / r.std(ddof=1) * math.sqrt(A) if r.std(ddof=1) > 0 else np.nan
    dd = (df["equity_hkd"] / df["equity_hkd"].cummax() - 1).min()
    b = df.merge(bench, on="date", how="left")["benchmark_hkd"].pct_change().dropna()
    rr = df["ret"].iloc[-len(b):].reset_index(drop=True)
    beta = float(np.cov(rr, b, ddof=1)[0, 1] / np.var(b, ddof=1)) if len(b) > 2 else np.nan
    br = bench["benchmark_hkd"].pct_change().dropna()
    return {"label": label, "weeks": int(n), "final_hkd": float(df["equity_hkd"].iloc[-1]),
            "cagr": float(cagr), "sharpe": float(sr), "max_dd": float(dd),
            "beta_vs_benchmark": beta, "cost_hkd": float(df["cost_hkd"].sum()),
            "borrow_hkd": float(df["borrow_hkd"].sum()),
            "benchmark_cagr": float((bench["benchmark_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / len(bench)) - 1),
            "benchmark_sharpe": float(br.mean() / br.std(ddof=1) * math.sqrt(A))}


def plot(series, bench, path):
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                         "axes.edgecolor": "#d0d4da", "axes.grid": True, "grid.color": "#e8ebef",
                         "font.size": 9.5, "axes.titlesize": 11, "axes.titleweight": "bold"})
    fig, ax = plt.subplots(figsize=(12.5, 5.6), constrained_layout=True)
    colors = ["#1f4e79", "#0f766e", "#c2410c", "#7c3aed"]
    for (df, label), c in zip(series, colors):
        ax.plot(df["date"], df["equity_hkd"], lw=1.8, color=c, label=label)
    ax.plot(bench["date"], bench["benchmark_hkd"], color="#6b7280", lw=1.4, label="Benchmark (EW PIT)")
    ax.set_title("Kalman weekly strategies under Alpaca-style conditions — HK$1M (EXPLORATORY)")
    ax.set_ylabel("HKD")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    ax.legend(fontsize=8.5, frameon=False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    fig.savefig(path, dpi=220, bbox_inches="tight"); plt.close(fig)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    preds, raw, adj, dates = predictions()
    bench = benchmark(raw, adj, dates, preds)
    scenarios = [
        (1.0, 0.0, 0.0, 5.0, "Long-only top-1 (fractional)"),
        (0.5, 0.5, 0.0, 5.0, "LS 50/50 — ETB free borrow"),
        (0.5, 0.5, 0.20, 10.0, "LS 50/50 — HTB 20%/yr stress"),
        (1.0, 1.0, 0.0, 5.0, "LS 100/100 — ETB, gross 200%"),
    ]
    results = {"assumptions": {"commission": 0, "fractional_long": True,
                               "fractional_short": False, "sec_fee_sells": SEC_RATE,
                               "taf_per_share": TAF_PER_SHARE, "data": "Yahoo consolidated (not Alpaca IEX)"},
               "holdout": [str(HOLD_START.date()), str(HOLD_END.date())]}
    series = []
    for wL, wS, borrow, spread, label in scenarios:
        df, _ = run(preds, raw, adj, dates, wL, wS, borrow, spread, label)
        results[label] = metrics(df, bench, label)
        series.append((df, label))
        df.to_parquet(OUTDIR / f"alpaca_{int(wL*100)}_{int(wS*100)}_{int(borrow*100)}.parquet", index=False)
    save_json(OUTDIR / "alpaca_backtest_results.json", results)
    png = OUTDIR / "alpaca_backtest.png"
    plot(series, bench, png)
    print(json.dumps(results, indent=2, default=str)); print("png:", png)


if __name__ == "__main__":
    main()
