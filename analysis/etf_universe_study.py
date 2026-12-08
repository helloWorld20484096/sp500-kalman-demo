"""Pooled stocks + ETFs weekly top-1 study with top-k/cost diagnostics."""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from analysis import config
from analysis.adaptive_kalman import KFState, update_week
from analysis.daily_vs_weekly_kalman_study import (
    COSTS,
    PRIMARY,
    RECORD_START,
    arm_metrics,
    bootstrap,
    build_cross_sections as build_stock_cross,
    load_inputs as load_prior_inputs,
    replay_weekly,
    score_state,
    weekly_daily_returns,
)
from analysis.etf_universe_data import RAW, TICKERS
from analysis.sp500_price_features import MODEL_FEATURES, SECTORS

OUT = config.REPO / "data" / "results" / "2026-12-08-etf-universe"
PRIOR = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
ETF_WEEKLY = config.DERIVED / "etf_universe" / "etf_weekly.parquet"
Q0, R0, P0 = 1e-6, 0.0025, 10.0
END = pd.Timestamp("2026-11-27")
HOLD_START = pd.Timestamp("2025-11-01")
SEED = 20261208
PRICE_COLS = MODEL_FEATURES[:30]
SECTOR_COLS = MODEL_FEATURES[30:]
CLASS_COLS = ["class_bond", "class_commodity", "class_real_estate", "class_currency"]
FCOLS = PRICE_COLS + SECTOR_COLS + CLASS_COLS
ETF_SET = set(TICKERS)
CLASS_COST_BPS = {"equity": 5.4, "bond": 10.0, "commodity": 12.0,
                  "real_estate": 8.0, "currency": 15.0}


def load_panel():
    stock = pd.read_parquet(PRIOR / "weekly_panel.parquet")
    for c in CLASS_COLS:
        stock[c] = 0.0
    stock = stock[~stock["ticker"].isin(ETF_SET)]
    stock = stock[["date", "ticker"] + FCOLS + ["fwd5"]]
    etf = pd.read_parquet(ETF_WEEKLY)
    etf = etf[["date", "ticker"] + FCOLS + ["fwd5"]]
    return pd.concat([stock, etf], ignore_index=True)


def combined_adj_open():
    stock = pd.read_parquet(PRIOR / "adj_open.parquet")
    raw = pd.read_parquet(RAW)
    raw["adj_open"] = raw["open"] * raw["adj_close"] / raw["close"]
    etf = raw.pivot(index="date", columns="ticker", values="adj_open").sort_index()
    etf = etf.reindex(stock.index).ffill(limit=5)
    comb = pd.concat([stock, etf], axis=1)
    return comb.loc[:, ~comb.columns.duplicated()]


def build_cross(panel):
    out = {}
    for date, g in panel.groupby("date", sort=True):
        g = g[np.isfinite(g["fwd5"])]
        if len(g) < 50:
            continue
        p = g[PRICE_COLS].fillna(0.5).to_numpy(float)
        s = g[SECTOR_COLS].fillna(0.0).to_numpy(float)
        c = g[CLASS_COLS].fillna(0.0).to_numpy(float)
        X = np.column_stack([np.ones(len(g)), p, s, c])
        out[pd.Timestamp(date)] = (g["ticker"].to_numpy(), X,
                                   g["fwd5"].to_numpy(float))
    return out


def replay(by, signal_dates, dates, pos):
    d = len(FCOLS) + 1
    state = KFState(beta=np.zeros(d), P=np.eye(d) * P0, q=Q0, r=R0)
    records = []
    frames = []
    next_label = 0
    applied_signal = pd.NaT
    applied_exit = pd.NaT
    for k, s in enumerate(signal_dates):
        entry_date = dates[pos[s] + 1]
        while next_label < k:
            s0 = signal_dates[next_label]
            exit_i = pos[s0] + 6
            if exit_i >= len(dates):
                break
            exit_date = dates[exit_i]
            if exit_date > entry_date:
                break
            item = by.get(s0)
            if item is not None and len(item[2]) >= 50:
                X, y = item[1], item[2]
                lo, hi = np.quantile(y, [0.01, 0.99])
                state, _ = update_week(state, X, np.clip(y, lo, hi))
            applied_signal = s0
            applied_exit = exit_date
            next_label += 1
        if s < RECORD_START:
            continue
        item = by.get(s)
        if item is None:
            continue
        tickers, X, y = item
        mu, var, score = score_state(state, X)
        valid = np.isfinite(score) & np.isfinite(y)
        if not valid.any():
            continue
        j = int(np.argmax(np.where(valid, score, -np.inf)))
        records.append({
            "signal_date": s, "ticker": tickers[j],
            "score": float(score[j]), "mu": float(mu[j]),
            "var": float(var[j]), "fwd": float(y[j]),
            "entry_date": entry_date, "exit_date": dates[pos[s] + 6],
            "score_time": entry_date,
            "last_label_date": applied_signal,
            "last_label_exit_date": applied_exit,
        })
        frames.append(pd.DataFrame({
            "date": s, "ticker": tickers[valid], "score": score[valid],
            "var": var[valid]}))
    return pd.DataFrame(records), pd.concat(frames, ignore_index=True)


def topk_metrics(frames, by, k, cost_bps=5.4):
    df = frames.copy()
    df["rank"] = df.groupby("date")["score"].rank(ascending=False,
                                                   method="first")
    top = df[df["rank"] <= k]
    prev = set()
    rets = []
    turns = []
    for date, g in top.groupby("date"):
        names = set(g["ticker"])
        if len(names) < k:
            continue
        item = by.get(date)
        if item is None:
            continue
        tickers, _, y = item
        fwd = dict(zip(tickers, y))
        gross = float(np.mean([fwd[t] for t in names if t in fwd]))
        turnover = len(names - prev) / k
        rets.append(gross - turnover * cost_bps / 1e4)
        turns.append(turnover)
        prev = names
    r = np.array(rets)
    if len(r) < 10:
        return {"n": int(len(r))}
    eq = np.cumprod(1 + r)
    return {
        "n": int(len(r)),
        "cagr": float(eq[-1] ** (52.0 / len(r)) - 1),
        "sharpe": float(r.mean() / r.std(ddof=1) * np.sqrt(52)),
        "max_dd": float((eq / np.maximum.accumulate(eq) - 1).min()),
        "avg_turnover": float(np.mean(turns)),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--primary", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    panel = load_panel()
    by = build_cross(panel)
    adj = combined_adj_open()
    _, weekly, _, _, dates, signal_dates = load_prior_inputs()
    pos = {d: i for i, d in enumerate(dates)}
    bench = pd.read_parquet(PRIOR / "weekly_returns.parquet")
    recs, frames = replay(by, signal_dates, dates, pos)
    recs.to_parquet(OUT / "predictions.parquet", index=False)
    frames.to_parquet(OUT / "scores.parquet", index=False)
    recs_dict = recs.to_dict("records")
    sw_ret, _ = weekly_daily_returns(recs_dict, adj, dates, pos)
    out = {}
    for tag, start, end in [("full", pd.Timestamp("2015-01-01"), END),
                            ("holdout", HOLD_START, END)]:
        sw = sw_ret[(sw_ret["date"] >= start) & (sw_ret["date"] <= end)]
        wk = bench[(bench["date"] >= start) & (bench["date"] <= end)]
        common = sorted(set(sw["date"]) & set(wk["date"]))
        out[tag] = {"switching": arm_metrics(sw, common),
                    "weekly": arm_metrics(wk, common), "n_days": len(common)}
        if tag == "full":
            a = sw.pivot(index="date", columns="cost_index",
                         values="net_log_ret").sort_index()
            b = wk.pivot(index="date", columns="cost_index",
                         values="net_log_ret").sort_index()
            ci = a.index.intersection(b.index).sort_values()
            out["bootstrap"] = bootstrap(a.loc[ci].to_numpy(float),
                                         b.loc[ci].to_numpy(float),
                                         COSTS, seed=SEED)
    # diagnostics
    etf_share = float(recs["ticker"].isin(ETF_SET).mean())
    # class cost on the top-1
    cls_cost = recs["ticker"].map(TICKERS).fillna("equity").map(CLASS_COST_BPS)
    prev = None
    per_etf = []
    for r, c in zip(recs_dict, cls_cost):
        turn = 0.0 if r["ticker"] == prev else (1.0 if prev is None else 2.0)
        per_etf.append(r["fwd"] - turn * c / 1e4)
        prev = r["ticker"]
    per_etf = pd.DataFrame({"date": recs["exit_date"], "net": per_etf})
    per_etf = per_etf[(per_etf["date"] >= pd.Timestamp("2015-01-01"))]
    eqp = np.cumprod(1 + per_etf["net"])
    out["per_etf_cost"] = {
        "cagr": float(eqp.iloc[-1] ** (52.0 / len(per_etf)) - 1)}
    # stock-only top-k benchmark
    stock_by = build_stock_cross(pd.read_parquet(PRIOR / "weekly_panel.parquet"),
                                 "fwd5")
    _, stock_frames = replay_weekly(stock_by, signal_dates, dates, pos)
    out["topk"] = {}
    for k in (3, 5, 10):
        out["topk"][f"pooled_{k}"] = topk_metrics(frames, by, k)
        out["topk"][f"stock_{k}"] = topk_metrics(stock_frames, stock_by, k)
    # vol-normalized sensitivity
    recs["score_vol"] = recs["mu"] / np.sqrt(recs["var"])
    out["etf_share"] = etf_share
    cnt = panel[panel["ticker"].isin(ETF_SET)].groupby("date")["ticker"].nunique()
    out["common_sample_start"] = str(cnt[cnt == 25].index.min().date())
    checks = {
        "full_cagr": bool(out["full"]["switching"]["5.4"]["cagr"]
                          > out["full"]["weekly"]["5.4"]["cagr"]),
        "holdout_cagr": bool(out["holdout"]["switching"]["5.4"]["cagr"]
                             > out["holdout"]["weekly"]["5.4"]["cagr"]),
        "ci_lower_positive": bool(
            out["bootstrap"]["ci_lower"][PRIMARY] > 0),
    }
    out["checks"] = checks
    out["adoptable"] = bool(all(checks.values()))
    with open(OUT / "metrics.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print(json.dumps(checks, indent=2))
    print("adoptable:", out["adoptable"])
    print("etf_share", etf_share, "common start", out["common_sample_start"])
    print("full switching 5.4:", out["full"]["switching"]["5.4"])
    print("full weekly 5.4:", out["full"]["weekly"]["5.4"])
    print("holdout switching 5.4:", out["holdout"]["switching"]["5.4"])
    print("holdout weekly 5.4:", out["holdout"]["weekly"]["5.4"])
    print("topk:", json.dumps(out["topk"], indent=2))
    print("bootstrap:", out["bootstrap"]["point_delta_cagr"][PRIMARY],
          out["bootstrap"]["ci_lower"][PRIMARY],
          out["bootstrap"]["ci_upper"][PRIMARY])


if __name__ == "__main__":
    main()
