"""FRED macro-interaction weekly top-1 study (80 interactions primary)."""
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
from analysis.fred_interaction_data import (
    INTERACTIONS,
    MACRO,
    STOCK_X,
    build_cross_sections,
    load_inputs,
)
from analysis.sp500_price_features import MODEL_FEATURES

OUT = config.REPO / "data" / "results" / "2026-12-08-fred-interactions"
PRIOR = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
Q0, R0, P0 = 1e-6, 0.0025, 10.0
END = pd.Timestamp("2026-11-27")
HOLD_START = pd.Timestamp("2025-11-01")
SEED = 20261208
PRIOR_MACRO = ["term_spread", "credit_baa", "vix_log", "nfci", "dff_chg",
               "dollar_ret", "oil_ret", "cpi_yoy", "unrate", "indpro_yoy"]
MARKET_MACRO = ["term_spread", "term_3m", "credit_baa", "vix_log", "dff_chg",
                "dgs10_chg", "dollar_ret", "oil_ret"]
REVISED_MACRO = ["nfci", "cpi_yoy", "unrate", "indpro_yoy", "umich",
                 "claims_chg", "walcl_yoy", "payrolls_yoy"]


def replay(by_date, signal_dates, dates, pos, d):
    state = KFState(beta=np.zeros(d), P=np.eye(d) * P0, q=Q0, r=R0)
    records = []
    next_label = 0
    applied_signal = pd.NaT
    applied_exit = pd.NaT
    qhist = []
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
                state, _ = update_week(state, X, np.clip(y, lo, hi))
                qhist.append((s0, state.q, state.r))
            applied_signal = s0
            applied_exit = exit_date
            next_label += 1
        if s < RECORD_START:
            continue
        item = by_date.get(s)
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
    diag = {
        "n_updates": len(qhist),
        "q_first": float(qhist[0][1]) if qhist else None,
        "q_last": float(qhist[-1][1]) if qhist else None,
        "r_first": float(qhist[0][2]) if qhist else None,
        "r_last": float(qhist[-1][2]) if qhist else None,
    }
    return pd.DataFrame(records), diag


def metrics_for(records, bench, adj_open, dates, pos, with_boot=False):
    sw_ret, _ = weekly_daily_returns(records.to_dict("records"), adj_open,
                                     dates, pos)
    out = {}
    for tag, start, end in [("full", pd.Timestamp("2015-01-01"), END),
                            ("holdout", HOLD_START, END)]:
        sw = sw_ret[(sw_ret["date"] >= start) & (sw_ret["date"] <= end)]
        wk = bench[(bench["date"] >= start) & (bench["date"] <= end)]
        common = sorted(set(sw["date"]) & set(wk["date"]))
        out[tag] = {"switching": arm_metrics(sw, common),
                    "weekly": arm_metrics(wk, common),
                    "n_days": len(common)}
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


def interset(macros, stocks):
    return [f"{m}__x__{s}" for m in macros for s in stocks]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--primary", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    by_full, sd, dates, adj, panel = load_inputs()
    pos = {d: i for i, d in enumerate(dates)}
    bench = pd.read_parquet(PRIOR / "weekly_returns.parquet")
    out = {}
    sets = {"full80": INTERACTIONS}
    if not args.primary:
        sets.update({
            "prior50": interset(PRIOR_MACRO, STOCK_X),
            "small9": interset(["credit_baa", "vix_log", "term_spread"],
                               ["beta_252", "vol_60", "mom_63"]),
            "market40": interset(MARKET_MACRO, STOCK_X),
            "revised40": interset(REVISED_MACRO, STOCK_X),
        })
    for name, inters in sets.items():
        by = by_full if name == "full80" else build_cross_sections(
            panel, "fwd5", inters)
        d = 1 + len(MODEL_FEATURES) + len(inters)
        recs, diag = replay(by, sd, dates, pos, d)
        res = metrics_for(recs, bench, adj, dates, pos,
                          with_boot=(name == "full80"))
        res["diagnostics"] = diag
        res["n_interactions"] = len(inters)
        out[name] = res
        recs.to_parquet(OUT / f"predictions_{name}.parquet", index=False)
        print(name, "features", d, "full CAGR",
              round(res["full"]["switching"]["5.4"]["cagr"], 4))
    prim = out["full80"]
    checks = {
        "full_cagr": bool(prim["full"]["switching"]["5.4"]["cagr"]
                          > prim["full"]["weekly"]["5.4"]["cagr"]),
        "holdout_cagr": bool(prim["holdout"]["switching"]["5.4"]["cagr"]
                             > prim["holdout"]["weekly"]["5.4"]["cagr"]),
        "ci_lower_positive": bool(
            prim["bootstrap"]["ci_lower"][PRIMARY] > 0),
    }
    out["checks"] = checks
    out["adoptable"] = bool(all(checks.values()))
    with open(OUT / "metrics.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print(json.dumps(checks, indent=2))
    print("adoptable:", out["adoptable"])
    print("full switching 5.4:", prim["full"]["switching"]["5.4"])
    print("full weekly 5.4:", prim["full"]["weekly"]["5.4"])
    print("holdout switching 5.4:", prim["holdout"]["switching"]["5.4"])
    print("holdout weekly 5.4:", prim["holdout"]["weekly"]["5.4"])
    print("bootstrap:", prim["bootstrap"]["point_delta_cagr"][PRIMARY],
          prim["bootstrap"]["ci_lower"][PRIMARY],
          prim["bootstrap"]["ci_upper"][PRIMARY])


if __name__ == "__main__":
    main()
