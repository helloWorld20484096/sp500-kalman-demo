"""EKF-trained 40->8->1 network for the weekly top-1 (real-data replay)."""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd
from scipy import stats

from analysis import config
from analysis.daily_vs_weekly_kalman_study import (
    COSTS,
    PRIMARY,
    RECORD_START,
    arm_metrics,
    bootstrap,
    build_cross_sections,
    load_inputs,
    replay_weekly,
    weekly_daily_returns,
)
from analysis.ekf_network_core import SEED, ekf_step, initial_state, predict

OUT = config.REPO / "data" / "results" / "2026-12-08-ekf-network"
PRIOR = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
END = pd.Timestamp("2026-11-27")
HOLD_START = pd.Timestamp("2025-11-01")


def replay(weekly, signal_dates, dates, pos, seed=SEED, linear=False):
    by = build_cross_sections(weekly, "fwd5")
    theta, Pmat, q, r = initial_state(linear=linear, seed=seed)
    recs = []
    frames = []
    qhist = []
    nis = []
    innov_mean = []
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
                X = item[1][:, 1:]
                y = item[2]
                lo, hi = np.quantile(y, [0.01, 0.99])
                out = ekf_step(theta, Pmat, q, r, X, np.clip(y, lo, hi),
                               linear=linear)
                theta, Pmat, q, r = (out["theta"], out["P"], out["q"],
                                     out["r"])
                qhist.append((s0, q, r))
                e = out["innov"]
                nis.append(float(e @ np.linalg.solve(out["S"], e) / len(e)))
                innov_mean.append(float(np.mean(e)))
            applied_signal = s0
            applied_exit = exit_date
            next_label += 1
        if s < RECORD_START:
            continue
        item = by.get(s)
        if item is None:
            continue
        tickers, X41, y = item
        X = X41[:, 1:]
        yhat, var, score, J, Pt = predict(theta, Pmat, q, r, X,
                                          linear=linear)
        valid = np.isfinite(score) & np.isfinite(y)
        if not valid.any():
            continue
        j = int(np.argmax(np.where(valid, score, -np.inf)))
        recs.append({
            "signal_date": s, "ticker": tickers[j],
            "score": float(score[j]), "mu": float(yhat[j]),
            "var": float(var[j]), "fwd": float(y[j]),
            "entry_date": entry_date, "exit_date": dates[pos[s] + 6],
            "score_time": entry_date, "last_label_date": applied_signal,
            "last_label_exit_date": applied_exit,
        })
        frames.append(pd.DataFrame({"date": s, "ticker": tickers[valid],
                                    "score": score[valid]}))
    diag = {
        "n_updates": len(qhist),
        "q_first": float(qhist[0][1]) if qhist else None,
        "q_last": float(qhist[-1][1]) if qhist else None,
        "r_first": float(qhist[0][2]) if qhist else None,
        "r_last": float(qhist[-1][2]) if qhist else None,
        "nis_mean": float(np.mean(nis)) if nis else None,
        "innov_mean_autocorr": (
            float(np.corrcoef(innov_mean[:-1], innov_mean[1:])[0, 1])
            if len(innov_mean) > 2 else None),
    }
    return pd.DataFrame(recs), pd.concat(frames, ignore_index=True), diag


def rank_ic(frames, by):
    vals = []
    for date, g in frames.groupby("date"):
        item = by.get(date)
        if item is None:
            continue
        fwd = dict(zip(item[0], item[2]))
        f = g["ticker"].map(fwd)
        v = np.isfinite(f) & np.isfinite(g["score"])
        if v.sum() < 20:
            continue
        vals.append(stats.spearmanr(g.loc[v, "score"], f[v]).statistic)
    return float(np.nanmean(vals)) if vals else None


def topk(frames, by, k, cost_bps=5.4):
    df = frames.copy()
    df["rank"] = df.groupby("date")["score"].rank(ascending=False,
                                                   method="first")
    top = df[df["rank"] <= k]
    prev = set()
    rets, turns = [], []
    for date, g in top.groupby("date"):
        names = set(g["ticker"])
        if len(names) < k:
            continue
        item = by.get(date)
        if item is None:
            continue
        fwd = dict(zip(item[0], item[2]))
        gross = float(np.mean([fwd[t] for t in names if t in fwd]))
        turnover = len(names - prev) / k
        rets.append(gross - turnover * cost_bps / 1e4)
        turns.append(turnover)
        prev = names
    r = np.array(rets)
    if len(r) < 10:
        return {"n": int(len(r))}
    eq = np.cumprod(1 + r)
    return {"n": int(len(r)),
            "cagr": float(eq[-1] ** (52.0 / len(r)) - 1),
            "sharpe": float(r.mean() / r.std(ddof=1) * np.sqrt(52)),
            "max_dd": float((eq / np.maximum.accumulate(eq) - 1).min()),
            "avg_turnover": float(np.mean(turns))}


def metrics_for(recs, frames, by, bench, dates, pos, adj_open, with_boot):
    sw_ret, _ = weekly_daily_returns(recs.to_dict("records"), adj_open,
                                     dates, pos)
    out = {}
    for tag, start, end in [("full", pd.Timestamp("2015-01-01"), END),
                            ("holdout", HOLD_START, END)]:
        sw = sw_ret[(sw_ret["date"] >= start) & (sw_ret["date"] <= end)]
        wk = bench[(bench["date"] >= start) & (bench["date"] <= end)]
        common = sorted(set(sw["date"]) & set(wk["date"]))
        out[tag] = {"switching": arm_metrics(sw, common),
                    "weekly": arm_metrics(wk, common), "n_days": len(common)}
        if tag == "full" and with_boot:
            a = sw.pivot(index="date", columns="cost_index",
                         values="net_log_ret").sort_index()
            b = wk.pivot(index="date", columns="cost_index",
                         values="net_log_ret").sort_index()
            ci = a.index.intersection(b.index).sort_values()
            out["bootstrap"] = bootstrap(a.loc[ci].to_numpy(float),
                                         b.loc[ci].to_numpy(float),
                                         COSTS, seed=SEED)
    out["rank_ic"] = rank_ic(frames, by)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--linear", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    daily, weekly, adj_open, adj_close, dates, signal_dates = load_inputs()
    pos = {d: i for i, d in enumerate(dates)}
    bench = pd.read_parquet(PRIOR / "weekly_returns.parquet")
    recs, frames, diag = replay(weekly, signal_dates, dates, pos,
                                linear=args.linear)
    label = "linear" if args.linear else "nn8"
    recs.to_parquet(OUT / f"predictions_{label}.parquet", index=False)
    frames.to_parquet(OUT / f"scores_{label}.parquet", index=False)
    by = build_cross_sections(weekly, "fwd5")
    res = metrics_for(recs, frames, by, bench, dates, pos, adj_open, True)
    res["diagnostics"] = diag
    res["label"] = label
    checks = {
        "full_cagr": bool(res["full"]["switching"]["5.4"]["cagr"]
                          > res["full"]["weekly"]["5.4"]["cagr"]),
        "holdout_cagr": bool(res["holdout"]["switching"]["5.4"]["cagr"]
                             > res["holdout"]["weekly"]["5.4"]["cagr"]),
        "ci_lower_positive": bool(
            res["bootstrap"]["ci_lower"][PRIMARY] > 0),
    }
    res["checks"] = checks
    res["adoptable"] = bool(all(checks.values()))
    with open(OUT / f"metrics_{label}.json", "w") as f:
        json.dump(res, f, indent=2, default=str)
    print(json.dumps(checks, indent=2))
    print("adoptable:", res["adoptable"], "rank_ic", res["rank_ic"])
    print("full switching 5.4:", res["full"]["switching"]["5.4"])
    print("full weekly 5.4:", res["full"]["weekly"]["5.4"])
    print("holdout switching 5.4:", res["holdout"]["switching"]["5.4"])
    print("holdout weekly 5.4:", res["holdout"]["weekly"]["5.4"])
    print("diag:", diag)
    print("bootstrap:", res["bootstrap"]["point_delta_cagr"][PRIMARY],
          res["bootstrap"]["ci_lower"][PRIMARY],
          res["bootstrap"]["ci_upper"][PRIMARY])


if __name__ == "__main__":
    main()
