"""EXPLORATORY: adaptive Kalman mu/sigma^2 on S&P 500 PIT + non-overlapping Nasdaq-100 names.

S&P side is PIT. Nasdaq-100 side is current-membership only (eligible after 260 trading days),
so this is a look-ahead/survivorship upper bound, not a PIT result. Weekly open-to-open top-1 and
top-5, same costs as the S&P mu/sigma^2 study. Compares against the S&P-only baseline.

The `*_cash` variants add the deployed rule: when no stock has a positive predicted weekly
return, hold 100% cash for the week (0% cash return; trading costs still apply).
"""
import json
import math

import numpy as np
import pandas as pd

from analysis import config
from analysis.io import save_json
from analysis.sp500_price_features import MODEL_FEATURES
from analysis.adaptive_kalman import KFState, update_week

OUTDIR = config.RESULTS.parent / "2026-11-30-sp500-ndx-union-exploratory"
PRICES = config.DERIVED / "sp500_ndx_union_prices.parquet"
FEATURES = config.DERIVED / "sp500_price_features_ndx_union.parquet"
UNIVERSE = config.DERIVED / "sp500_ndx_union_universe.parquet"
CAPITAL_HKD = 1_000_000.0
HKD_USD = 7.8
HOLD_START = pd.Timestamp("2025-11-01")
HOLD_END = pd.Timestamp("2026-11-27")
RECORD_START = pd.Timestamp("2015-01-01")
SPREAD_BPS = 5.0
SEC_RATE = 0.0000206
COST = SPREAD_BPS / 1e4 + SEC_RATE + 0.00002
EXTRAS = {"ALAB", "ALNY", "ARM", "ASML", "CCEP", "CRWV", "FER", "MELI", "MSTR",
          "NBIS", "PDD", "RKLB", "SHOP", "SPCX", "TRI"}


def weekly_panel():
    p = pd.read_parquet(PRICES, columns=["date", "ticker", "open", "close", "adj_close"])
    p = p[(p["open"] > 0) & (p["close"] > 0) & p["adj_close"].notna()]
    p["adj_open"] = p["open"] * p["adj_close"] / p["close"]
    p = p[(p["date"] >= pd.Timestamp("1994-06-01")) & (p["date"] <= HOLD_END)]
    adj = p.pivot(index="date", columns="ticker", values="adj_open").sort_index()
    dates = pd.DatetimeIndex(adj.index)

    dser = pd.Series(dates, index=dates)
    iso = dser.index.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    signal = pd.DatetimeIndex(dser.groupby(key).max().sort_values().values)
    pos = {d: i for i, d in enumerate(dates)}
    valid = [d for d in signal if pos[d] + 6 < len(dates) and d <= HOLD_END]
    i1 = [pos[d] + 1 for d in valid]
    i6 = [pos[d] + 6 for d in valid]
    fut = adj.iloc[i6].to_numpy() / adj.iloc[i1].to_numpy() - 1
    lab = pd.DataFrame(fut, index=pd.DatetimeIndex(valid), columns=adj.columns)
    lab = lab.stack(dropna=True).rename("fwd_ret").reset_index()
    lab.columns = ["date", "ticker", "fwd_ret"]

    uni = pd.read_parquet(UNIVERSE)
    uni = uni[uni["in_universe"]][["date", "ticker"]]
    lab = lab.merge(uni, on=["date", "ticker"], how="inner")
    return lab, adj, dates


def predictions(df):
    state = KFState.initial(len(MODEL_FEATURES))
    rows = []
    for s in sorted(df["date"].unique()):
        day = df[df["date"] == s]
        if len(day) < 50:
            continue
        X = np.column_stack([np.ones(len(day)), day[MODEL_FEATURES].fillna(0.5).to_numpy(float)])
        y = day["fwd_ret"].to_numpy(float)
        mask = np.isfinite(y)
        X, y = X[mask], y[mask]
        if len(y) < 50:
            continue
        lo, hi = np.quantile(y, [0.01, 0.99])
        yw = np.clip(y, lo, hi)
        mu = X @ state.beta
        Pt = state.P + state.q * np.eye(state.P.shape[0])
        var = np.maximum(np.einsum("ij,jk,ik->i", X, Pt, X) + state.r, 1e-8)
        rows.append(pd.DataFrame({"date": pd.Timestamp(s),
                                  "ticker": day["ticker"].to_numpy()[mask],
                                  "mu": mu, "var": var}))
        state, _ = update_week(state, X, yw)
    out = pd.concat(rows, ignore_index=True)
    out["score"] = out["mu"] / out["var"]
    return out


def backtest(preds, adj, dates, k, cost=COST, cash_if_nonpositive=False):
    """Weekly top-k backtest; optionally hold 100% cash when nothing is positive.

    With ``cash_if_nonpositive``, the model checks the best-ranked name's
    predicted weekly return (mu).  Ranking is by mu / sigma^2, so a positive
    mu anywhere implies a positive top score; a non-positive top mu therefore
    means no stock in the cross-section has a positive predicted return.
    Cash earns 0% for the week.  Liquidating an existing book into cash and
    re-entering afterwards still pays the one-way cost on the traded fraction.
    """
    pos = {d: i for i, d in enumerate(dates)}
    eq = CAPITAL_HKD / HKD_USD
    prev = set()
    rows = []
    for s, g in preds.groupby("date"):
        s = pd.Timestamp(s)
        i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        ranked = g.sort_values("score", ascending=False)
        best_mu = float(ranked.iloc[0]["mu"])
        picks = []
        for tk in ranked["ticker"]:
            if tk in adj.columns and pd.notna(adj.loc[t1, tk]) and pd.notna(adj.loc[t2, tk]) \
                    and adj.loc[t1, tk] > 0:
                picks.append(tk)
                if len(picks) == k:
                    break
        if not picks:
            continue
        if cash_if_nonpositive and best_mu <= 0:
            turnover = 1.0 if prev else 0.0
            net = -turnover * cost
            eq *= (1 + net)
            rows.append({"date": t2, "equity_hkd": eq * HKD_USD, "ret": net,
                         "turnover": turnover, "n_held": 0, "picks": "",
                         "extra": False, "cash": True})
            prev = set()
            continue
        ret = float(np.mean([adj.loc[t2, tk] / adj.loc[t1, tk] - 1 for tk in picks]))
        cur = set(picks)
        turnover = len(cur - prev) / len(picks)
        net = ret - turnover * cost
        eq *= (1 + net)
        rows.append({"date": t2, "equity_hkd": eq * HKD_USD, "ret": net,
                     "turnover": turnover, "n_held": len(picks),
                     "picks": "|".join(picks), "extra": any(tk in EXTRAS for tk in picks),
                     "cash": False})
        prev = cur
    return pd.DataFrame(rows).drop_duplicates("date").sort_values("date")


def benchmark(preds, adj, dates):
    pos = {d: i for i, d in enumerate(dates)}
    uni = pd.read_parquet(UNIVERSE)
    uni = uni[uni["in_universe"]]
    memo = {d: set(g["ticker"]) for d, g in uni.groupby("date")}
    eq = 1.0
    rows = []
    for s in sorted(preds["date"].unique()):
        s = pd.Timestamp(s)
        i = pos.get(s)
        if i is None or i + 6 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 6]
        rets = [adj.loc[t2, tk] / adj.loc[t1, tk] - 1 for tk in memo.get(s, set())
                if tk in adj.columns and pd.notna(adj.loc[t1, tk]) and pd.notna(adj.loc[t2, tk])
                and adj.loc[t1, tk] > 0]
        if rets:
            eq *= (1 + float(np.mean(rets)))
            rows.append({"date": t2, "benchmark_hkd": eq * CAPITAL_HKD})
    return pd.DataFrame(rows).drop_duplicates("date").sort_values("date")


def metrics(df, bench, label, start):
    d = df[df["date"] >= pd.Timestamp(start)].copy()
    b = bench[bench["date"] >= pd.Timestamp(start)].copy()
    if len(d) < 2 or len(b) < 2:
        return {"label": label, "weeks": int(len(d))}
    d["equity_hkd"] *= CAPITAL_HKD / d["equity_hkd"].iloc[0]
    b["benchmark_hkd"] *= CAPITAL_HKD / b["benchmark_hkd"].iloc[0]
    r = d["ret"]
    n = len(r)
    A = 52
    br = b["benchmark_hkd"].pct_change().dropna()
    return {
        "label": label, "weeks": int(n),
        "final_hkd": float(d["equity_hkd"].iloc[-1]),
        "cagr": float((d["equity_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / n) - 1),
        "sharpe": float(r.mean() / r.std(ddof=1) * math.sqrt(A)),
        "max_dd": float((d["equity_hkd"] / d["equity_hkd"].cummax() - 1).min()),
        "avg_turnover": float(d["turnover"].mean()),
        "cash_weeks": int(d["cash"].sum()),
        "invested_weeks": int((~d["cash"]).sum()),
        "extra_pick_weeks": int(d["extra"].sum()),
        "extra_pick_ret": float(d.loc[d["extra"], "ret"].mean()) if d["extra"].any() else None,
        "benchmark_cagr": float((b["benchmark_hkd"].iloc[-1] / CAPITAL_HKD) ** (A / len(b)) - 1),
        "benchmark_sharpe": float(br.mean() / br.std(ddof=1) * math.sqrt(A)),
    }


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    lab, adj, dates = weekly_panel()
    feats = pd.read_parquet(FEATURES)
    feats = feats[feats["date"].isin(set(lab["date"].unique()))]
    f = feats.merge(lab, on=["date", "ticker"], how="inner").sort_values(["date", "ticker"])
    print(f"union panel: {f.shape}, dates {f.date.min().date()}->{f.date.max().date()}, "
          f"names/week median {int(f.groupby('date').size().median())}", flush=True)

    preds = predictions(f)
    preds.to_parquet(OUTDIR / "ndx_union_predictions.parquet", index=False)
    bench = benchmark(preds, adj, dates)

    res = {"model": "adaptive Kalman mu/sigma^2",
           "universe": "S&P 500 PIT + current non-overlapping Nasdaq-100 names (upper bound)",
           "note": "Nasdaq-100 side is current-membership only; exploratory",
           "cash_rule": "hold 100% cash for the week when no stock has a positive "
                        "predicted return (mu <= 0); cash earns 0%; costs charged "
                        "when liquidating and re-entering"}
    for k in [1, 5]:
        for cash_rule in (False, True):
            eq = backtest(preds, adj, dates, k, cash_if_nonpositive=cash_rule)
            key = f"k={k}" if not cash_rule else f"k={k}_cash"
            res[key] = {"full": metrics(eq, bench, f"top-{k} full", RECORD_START),
                        "holdout": metrics(eq, bench, f"top-{k} holdout", HOLD_START)}
            f_, h_ = res[key]["full"], res[key]["holdout"]
            print(f"{key} full SR {f_['sharpe']:.3f} CAGR {f_['cagr']:.3f} "
                  f"MDD {f_['max_dd']:.3f} cash_weeks {f_['cash_weeks']} | "
                  f"hold SR {h_['sharpe']:.3f} CAGR {h_['cagr']:.3f}", flush=True)
    save_json(OUTDIR / "ndx_union_kalman_results.json", res)
    print(json.dumps(res, indent=2, default=str))


if __name__ == "__main__":
    main()
