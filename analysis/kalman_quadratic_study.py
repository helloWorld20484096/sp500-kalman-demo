"""EXPLORATORY compact quadratic feature expansion for the Kalman model.

Adds centered squares and pairwise products of 5 features (5 + 10 = 15 terms) to the 38 base
features. Ranks by mu/sigma^2, weekly top-1, Alpaca costs; compares 2015-2026 and holdout.
Survivor-bounded; exploratory only.
"""
import json
import math

import numpy as np
import pandas as pd

from analysis import config
from analysis.io import save_json
from analysis.sp500_price_features import MODEL_FEATURES
from analysis.adaptive_kalman import KFState, update_week
from analysis.futu_weekly_kalman_backtest import panel
from analysis.futu_weekly_reg_backtest import CAPITAL_HKD, HKD_USD, HOLD_START, OUTDIR
from analysis.alpaca_backtest import SEC_RATE
from analysis.kalman_long_short_study import benchmark

QUAD_BASE = ["mom_63", "mom_252", "vol_60", "beta_252", "dist_high_252"]
SPREAD_BPS = 5.0
VAR_FLOOR = 1e-8
RECORD_START = pd.Timestamp("2015-01-01")


def add_quadratic(f):
    f = f.copy()
    qcols = []
    z = {c: f[c].fillna(0.5) - 0.5 for c in QUAD_BASE}
    for c in QUAD_BASE:
        name = f"{c}_sq"
        f[name] = z[c] ** 2
        qcols.append(name)
    for i, a in enumerate(QUAD_BASE):
        for b in QUAD_BASE[i + 1:]:
            name = f"{a}_x_{b}"
            f[name] = z[a] * z[b]
            qcols.append(name)
    return f, qcols


def predictions_with_uncertainty(df, feature_cols):
    state = KFState.initial(len(feature_cols))
    rows = []
    for s in sorted(df["date"].unique()):
        day = df[df["date"] == s]
        if len(day) < 50:
            continue
        X = np.column_stack([np.ones(len(day)), day[feature_cols].fillna(0.5).to_numpy(float)])
        y = day["fwd_ret"].to_numpy(float)
        mask = np.isfinite(y); X, y = X[mask], y[mask]
        lo, hi = np.quantile(y, [0.01, 0.99]); yw = np.clip(y, lo, hi)
        mu = X @ state.beta
        Pt = state.P + state.q * np.eye(state.P.shape[0])
        var = np.maximum(np.einsum("ij,jk,ik->i", X, Pt, X) + state.r, VAR_FLOOR)
        if pd.Timestamp(s) >= RECORD_START:
            rows.append(pd.DataFrame({"date": pd.Timestamp(s),
                                      "ticker": day["ticker"].to_numpy()[mask],
                                      "mu": mu, "var": var}))
        state, _ = update_week(state, X, yw)
    out = pd.concat(rows, ignore_index=True)
    out["score"] = out["mu"] / out["var"]
    return out


def pick(day, raw, adj, t1, t2):
    for _, r in day.sort_values("score", ascending=False).iterrows():
        tk = r["ticker"]
        if tk in raw.columns and pd.notna(raw.loc[t1, tk]) and pd.notna(adj.loc[t1, tk]) \
                and pd.notna(adj.loc[t2, tk]):
            return r
    return None


def backtest(preds, raw, adj, dates):
    pos = {d: i for i, d in enumerate(dates)}
    eq = CAPITAL_HKD / HKD_USD; cur = None; rows = []
    for s, g in preds.groupby("date"):
        s = pd.Timestamp(s); i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        r = pick(g, raw, adj, t1, t2)
        if r is None:
            continue
        ret = float(adj.loc[t2, r["ticker"]] / adj.loc[t1, r["ticker"]] - 1)
        switched = (cur != r["ticker"])
        cost = (SPREAD_BPS / 1e4 + SEC_RATE + 0.00002) if switched else 0.0
        net = ret - cost
        eq *= (1 + net); cur = r["ticker"]
        rows.append({"date": t2, "equity_hkd": eq * HKD_USD, "ret": net,
                     "cost_hkd": cost * eq * HKD_USD})
    return pd.DataFrame(rows).drop_duplicates("date").sort_values("date")


def metrics(df, bench, start):
    d = df[df["date"] >= pd.Timestamp(start)].copy()
    b = bench[bench["date"] >= pd.Timestamp(start)].copy()
    d["equity_hkd"] *= CAPITAL_HKD / d["equity_hkd"].iloc[0]
    b["benchmark_hkd"] *= CAPITAL_HKD / b["benchmark_hkd"].iloc[0]
    r = d["ret"]; n = len(r); A = 52
    br = b["benchmark_hkd"].pct_change().dropna()
    return {"weeks": int(n), "final_hkd": float(d["equity_hkd"].iloc[-1]),
            "cagr": float((d["equity_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / n) - 1),
            "sharpe": float(r.mean() / r.std(ddof=1) * math.sqrt(A)),
            "max_dd": float((d["equity_hkd"] / d["equity_hkd"].cummax() - 1).min()),
            "cost_hkd": float(d["cost_hkd"].sum()),
            "benchmark_cagr": float((b["benchmark_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / len(b)) - 1),
            "benchmark_sharpe": float(br.mean() / br.std(ddof=1) * math.sqrt(A))}


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    f, raw, adj, dates, _ = panel()
    f, qcols = add_quadratic(f)
    cols = MODEL_FEATURES + qcols
    print(f"features: base {len(MODEL_FEATURES)} + quadratic {len(qcols)} = {len(cols)}")
    preds = predictions_with_uncertainty(f, cols)
    preds.to_parquet(OUTDIR / "kalman_quadratic_predictions.parquet", index=False)
    bench = benchmark(raw, adj, dates, preds)
    eq = backtest(preds, raw, adj, dates)
    res = {"model": "Kalman + 15 quadratic terms, rank by mu/sigma^2", "n_features": len(cols),
           "full": metrics(eq, bench, RECORD_START), "holdout": metrics(eq, bench, HOLD_START),
           "note": "survivor-bounded; exploratory"}
    save_json(OUTDIR / "kalman_quadratic_results.json", res)
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
