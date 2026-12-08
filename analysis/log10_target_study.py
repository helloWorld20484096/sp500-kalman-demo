"""Log10-target weekly top-1 study: replay, metrics, sensitivities."""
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
    score_state,
    weekly_daily_returns,
)
from analysis.log10_target_data import load_log_inputs
from analysis.sp500_price_features import MODEL_FEATURES

OUT = config.REPO / "data" / "results" / "2026-12-08-log10-target"
PRIOR = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
Q0, R0, P0 = 1e-6, 0.0025, 10.0
LN10 = np.log(10.0)
Q0L, R0L = Q0 / LN10 ** 2, R0 / LN10 ** 2
END = pd.Timestamp("2026-11-27")
HOLD_START = pd.Timestamp("2025-11-01")
SEED = 20261208
KINDS = ("kelly", "evar", "mu", "eonly", "naive")


def replay(by_date, signal_dates, dates, pos, q0=Q0L, r0=R0L,
           record_start=RECORD_START):
    d = len(MODEL_FEATURES) + 1
    state = KFState(beta=np.zeros(d), P=np.eye(d) * P0, q=q0, r=r0)
    recs = {k: [] for k in KINDS}
    qhist = []
    next_label = 0
    applied_signal = pd.NaT
    applied_exit = pd.NaT
    clipped = 0
    total = 0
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
            item = by_date.get(s0)
            if item is not None and len(item[2]) >= 50:
                X, y = item[1], item[2]
                lo, hi = np.quantile(y, [0.01, 0.99])
                yc = np.clip(y, lo, hi)
                clipped += int(np.sum(y != yc))
                total += len(y)
                state, _ = update_week(state, X, yc)
                qhist.append((s0, state.q, state.r))
            applied_signal = s0
            applied_exit = exit_date
            next_label += 1
        if s < record_start:
            continue
        item = by_date.get(s)
        if item is None:
            continue
        tickers, X, y = item
        mu, var, score = score_state(state, X)
        E = 10.0 ** (mu + 0.5 * LN10 * var) - 1.0
        V = (10.0 ** (LN10 * var) - 1.0) * 10.0 ** (2.0 * mu + LN10 * var)
        scores = {
            "kelly": score,
            "evar": (E + 1.0) / np.maximum(V, 1e-12),
            "mu": mu,
            "eonly": E,
            "naive": (10.0 ** mu - 1.0) / (
                (LN10 ** 2) * 10.0 ** (2.0 * mu) * np.maximum(var, 1e-12)),
        }
        fwd_simple = 10.0 ** y - 1.0
        valid = np.isfinite(fwd_simple)
        for kind, sc in scores.items():
            v = valid & np.isfinite(sc)
            if not v.any():
                continue
            j = int(np.argmax(np.where(v, sc, -np.inf)))
            recs[kind].append({
                "signal_date": s, "ticker": tickers[j],
                "score": float(sc[j]), "mu": float(mu[j]),
                "var": float(var[j]), "fwd": float(fwd_simple[j]),
                "E_simple": float(E[j]), "Var_simple": float(V[j]),
                "entry_date": entry_date, "exit_date": dates[pos[s] + 6],
                "score_time": entry_date,
                "last_label_date": applied_signal,
                "last_label_exit_date": applied_exit,
            })
    diagnostics = {
        "n_updates": len(qhist),
        "q_first": float(qhist[0][1]) if qhist else None,
        "q_last": float(qhist[-1][1]) if qhist else None,
        "r_first": float(qhist[0][2]) if qhist else None,
        "r_last": float(qhist[-1][2]) if qhist else None,
        "clipped_fraction": float(clipped / max(total, 1)),
    }
    return recs, diagnostics


def metrics_for(records, bench, adj_open, dates, pos, with_boot=False):
    recs = [dict(r) for r in records]
    sw_ret, _ = weekly_daily_returns(recs, adj_open, dates, pos)
    out = {}
    for tag, start, end in [("full", pd.Timestamp("2015-01-01"), END),
                            ("holdout", HOLD_START, END)]:
        sw = sw_ret[(sw_ret["date"] >= start) & (sw_ret["date"] <= end)]
        wk = bench[(bench["date"] >= start) & (bench["date"] <= end)]
        common = sorted(set(sw["date"]) & set(wk["date"]))
        out[tag] = {
            "switching": arm_metrics(sw, common),
            "weekly": arm_metrics(wk, common),
            "n_days": len(common),
        }
        if tag == "full" and with_boot:
            a = sw.pivot(index="date", columns="cost_index",
                         values="net_log_ret").sort_index()
            b = wk.pivot(index="date", columns="cost_index",
                         values="net_log_ret").sort_index()
            ci = a.index.intersection(b.index).sort_values()
            out["bootstrap"] = bootstrap(a.loc[ci].to_numpy(float),
                                         b.loc[ci].to_numpy(float),
                                         COSTS, seed=SEED)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--primary", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    by, sd, dates, adj = load_log_inputs()
    pos = {d: i for i, d in enumerate(dates)}
    bench = pd.read_parquet(PRIOR / "weekly_returns.parquet")
    recs, diag = replay(by, sd, dates, pos)
    out = {}
    for kind in KINDS:
        out[kind] = metrics_for(recs[kind], bench, adj, dates, pos,
                                with_boot=(kind == "kelly"))
        out[kind]["diagnostics"] = diag
        pd.DataFrame(recs[kind]).to_parquet(
            OUT / f"predictions_{kind}.parquet", index=False)
    if not args.primary:
        by2, sd2, dates2, adj2 = load_log_inputs(clip_simple=True)
        pos2 = {d: i for i, d in enumerate(dates2)}
        recs2, diag2 = replay(by2, sd2, dates2, pos2)
        out["clip_simple"] = metrics_for(recs2["kelly"], bench, adj2,
                                         dates2, pos2)
        out["clip_simple"]["diagnostics"] = diag2
    k = out["kelly"]
    checks = {
        "full_cagr": bool(k["full"]["switching"][str(COSTS[PRIMARY])]["cagr"]
                          > k["full"]["weekly"][str(COSTS[PRIMARY])]["cagr"]),
        "holdout_cagr": bool(k["holdout"]["switching"][str(COSTS[PRIMARY])]["cagr"]
                             > k["holdout"]["weekly"][str(COSTS[PRIMARY])]["cagr"]),
        "ci_lower_positive": bool(
            k["bootstrap"]["ci_lower"][PRIMARY] > 0),
    }
    out["checks"] = checks
    out["adoptable"] = bool(all(checks.values()))
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "metrics.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print(json.dumps(checks, indent=2))
    print("adoptable:", out["adoptable"])
    print("full switching 5.4:", k["full"]["switching"][str(COSTS[PRIMARY])])
    print("full weekly 5.4:", k["full"]["weekly"][str(COSTS[PRIMARY])])
    print("holdout switching 5.4:", k["holdout"]["switching"][str(COSTS[PRIMARY])])
    print("holdout weekly 5.4:", k["holdout"]["weekly"][str(COSTS[PRIMARY])])
    print("bootstrap:", k["bootstrap"]["point_delta_cagr"][PRIMARY],
          k["bootstrap"]["ci_lower"][PRIMARY],
          k["bootstrap"]["ci_upper"][PRIMARY])


if __name__ == "__main__":
    main()
