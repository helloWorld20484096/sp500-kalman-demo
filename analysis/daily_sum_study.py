"""Daily-summed remaining-week prediction with cost-aware mid-week switches."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from analysis import config
from analysis.daily_sum_core import daily_frames, switch_returns
from analysis.daily_vs_weekly_kalman_study import (
    COSTS, PRIMARY, hac_se, load_inputs, stationary_indices,
)

OUT = config.REPO / "data" / "results" / "2026-12-08-daily-summed-switch"
PRIOR = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
END = pd.Timestamp("2026-11-27")
HOLD_START = pd.Timestamp("2025-11-01")
SEED = 20261208


def stats(logr):
    logr = np.asarray(logr, float)
    eq = np.cumprod(np.exp(logr))
    return {
        "n": int(len(logr)),
        "cagr": float(eq[-1] ** (252.0 / len(logr)) - 1.0),
        "sharpe": float(logr.mean() / logr.std(ddof=1) * np.sqrt(252)),
        "max_dd": float((eq / np.maximum.accumulate(eq) - 1.0).min()),
    }


def paired(a, b, seed=SEED, B=10000, block=10):
    d = a - b
    se = hac_se(d, 10)
    t = float(d.mean() / se) if se > 0 else float("nan")
    rng = np.random.default_rng(seed)
    T = len(d)
    cagr = np.empty(B)
    for i in range(B):
        idx = stationary_indices(T, block, rng)
        cagr[i] = np.exp(d[idx].mean() * 252.0) - 1.0
    return {"t": t, "delta_cagr": float(np.exp(d.mean() * 252.0) - 1.0),
            "ci_lower": float(np.percentile(cagr, 2.5)),
            "ci_upper": float(np.percentile(cagr, 97.5))}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    daily, weekly, adj_open, adj_close, dates, signal_dates = load_inputs()
    pos = {d: i for i, d in enumerate(dates)}
    if (OUT / "daily_scores.parquet").exists():
        frames = pd.read_parquet(OUT / "daily_scores.parquet")
    else:
        frames = daily_frames(daily, dates)
        frames.to_parquet(OUT / "daily_scores.parquet", index=False)
    wp = pd.read_parquet(PRIOR / "weekly_predictions.parquet")
    bench = pd.read_parquet(PRIOR / "weekly_returns.parquet")
    b54 = bench[bench["cost_index"] == PRIMARY].set_index("date")["net_log_ret"]
    out = {}
    for thr_name, thr in [("primary", 4.7e-4 + 1e-4), ("t0", 4.7e-4),
                          ("t2", 4.7e-4 + 2e-4)]:
        sw = switch_returns(frames, wp, dates, pos, adj_open, thr)
        out[thr_name] = {"threshold": thr}
        for tag, start, end in [("full", pd.Timestamp("2015-01-01"), END),
                                ("holdout", HOLD_START, END)]:
            s = sw[(sw["date"] >= start) & (sw["date"] <= end)]
            common = pd.Index(s["date"]).intersection(b54.index)
            out[thr_name][tag] = {
                "switching": stats(s.set_index("date").loc[common, "net_log_ret"]),
                "weekly": stats(b54.loc[common]),
            }
            if tag == "full":
                out[thr_name]["paired"] = paired(
                    s.set_index("date").loc[common, "net_log_ret"].to_numpy(),
                    b54.loc[common].to_numpy())
        out[thr_name]["switches"] = int((sw["turnover"] == 2).sum())
        out[thr_name]["turnover"] = float(sw["turnover"].sum())
    k = out["primary"]
    checks = {
        "full_cagr": bool(k["full"]["switching"]["cagr"]
                          > k["full"]["weekly"]["cagr"]),
        "holdout_cagr": bool(k["holdout"]["switching"]["cagr"]
                             > k["holdout"]["weekly"]["cagr"]),
        "ci_lower_positive": bool(k["paired"]["ci_lower"] > 0),
        "t_gt_3": bool(k["paired"]["t"] > 3),
    }
    out["checks"] = checks
    out["adoptable"] = bool(all(checks.values()))
    with open(OUT / "metrics.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print(json.dumps(checks, indent=2))
    print("adoptable:", out["adoptable"])
    print("primary full:", k["full"])
    print("primary holdout:", k["holdout"])
    print("paired:", k["paired"])
    print("switches:", k["switches"], "turnover:", k["turnover"])


if __name__ == "__main__":
    main()
