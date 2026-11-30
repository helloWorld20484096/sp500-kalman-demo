"""Futu-fee-aware backtest of the Reg model, HK$100k, S&P 500 PIT universe (holdout).

EXPLORATORY: survivor-bounded universe (combined current + 268 recovered past members).
Whole-share orders; Futu commission/platform minimums; SEC fee on sells; optional spread stress.
Produces a 4-panel PNG plus results JSON.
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

DERIVED = config.DERIVED
OUTDIR = config.RESULTS.parent / "2026-11-30-sp500-past-members-exploratory"
PRICES = DERIVED / "sp500_combined_prices.parquet"
UNIVERSE = DERIVED / "sp500_universe_all_pit.parquet"
FEATURES = DERIVED / "sp500_price_features_combined.parquet"
LABELS = DERIVED / "sp500_price_labels_combined.parquet"
MODEL_FEATURES_FILE = DERIVED / "reg_holdout_predictions_open.parquet"

DEV_END = pd.Timestamp("2025-10-31")
HOLD_START = pd.Timestamp("2025-11-01")
HOLD_END = pd.Timestamp("2026-11-27")
HKD_USD = 7.8
CAPITAL_HKD = float(os.environ.get("FUTU_CAPITAL_HKD", "100000"))
TAG = f"{int(round(CAPITAL_HKD / 1000))}k"
SEED = config.SEED

import sys
sys.path.insert(0, str(config.REPO))
from analysis.sp500_price_features import MODEL_FEATURES  # noqa: E402


def futu_fee(value: float, shares: int, is_sell: bool) -> float:
    """Futu HK US-stock schedule (whole shares)."""
    comm = min(max(0.0049 * shares, 0.99), 0.005 * value)
    plat = min(max(0.005 * shares, 1.00), 0.005 * value)
    settle = 0.003 * shares
    cat = 0.000003 * shares
    sec = max(0.0000206 * value, 0.01) if is_sell else 0.0
    return comm + plat + settle + cat + sec


def open_to_open_labels() -> pd.DataFrame:
    """Label = adj_open(t+2)/adj_open(t+1) - 1; open adjusted by adj_close/close."""
    p = pd.read_parquet(PRICES, columns=["date", "ticker", "open", "close", "adj_close"])
    p = p[(p["open"] > 0) & (p["close"] > 0) & p["adj_close"].notna()]
    p["adj_open"] = p["open"] * p["adj_close"] / p["close"]
    wide = p.pivot(index="date", columns="ticker", values="adj_open").sort_index()
    fwd = wide.shift(-2) / wide.shift(-1) - 1
    lab = fwd.stack(dropna=True).rename("fwd_ret").reset_index()
    lab.columns = ["date", "ticker", "fwd_ret"]
    uni = pd.read_parquet(UNIVERSE)
    uni = uni[uni["in_universe"]][["date", "ticker"]]
    return lab.merge(uni, on=["date", "ticker"], how="inner")


def load_data():
    f = pd.read_parquet(FEATURES)
    l = open_to_open_labels()
    df = f.merge(l, on=["date", "ticker"], how="inner")
    df = df.sort_values(["date", "ticker"]).reset_index(drop=True)
    df["target"] = np.log10(1 + df["fwd_ret"])
    df = df[np.isfinite(df["target"])].reset_index(drop=True)
    return df


def train_predict():
    df = load_data()
    dev = df[df["date"] <= DEV_END]
    hold = df[df["date"] >= HOLD_START]
    cfg = dict(objective="reg:squarederror", eval_metric="rmse", n_estimators=500,
               learning_rate=0.05, max_depth=3, min_child_weight=10, subsample=0.7,
               colsample_bytree=0.7, reg_lambda=1.0, tree_method="hist",
               random_state=SEED, n_jobs=4)
    m = XGBRegressor(**cfg)
    ds = dev.sort_values(["date", "ticker"])
    m.fit(ds[MODEL_FEATURES], ds["target"], verbose=False)
    hp = hold[["date", "ticker", "fwd_ret"]].copy()
    hp["pred"] = m.predict(hold[MODEL_FEATURES])
    hp.to_parquet(MODEL_FEATURES_FILE, index=False)
    print(f"predictions: {hp.shape}, dates {hp.date.min().date()}->{hp.date.max().date()}")
    return hp


def price_tables():
    p = pd.read_parquet(PRICES, columns=["date", "ticker", "open", "close", "adj_close"])
    p = p[(p["date"] >= HOLD_START - pd.Timedelta(days=10)) & (p["date"] <= HOLD_END)]
    p = p[(p["open"] > 0) & (p["close"] > 0)]
    p["adj_open"] = p["open"] * p["adj_close"] / p["close"]
    raw = p.pivot(index="date", columns="ticker", values="open").sort_index()
    adj = p.pivot(index="date", columns="ticker", values="adj_open").sort_index()
    return raw, adj


def run_engine(preds, raw, adj, spread_bps: float = 0.0):
    dates = pd.DatetimeIndex(adj.index)
    pos = {d: i for i, d in enumerate(dates)}
    uni = pd.read_parquet(UNIVERSE)
    uni = uni[uni["in_universe"]]
    memo = {d: set(g["ticker"]) for d, g in uni.groupby("date")}

    preds = preds.sort_values(["date", "pred"], ascending=[True, False])
    by_date = {d: g[["ticker", "pred"]].to_numpy() for d, g in preds.groupby("date")}

    cash = CAPITAL_HKD / HKD_USD
    shares = 0
    holding = None
    equity_rows = []
    fee_total = 0.0
    trades = 0

    signal_dates = sorted(by_date)
    first_fill = None
    for d in signal_dates:
        ts = pd.Timestamp(d)
        i = pos.get(ts)
        if i is None or i + 2 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 2]

        pick = None
        for tk, _ in by_date[d]:
            if tk in raw.columns and pd.notna(raw.loc[t1, tk]) and pd.notna(adj.loc[t1, tk]) \
                    and pd.notna(adj.loc[t2, tk]) and tk in memo.get(ts, set()):
                pick = tk
                break
        if pick is None:
            continue

        fee_period = 0.0
        switched = False
        if holding != pick:
            if holding is not None and shares > 0:
                px_sell = float(raw.loc[t1, holding])
                value = shares * px_sell
                fee = futu_fee(value, shares, is_sell=True)
                proceeds = value * (1 - spread_bps / 1e4) - fee
                cash += proceeds
                fee_total += fee
                fee_period += fee
                shares = 0
                trades += 1
                switched = True
            price = float(raw.loc[t1, pick])
            budget = cash
            eff_price = price * (1 + spread_bps / 1e4)
            n = int(budget // eff_price) if eff_price > 0 else 0
            if n >= 1:
                notional = n * price
                fee = futu_fee(notional, n, is_sell=False)
                cost = n * eff_price + fee
                if cost > cash:
                    n -= 1
                    if n >= 1:
                        notional = n * price
                        fee = futu_fee(notional, n, is_sell=False)
                        cost = n * eff_price + fee
                if n >= 1 and cost <= cash:
                    cash -= cost
                    shares = n
                    holding = pick
                    fee_total += fee
                    fee_period += fee
                    trades += 1
                    switched = True
            if first_fill is None:
                first_fill = t1

        ret = float(adj.loc[t2, holding] / adj.loc[t1, holding])
        eq = cash + shares * float(raw.loc[t1, holding]) * ret
        equity_rows.append({"date": t2, "equity_usd": eq, "pick": holding,
                            "switched": switched, "fee_usd": fee_period})

        # benchmark for the same interval
    eq = pd.DataFrame(equity_rows).drop_duplicates("date").sort_values("date")
    # benchmark EW over intervals
    bench = []
    bench_val = CAPITAL_HKD / HKD_USD
    for d in signal_dates:
        ts = pd.Timestamp(d)
        i = pos.get(ts)
        if i is None or i + 2 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 2]
        tickers = [tk for tk in memo.get(ts, set()) if tk in adj.columns]
        rets = []
        for tk in tickers:
            a1, a2 = adj.loc[t1, tk], adj.loc[t2, tk]
            if pd.notna(a1) and pd.notna(a2) and a1 > 0:
                rets.append(a2 / a1 - 1)
        if rets:
            bench_val *= (1 + float(np.mean(rets)))
        bench.append({"date": t2, "benchmark_usd": bench_val})
    bench = pd.DataFrame(bench).drop_duplicates("date")
    out = eq.merge(bench, on="date", how="left")
    out["equity_hkd"] = out["equity_usd"] * HKD_USD
    out["benchmark_hkd"] = out["benchmark_usd"] * HKD_USD
    out["fee_hkd"] = out["fee_usd"] * HKD_USD
    out["cum_fees_hkd"] = out["fee_hkd"].cumsum()
    out["fees_hkd"] = fee_total * HKD_USD
    meta = {"trades": trades, "fees_usd": fee_total, "fees_hkd": fee_total * HKD_USD,
            "final_usd": float(out["equity_usd"].iloc[-1]),
            "final_hkd": float(out["equity_hkd"].iloc[-1]),
            "spread_bps": spread_bps}
    return out, meta


def metrics(eq):
    r = eq["equity_hkd"].pct_change().dropna()
    n = len(r)
    cagr = (eq["equity_hkd"].iloc[-1] / eq["equity_hkd"].iloc[0]) ** (252 / n) - 1 if n else np.nan
    sharpe = r.mean() / r.std(ddof=1) * np.sqrt(252) if r.std(ddof=1) > 0 else np.nan
    dd = (eq["equity_hkd"] / eq["equity_hkd"].cummax() - 1).min()
    br = eq["benchmark_hkd"].pct_change().dropna()
    bsharpe = br.mean() / br.std(ddof=1) * np.sqrt(252) if br.std(ddof=1) > 0 else np.nan
    bcagr = (eq["benchmark_hkd"].iloc[-1] / eq["benchmark_hkd"].iloc[0]) ** (252 / n) - 1 if n else np.nan
    return {"cagr": float(cagr), "sharpe": float(sharpe), "max_dd": float(dd),
            "benchmark_cagr": float(bcagr), "benchmark_sharpe": float(bsharpe), "days": int(n)}


def plot(eq0, eq10, m0, m10, path: Path):
    plt.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white",
        "axes.edgecolor": "#d0d4da", "axes.grid": True, "grid.color": "#e8ebef",
        "grid.linewidth": 0.8, "font.size": 9.5, "axes.titlesize": 11,
        "axes.titleweight": "bold", "axes.labelsize": 9.5,
    })
    blue, teal, orange, gray = "#1f4e79", "#0f766e", "#c2410c", "#6b7280"
    fig, axes = plt.subplots(2, 2, figsize=(13.5, 8.8), constrained_layout=True)
    ax = axes[0, 0]
    ax.plot(eq0["date"], eq0["equity_hkd"], color=blue, lw=2.0, label="Reg + Futu fees")
    ax.plot(eq10["date"], eq10["equity_hkd"], color=orange, lw=1.4, ls="--", label="Reg + Futu fees + 10bp spread/side")
    ax.plot(eq0["date"], eq0["benchmark_hkd"], color=gray, lw=1.5, label="Benchmark (EW PIT members)")
    ax.set_title(f"Equity — HK${CAPITAL_HKD:,.0f}, Futu fees, open-to-open, Nov 2025–Nov 2026")
    ax.set_ylabel("HKD")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    ax.legend(loc="upper left", fontsize=8.5, frameon=False)
    ann = (f"CAGR {m0['cagr']:.1%}  Sharpe {m0['sharpe']:.2f}  MDD {m0['max_dd']:.1%}\n"
           f"Benchmark CAGR {m0['benchmark_cagr']:.1%}  Sharpe {m0['benchmark_sharpe']:.2f}")
    ax.text(0.99, 0.02, ann, transform=ax.transAxes, ha="right", va="bottom", fontsize=8.3, color="#374151")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))

    ax = axes[0, 1]
    for data, color, label in [(eq0, blue, "Futu fees"), (eq10, orange, "Futu + 10bp spread")]:
        dd = data["equity_hkd"] / data["equity_hkd"].cummax() - 1
        ax.plot(data["date"], dd * 100, color=color, lw=1.6 if color == blue else 1.2,
                ls="-" if color == blue else "--", label=label)
    ax.fill_between(eq0["date"], eq0["equity_hkd"] / eq0["equity_hkd"].cummax() * 100 - 100, 0,
                    color=blue, alpha=0.08)
    ax.set_title("Drawdown")
    ax.set_ylabel("%")
    ax.legend(loc="lower left", fontsize=8.5, frameon=False)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))

    ax = axes[1, 0]
    r0 = eq0["equity_hkd"].pct_change().dropna() * 100
    r10 = eq10["equity_hkd"].pct_change().dropna() * 100
    bins = np.linspace(min(r0.min(), r10.min()), max(r0.max(), r10.max()), 34)
    ax.hist(r0, bins=bins, color=blue, alpha=0.55, label="Futu fees")
    ax.hist(r10, bins=bins, color=orange, alpha=0.45, label="Futu + 10bp spread")
    ax.set_title("Daily holding-period returns")
    ax.set_xlabel("% per interval")
    ax.set_ylabel("count")
    ax.legend(fontsize=8.5, frameon=False)

    ax = axes[1, 1]
    ax.plot(eq0["date"], eq0["cum_fees_hkd"], color=blue, lw=1.8, label="Cumulative Futu fees")
    ax.plot(eq10["date"], eq10["cum_fees_hkd"], color=orange, lw=1.3, ls="--",
            label="Cumulative Futu + 10bp spread")
    ax.set_title("Execution cost & turnover")
    ax.set_ylabel("Cumulative cost (HKD)")
    ax.yaxis.set_major_formatter(FuncFormatter(lambda x, _: f"{x/1000:,.0f}k"))
    monthly = eq0.assign(m=eq0["date"].dt.to_period("M")).groupby("m")["switched"].sum()
    ax2 = ax.twinx()
    ax2.bar(monthly.index.to_timestamp(), monthly.values, width=18, color=teal,
            alpha=0.30, label="Switches/month")
    ax2.set_ylabel("Switches / month")
    ax2.grid(False)
    ax.legend(loc="upper left", fontsize=8.0, frameon=False)
    ax.text(0.98, 0.03, f"Futu fees: HK${m0['fees_hkd']:,.0f} · sides {m0['trades']}\n"
            f"Futu+10bp: HK${m10['fees_hkd']:,.0f} · sides {m10['trades']}",
            transform=ax.transAxes, ha="right", va="bottom", fontsize=8.2, color="#374151")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))

    fig.suptitle(f"S&P 500 Reg model (log10 open-to-open return) — Futu-fee-aware backtest, "
                 f"HK${CAPITAL_HKD:,.0f}  (EXPLORATORY, survivor-bounded universe)",
                 fontsize=12.5, fontweight="bold")
    fig.text(0.01, -0.01, "Signal at close t, execute at open t+1, hold to open t+2. Remaining bias: "
             "unrecovered delisted members; ticker reuse possible; opening-auction impact approximated by spread stress; "
             "PDT/execution not modeled. Not a confirmatory result.", fontsize=7.6, color="#6b7280")
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=220, bbox_inches="tight")
    plt.close(fig)


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    if os.environ.get("FUTU_REUSE_PRED") == "1" and MODEL_FEATURES_FILE.exists():
        preds = pd.read_parquet(MODEL_FEATURES_FILE)
        print(f"reusing predictions: {preds.shape}")
    else:
        preds = train_predict()
    raw, adj = price_tables()
    eq0, m0 = run_engine(preds, raw, adj, spread_bps=0)
    eq10, m10 = run_engine(preds, raw, adj, spread_bps=10)
    met0, met10 = metrics(eq0), metrics(eq10)
    results = {"capital_hkd": CAPITAL_HKD, "fx": HKD_USD, "model": "Reg C1 log10(1+fwd)",
               "futu_fees_only": {**met0, **m0}, "futu_plus_10bp_spread": {**met10, **m10}}
    save_json(OUTDIR / f"futu_hk{TAG}_reg_results.json", results)
    png = OUTDIR / f"futu_hk{TAG}_reg.png"
    plot(eq0, eq10, {**met0, **m0}, {**met10, **m10}, png)
    eq0.to_parquet(OUTDIR / f"futu_hk{TAG}_reg_equity.parquet", index=False)
    print(json.dumps(results, indent=2, default=str))
    print("png:", png)


if __name__ == "__main__":
    main()
