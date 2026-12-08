"""Online Adam heteroscedastic network: weekly replay, diagnostics, decision."""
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
    weekly_daily_returns,
)
from analysis.online_adam_core import (
    SEED,
    adam_step,
    init_adam,
    init_params,
    loss_grad,
    predict,
)

OUT = config.REPO / "data" / "results" / "2026-12-08-online-adam"
PRIOR = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
END = pd.Timestamp("2026-11-27")
HOLD_START = pd.Timestamp("2025-11-01")
KINDS = ("kelly", "mu", "invvar", "muv")


def scores_for(mu, s2):
    return {"kelly": mu / s2, "mu": mu, "invvar": 1.0 / s2,
            "muv": mu / np.sqrt(s2)}


def replay(weekly, signal_dates, dates, pos, lr=1e-3, passes=1, reset=False,
           seed=SEED, placebo=False):
    by = build_cross_sections(weekly, "fwd5")
    dates_by = sorted(by)
    rng = np.random.default_rng(seed + 7)
    params = init_params(seed)
    state = init_adam(params)
    t = 0
    recs = {k: [] for k in KINDS}
    frames = {k: [] for k in KINDS}
    nis = []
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
                if placebo:
                    y = y[rng.permutation(len(y))]
                lo, hi = np.quantile(y, [0.01, 0.99])
                yc = np.clip(y, lo, hi)
                mu_p, s2_p, _ = predict(params, X)
                nis.append(float(np.mean((yc - mu_p) ** 2 / s2_p)))
                for _ in range(passes):
                    _, g = loss_grad(params, X, yc)
                    t += 1
                    params, state = adam_step(params, g, state, t, lr=lr)
                if reset:
                    state = init_adam(params)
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
        mu, s2, _ = predict(params, X)
        sc = scores_for(mu, s2)
        valid = np.isfinite(y)
        for kind in KINDS:
            v = valid & np.isfinite(sc[kind])
            if not v.any():
                continue
            j = int(np.argmax(np.where(v, sc[kind], -np.inf)))
            recs[kind].append({
                "signal_date": s, "ticker": tickers[j],
                "score": float(sc[kind][j]), "fwd": float(y[j]),
                "entry_date": entry_date, "exit_date": dates[pos[s] + 6],
            })
            frames[kind].append(pd.DataFrame({
                "date": s, "ticker": tickers[v],
                "score": sc[kind][v]}))
    recs_df = {k: pd.DataFrame(v) for k, v in recs.items()}
    frames_df = {k: pd.concat(v, ignore_index=True) for k, v in frames.items()}
    diag = {
        "nis_mean": float(np.mean(nis)) if nis else None,
        "nis_holdout": None,
    }
    return recs_df, frames_df, diag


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
    return vals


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
    ic = rank_ic(frames, by)
    out["rank_ic_mean"] = float(np.mean(ic)) if ic else None
    out["rank_ic_rolling52"] = (
        float(pd.Series(ic).rolling(52).mean().iloc[-1])
        if len(ic) >= 52 else None)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--diagnostics", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    daily, weekly, adj_open, adj_close, dates, signal_dates = load_inputs()
    pos = {d: i for i, d in enumerate(dates)}
    bench = pd.read_parquet(PRIOR / "weekly_returns.parquet")
    by = build_cross_sections(weekly, "fwd5")
    recs, frames, diag = replay(weekly, signal_dates, dates, pos)
    out = {"primary": {}, "diagnostics": {}}
    for kind in KINDS:
        out["primary"][kind] = metrics_for(
            recs[kind], frames[kind], by, bench, dates, pos, adj_open,
            with_boot=(kind == "kelly"))
        out["primary"][kind]["diagnostics"] = diag
        recs[kind].to_parquet(OUT / f"predictions_{kind}.parquet", index=False)
    if args.diagnostics:
        for name, kwargs in [
            ("state_reset", {"reset": True}),
            ("lr_1e-4", {"lr": 1e-4}),
            ("lr_1e-2", {"lr": 1e-2}),
            ("passes_3", {"passes": 3}),
            ("seed_2", {"seed": SEED + 1}),
        ]:
            r, f, d = replay(weekly, signal_dates, dates, pos, **kwargs)
            m = metrics_for(r["kelly"], f["kelly"], by, bench, dates, pos,
                            adj_open, False)
            m["diagnostics"] = d
            out["diagnostics"][name] = m
        r, f, d = replay(weekly, signal_dates, dates, pos, placebo=True)
        out["diagnostics"]["placebo"] = metrics_for(
            r["kelly"], f["kelly"], by, bench, dates, pos, adj_open, False)
    k = out["primary"]["kelly"]
    checks = {
        "full_cagr": bool(k["full"]["switching"]["5.4"]["cagr"]
                          > k["full"]["weekly"]["5.4"]["cagr"]),
        "holdout_cagr": bool(k["holdout"]["switching"]["5.4"]["cagr"]
                             > k["holdout"]["weekly"]["5.4"]["cagr"]),
        "ci_lower_positive": bool(k["bootstrap"]["ci_lower"][PRIMARY] > 0),
    }
    out["checks"] = checks
    out["adoptable"] = bool(all(checks.values()))
    with open(OUT / "metrics.json", "w") as f:
        json.dump(out, f, indent=2, default=str)
    print(json.dumps(checks, indent=2))
    print("adoptable:", out["adoptable"])
    print("kelly full:", k["full"]["switching"]["5.4"])
    print("weekly full:", k["full"]["weekly"]["5.4"])
    print("kelly holdout:", k["holdout"]["switching"]["5.4"])
    print("weekly holdout:", k["holdout"]["weekly"]["5.4"])
    print("rank IC mean:", k["rank_ic_mean"], "rolling52:",
          k["rank_ic_rolling52"])
    print("diag:", diag)
    print("bootstrap:", k["bootstrap"]["point_delta_cagr"][PRIMARY],
          k["bootstrap"]["ci_lower"][PRIMARY],
          k["bootstrap"]["ci_upper"][PRIMARY])


if __name__ == "__main__":
    main()
