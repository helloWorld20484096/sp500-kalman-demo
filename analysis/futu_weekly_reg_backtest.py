"""EXPLORATORY weekly Reg model with rolling-window training, Futu fees, HK$1M.

Conventions: signal at last trading day of each ISO week; execute next open; hold 5 trading days
to the following week's open. Label = adj_open(t+5)/adj_open(t+1)-1. Rolling 5-year weekly
training window, retrained at the first signal of each month. Top-1 PIT member; whole shares;
Futu fees; 10bp/side spread stress. Survivor-bounded universe -> exploratory only.
"""
import json
import os
from pathlib import Path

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
from analysis.futu_reg_backtest import futu_fee

DERIVED = config.DERIVED
OUTDIR = config.RESULTS.parent / "2026-11-30-sp500-past-members-exploratory"
PRICES = DERIVED / "sp500_combined_prices.parquet"
UNIVERSE = DERIVED / "sp500_universe_all_pit.parquet"
FEATURES = DERIVED / "sp500_price_features_combined.parquet"
CAPITAL_HKD = float(os.environ.get("FUTU_CAPITAL_HKD", "1000000"))
HKD_USD = 7.8
HOLD_START = pd.Timestamp("2025-11-01")
HOLD_END = pd.Timestamp("2026-11-27")
WINDOW_YEARS = 5
EMBARGO_DAYS = 20
SEED = config.SEED
REFIT = os.environ.get("WEEKLY_REFIT", "1") == "1"
MODE = "rolling_monthly" if REFIT else "all_data_no_refit"
TARGET_MODE = os.environ.get("WEEKLY_TARGET", "raw_log10")


def weekly_panel():
    p = pd.read_parquet(PRICES, columns=["date", "ticker", "open", "close", "adj_close"])
    p = p[(p["open"] > 0) & (p["close"] > 0) & p["adj_close"].notna()]
    p["adj_open"] = p["open"] * p["adj_close"] / p["close"]
    raw = p.pivot(index="date", columns="ticker", values="open").sort_index()
    adj = p.pivot(index="date", columns="ticker", values="adj_open").sort_index()
    dates = pd.DatetimeIndex(adj.index)

    # last trading day of each ISO week
    dser = pd.Series(dates, index=dates)
    iso = dser.index.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    signal_dates = pd.DatetimeIndex(dser.groupby(key).max().sort_values().values)
    pos = {d: i for i, d in enumerate(dates)}
    valid = [d for d in signal_dates if pos[d] + 6 < len(dates) and d <= HOLD_END]
    i1 = [pos[d] + 1 for d in valid]
    i6 = [pos[d] + 6 for d in valid]
    fut = adj.iloc[i6].to_numpy() / adj.iloc[i1].to_numpy() - 1
    wk = pd.DataFrame(fut, index=pd.DatetimeIndex(valid), columns=adj.columns)
    lab = wk.stack(dropna=True).rename("fwd_ret").reset_index()
    lab.columns = ["date", "ticker", "fwd_ret"]
    uni = pd.read_parquet(UNIVERSE)
    uni = uni[uni["in_universe"]][["date", "ticker"]]
    lab = lab.merge(uni, on=["date", "ticker"], how="inner")
    return lab, raw, adj, dates, valid


def _zscore(s: pd.Series) -> pd.Series:
    lo, hi = s.quantile([0.01, 0.99])
    w = s.clip(lo, hi)
    sd = w.std(ddof=1)
    return (w - w.mean()) / sd if sd and sd > 0 else w * 0.0


def load_training_panel(lab):
    f = pd.read_parquet(FEATURES)
    sig = set(lab["date"].unique())
    f = f[f["date"].isin(sig)]
    df = f.merge(lab, on=["date", "ticker"], how="inner")
    if TARGET_MODE == "rank":
        df["target"] = df.groupby("date")["fwd_ret"].rank(pct=True)
    elif TARGET_MODE == "zscore":
        df["target"] = df.groupby("date")["fwd_ret"].transform(_zscore)
    else:
        df["target"] = np.log10(1 + df["fwd_ret"])
    df = df[np.isfinite(df["target"])].reset_index(drop=True)
    return df


def fit_predict(df, signal_dates, raw, adj):
    cfg = dict(objective="reg:squarederror", eval_metric="rmse", n_estimators=500,
               learning_rate=0.05, max_depth=3, min_child_weight=10, subsample=0.7,
               colsample_bytree=0.7, reg_lambda=1.0, tree_method="hist",
               random_state=SEED, n_jobs=4)
    sig_all = sorted(df["date"].unique())
    sig_arr = np.array(sig_all)
    preds, last_fit_month = [], None
    model = None

    if not REFIT:
        cutoff = pd.Timestamp(HOLD_START) - pd.Timedelta(days=EMBARGO_DAYS)
        train_sig = sig_arr[sig_arr <= np.datetime64(cutoff)]
        tr = df[df["date"].isin(set(train_sig))].sort_values(["date", "ticker"])
        model = XGBRegressor(**cfg)
        model.fit(tr[MODEL_FEATURES], tr["target"], verbose=False)
        print(f"single fit on all pre-holdout data: {len(tr):,} rows, "
              f"signals {pd.Timestamp(train_sig[0]).date()}..{pd.Timestamp(train_sig[-1]).date()}", flush=True)
        for s in signal_dates:
            day = df[df["date"] == pd.Timestamp(s)]
            if day.empty:
                continue
            p = day[["date", "ticker"]].copy()
            p["pred"] = model.predict(day[MODEL_FEATURES])
            preds.append(p)
        return pd.concat(preds, ignore_index=True) if preds else pd.DataFrame()
    for s in signal_dates:
        s = pd.Timestamp(s)
        month = (s.year, s.month)
        lo = s - pd.DateOffset(years=WINDOW_YEARS)
        hi_pos = np.searchsorted(sig_arr, np.datetime64(s - pd.Timedelta(days=EMBARGO_DAYS)), side="right")
        train_sig = sig_arr[:hi_pos]
        train_sig = train_sig[train_sig >= np.datetime64(lo)]
        if model is None or month != last_fit_month:
            tr = df[df["date"].isin(set(train_sig))]
            if len(tr) < 5000:
                continue
            tr = tr.sort_values(["date", "ticker"])
            model = XGBRegressor(**cfg)
            model.fit(tr[MODEL_FEATURES], tr["target"], verbose=False)
            last_fit_month = month
            print(f"fit for {s.date()}: {len(tr):,} rows", flush=True)
        day = df[df["date"] == s]
        if day.empty:
            continue
        p = day[["date", "ticker"]].copy()
        p["pred"] = model.predict(day[MODEL_FEATURES])
        preds.append(p)
    return pd.concat(preds, ignore_index=True) if preds else pd.DataFrame()


def engine(preds, raw, adj, dates, spread_bps):
    pos = {d: i for i, d in enumerate(dates)}
    uni = pd.read_parquet(UNIVERSE)
    uni = uni[uni["in_universe"]]
    memo = {d: set(g["ticker"]) for d, g in uni.groupby("date")}
    by_date = {d: g.sort_values("pred", ascending=False)[["ticker", "pred"]].to_numpy()
               for d, g in preds.groupby("date")}

    cash, shares, holding = CAPITAL_HKD / HKD_USD, 0, None
    fee_total = 0.0
    trades = 0
    rows = []
    for s in sorted(by_date):
        s = pd.Timestamp(s)
        i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        pick = None
        for tk, _ in by_date[s]:
            if tk in raw.columns and pd.notna(raw.loc[t1, tk]) and pd.notna(adj.loc[t1, tk]) \
                    and pd.notna(adj.loc[t2, tk]) and tk in memo.get(s, set()):
                pick = tk; break
        if pick is None:
            continue
        fee_period = 0.0; switched = False
        if holding != pick:
            if holding is not None and shares > 0:
                value = shares * float(raw.loc[t1, holding])
                fee = futu_fee(value, shares, True)
                cash += value * (1 - spread_bps / 1e4) - fee
                fee_total += fee; fee_period += fee; shares = 0; trades += 1; switched = True
            price = float(raw.loc[t1, pick]); eff = price * (1 + spread_bps / 1e4)
            n = int(cash // eff) if eff > 0 else 0
            if n >= 1:
                notional = n * price; fee = futu_fee(notional, n, False)
                cost = n * eff + fee
                if cost > cash:
                    n -= 1
                    if n >= 1:
                        notional = n * price; fee = futu_fee(notional, n, False); cost = n * eff + fee
                if n >= 1 and cost <= cash:
                    cash -= cost; shares = n; holding = pick
                    fee_total += fee; fee_period += fee; trades += 1; switched = True
        ret = float(adj.loc[t2, holding] / adj.loc[t1, holding])
        eq = cash + shares * float(raw.loc[t1, holding]) * ret
        rows.append({"date": t2, "equity_usd": eq, "pick": holding, "switched": switched,
                     "fee_usd": fee_period})
    eq = pd.DataFrame(rows).drop_duplicates("date").sort_values("date")

    bench_rows, bval = [], CAPITAL_HKD / HKD_USD
    for s in sorted(by_date):
        s = pd.Timestamp(s); i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        rets = []
        for tk in memo.get(s, set()):
            if tk in adj.columns:
                a1, a2 = adj.loc[t1, tk], adj.loc[t2, tk]
                if pd.notna(a1) and pd.notna(a2) and a1 > 0:
                    rets.append(a2 / a1 - 1)
        if rets:
            bval *= (1 + float(np.mean(rets)))
        bench_rows.append({"date": t2, "benchmark_usd": bval})
    bench = pd.DataFrame(bench_rows).drop_duplicates("date")
    out = eq.merge(bench, on="date", how="left")
    out["equity_hkd"] = out["equity_usd"] * HKD_USD
    out["benchmark_hkd"] = out["benchmark_usd"] * HKD_USD
    out["fee_hkd"] = out["fee_usd"] * HKD_USD
    out["cum_fees_hkd"] = out["fee_hkd"].cumsum()
    return out, {"trades": trades, "fees_hkd": fee_total * HKD_USD,
                 "final_hkd": float(out["equity_hkd"].iloc[-1]), "spread_bps": spread_bps}


def metrics(eq):
    A = 52.0  # weekly observations per year
    n = len(eq)  # weekly holding periods
    r = eq["equity_hkd"].pct_change().dropna()
    cagr = (eq["equity_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / max(n, 1)) - 1
    sharpe = r.mean() / r.std(ddof=1) * np.sqrt(A) if r.std(ddof=1) > 0 else np.nan
    dd = (eq["equity_hkd"] / eq["equity_hkd"].cummax() - 1).min()
    br = eq["benchmark_hkd"].pct_change().dropna()
    bsharpe = br.mean() / br.std(ddof=1) * np.sqrt(A) if br.std(ddof=1) > 0 else np.nan
    bcagr = (eq["benchmark_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / max(n, 1)) - 1
    return {"cagr": float(cagr), "sharpe": float(sharpe), "max_dd": float(dd),
            "benchmark_cagr": float(bcagr), "benchmark_sharpe": float(bsharpe), "weeks": int(n)}


def plot(eq0, eq10, m0, m10, path):
    plt.rcParams.update({"figure.facecolor": "white", "axes.facecolor": "white",
                         "axes.edgecolor": "#d0d4da", "axes.grid": True, "grid.color": "#e8ebef",
                         "grid.linewidth": 0.8, "font.size": 9.5, "axes.titlesize": 11,
                         "axes.titleweight": "bold"})
    blue, teal, orange, gray = "#1f4e79", "#0f766e", "#c2410c", "#6b7280"
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 8.8), constrained_layout=True)
    ax = axes[0, 0]
    ax.plot(eq0["date"], eq0["equity_hkd"], color=blue, lw=2, label="Weekly Reg + Futu fees")
    ax.plot(eq10["date"], eq10["equity_hkd"], color=orange, lw=1.3, ls="--",
            label="Weekly Reg + Futu + 10bp spread")
    ax.plot(eq0["date"], eq0["benchmark_hkd"], color=gray, lw=1.5, label="Benchmark (EW PIT)")
    ax.set_title(f"Equity — HK${CAPITAL_HKD:,.0f}, weekly rebalance, open-to-open")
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

    mode_label = (f"rolling {WINDOW_YEARS}y, monthly refit" if REFIT
                  else "single fit on all pre-holdout data, no refit")
    fig.suptitle(f"Weekly Reg model (target: {TARGET_MODE}), {mode_label} — Futu fees, "
                 f"HK${CAPITAL_HKD:,.0f} (EXPLORATORY)", fontsize=12.2, fontweight="bold")
    fig.text(0.01, -0.01, "Signal last trading day of week; execute next open; hold 5 trading days; "
             f"{mode_label}. Survivor-bounded universe; not a confirmatory result.",
             fontsize=7.6, color="#6b7280")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=220, bbox_inches="tight"); plt.close(fig)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    lab, raw, adj, dates, valid_signals = weekly_panel()
    df = load_training_panel(lab)
    hold_signals = [s for s in valid_signals if pd.Timestamp(s) >= HOLD_START]
    preds = fit_predict(df, hold_signals, raw, adj)
    print(f"weekly predictions: {len(preds):,} rows, {preds.date.nunique()} weeks")
    eq0, m0 = engine(preds, raw, adj, dates, 0)
    eq10, m10 = engine(preds, raw, adj, dates, 10)
    met0, met10 = metrics(eq0), metrics(eq10)
    res = {"capital_hkd": CAPITAL_HKD, "frequency": "weekly", "mode": MODE,
           "target": TARGET_MODE,
           "window_years": WINDOW_YEARS if REFIT else "all_pre_holdout",
           "retrain": "monthly" if REFIT else "none",
           "holdout": [str(HOLD_START.date()), str(HOLD_END.date())],
           "futu_fees_only": {**met0, **m0}, "futu_plus_10bp_spread": {**met10, **m10}}
    tag = f"{int(round(CAPITAL_HKD/1000))}k" + ("" if REFIT else "_norefit") + f"_{TARGET_MODE}"
    save_json(OUTDIR / f"futu_weekly_hk{tag}_reg_results.json", res)
    png = OUTDIR / f"futu_weekly_hk{tag}_reg.png"
    plot(eq0, eq10, {**met0, **m0}, {**met10, **m10}, png)
    eq0.to_parquet(OUTDIR / f"futu_weekly_hk{tag}_reg_equity.parquet", index=False)
    print(json.dumps(res, indent=2, default=str)); print("png:", png)


if __name__ == "__main__":
    main()
