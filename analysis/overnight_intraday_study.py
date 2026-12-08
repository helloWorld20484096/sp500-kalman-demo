"""Execute the frozen overnight/intraday study (prereg freeze 3fa39d1).

Components are flat outside their window, so each daily observation is a round
trip: 2 sides per observation, matching the question doc's "one round trip per
daily component trade". The continuous-holding combined reference uses the
audited daily return engine.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from analysis import config
from analysis.daily_vs_weekly_kalman_study import (
    COSTS,
    PRIMARY,
    arm_metrics,
    bootstrap,
    daily_returns,
    hac_se,
)
from analysis.overnight_intraday_core import rank_ic, replay_component
from analysis.sp500_price_features import MODEL_FEATURES

OUT = config.REPO / "data" / "results" / "2026-12-08-overnight-intraday"
PANEL = config.DERIVED / "overnight_intraday" / "panel.parquet"
WEEKLY = (
    config.REPO
    / "data"
    / "results"
    / "2026-12-07-daily-vs-weekly-kalman"
    / "weekly_returns.parquet"
)
SEED = 20261208
FULL_START = pd.Timestamp("2015-01-01")
HOLD_START = pd.Timestamp("2025-11-01")
END = pd.Timestamp("2026-11-27")
B = 10_000
MEAN_BLOCK = 10

LAG_COLS = [f"lag1_{c}" for c in MODEL_FEATURES]


def component_returns(records: pd.DataFrame, costs=COSTS) -> pd.DataFrame:
    rows = []
    for _, r in records.iterrows():
        for ci, bps in enumerate(costs):
            gross = float(r["fwd"])
            net = gross - 2.0 * bps / 1e4
            rows.append(
                {
                    "date": pd.Timestamp(r["date"]),
                    "cost_index": ci,
                    "cost_bps": bps,
                    "gross_ret": gross,
                    "turnover": 2.0,
                    "net_ret": net,
                    "net_log_ret": float(np.log1p(net)),
                }
            )
    return pd.DataFrame(rows)


def metrics_period(ret: pd.DataFrame, start, end):
    sub = ret[(ret["date"] >= start) & (ret["date"] <= end)]
    return arm_metrics(sub, sub["date"].unique(), COSTS)


def diag(frame: pd.DataFrame, records: pd.DataFrame, start, end) -> dict:
    ic = rank_ic(frame)
    ic = ic[(ic["date"] >= start) & (ic["date"] <= end)]
    ic_mean = float(ic["ic"].mean())
    ic_t = float(ic_mean / hac_se(ic["ic"].to_numpy(), 10))
    f = frame[(frame["date"] >= start) & (frame["date"] <= end)]
    ew = f.groupby("date")["fwd"].mean()
    r = records[(records["signal_date"] >= start) & (records["signal_date"] <= end)]
    ex = r["fwd"].to_numpy(float) - ew.reindex(r["signal_date"]).to_numpy(float)
    ex = ex[np.isfinite(ex)]
    return {
        "ic_mean": ic_mean,
        "ic_t": ic_t,
        "n_ic_days": int(len(ic)),
        "top1_excess_mean": float(np.mean(ex)) if len(ex) else None,
        "top1_excess_t": float(np.mean(ex) / hac_se(ex, 10))
        if len(ex) > 2
        else None,
        "n_obs": int(len(ex)),
    }


def align_boot(comp: pd.DataFrame, wk: pd.DataFrame, start, end):
    a = comp[(comp["date"] >= start) & (comp["date"] <= end)].pivot(
        index="date", columns="cost_index", values="net_log_ret"
    ).sort_index()
    b = wk[(wk["date"] >= start) & (wk["date"] <= end)].pivot(
        index="date", columns="cost_index", values="net_log_ret"
    ).sort_index()
    common = a.index.intersection(b.index).sort_values()
    return a.loc[common].to_numpy(float), b.loc[common].to_numpy(float)


def boot_vs_weekly(comp: pd.DataFrame, wk: pd.DataFrame, start, end):
    A, Bm = align_boot(comp, wk, start, end)
    return bootstrap(A, Bm, COSTS, B=B, mean_block=MEAN_BLOCK, seed=SEED)


def decide(
    name: str,
    comp_full: dict,
    wk_full: dict,
    boot_full: dict,
    boot_hold: dict,
) -> dict:
    d_full = float(boot_full["point_delta_cagr"][PRIMARY])
    ci_low = float(boot_full["ci_lower"][PRIMARY])
    d_hold = float(boot_hold["point_delta_cagr"][PRIMARY])
    m = comp_full["5.4"]
    w = wk_full["5.4"]
    checks = {
        "delta_full_positive": bool(d_full > 0),
        "ci_lower_positive": bool(ci_low > 0),
        "delta_holdout_positive": bool(d_hold > 0),
        "sharpe_tolerance": bool(m["sharpe"] >= w["sharpe"] - 0.10),
        "mdd_tolerance": bool(m["max_dd"] >= w["max_dd"] - 0.05),
    }
    return {
        "component": name,
        "delta_full": d_full,
        "ci_lower_full": ci_low,
        "delta_holdout": d_hold,
        "checks": checks,
        "adoptable": bool(all(checks.values())),
    }


def main() -> None:
    panel = pd.read_parquet(PANEL)
    comps = {
        "overnight": (LAG_COLS, "overnight", "overnight_entry", "overnight_exit"),
        "intraday": (MODEL_FEATURES, "intraday", "intraday_entry", "intraday_exit"),
        "combined": (MODEL_FEATURES, "combined", "combined_entry", "combined_exit"),
    }
    recs, frames = {}, {}
    for name, (cols, label, entry, exit_) in comps.items():
        rec, frame = replay_component(panel, cols, label, entry, exit_)
        recs[name], frames[name] = rec, frame

    wk = pd.read_parquet(WEEKLY)
    wk_full = metrics_period(wk, FULL_START, END)
    wk_hold = metrics_period(wk, HOLD_START, END)

    diagnostics, metrics, moc, boots = {}, {}, {}, {}
    for name in comps:
        diagnostics[name] = {
            "full": diag(frames[name], recs[name], FULL_START, END),
            "holdout": diag(frames[name], recs[name], HOLD_START, END),
        }
        if name == "combined":
            ret = daily_returns(recs[name].to_dict("records"), COSTS)
        else:
            ret = component_returns(recs[name])
        metrics[name] = {
            "full": metrics_period(ret, FULL_START, END),
            "holdout": metrics_period(ret, HOLD_START, END),
        }
        boots[name] = {
            "full": boot_vs_weekly(ret, wk, FULL_START, END),
            "holdout": boot_vs_weekly(ret, wk, HOLD_START, END),
        }
        if name in ("overnight", "intraday"):
            m = ret.copy()
            mask = m["cost_index"] == PRIMARY
            # one close-side execution per observation, +5 bps
            m.loc[mask, "net_ret"] -= 5e-4
            m["net_log_ret"] = np.log1p(m["net_ret"])
            moc[name] = {
                "full": metrics_period(m, FULL_START, END),
                "holdout": metrics_period(m, HOLD_START, END),
            }

    decisions = {
        name: decide(
            name,
            metrics[name]["full"],
            wk_full,
            boots[name]["full"],
            boots[name]["holdout"],
        )
        for name in ("overnight", "intraday")
    }
    result = {
        "prereg_freeze": "3fa39d100780727f351eea4394f21657791a64cb",
        "seed": SEED,
        "cost_convention": (
            "component arms: 2 sides per observation (one round trip per "
            "daily component trade); combined: audited continuous-hold engine"
        ),
        "diagnostics": diagnostics,
        "metrics": metrics,
        "weekly_metrics": {"full": wk_full, "holdout": wk_hold},
        "moc_sensitivity": moc,
        "bootstrap": {
            name: {
                "full": boots[name]["full"],
                "holdout": boots[name]["holdout"],
            }
            for name in comps
        },
        "decisions": decisions,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    for name in ("overnight", "intraday", "combined"):
        f = metrics[name]["full"]["5.4"]
        h = metrics[name]["holdout"]["5.4"]
        d = diagnostics[name]["full"]
        print(
            f"{name:<10} full CAGR {f['cagr']:.4f} SR {f['sharpe']:.3f} "
            f"MDD {f['max_dd']:.3f} | hold CAGR {h['cagr']:.4f} "
            f"SR {h['sharpe']:.3f} | IC {d['ic_mean']:.4f} "
            f"(t {d['ic_t']:.2f})"
        )
    wf = wk_full["5.4"]
    wh = wk_hold["5.4"]
    print(f"weekly     full CAGR {wf['cagr']:.4f} SR {wf['sharpe']:.3f} "
          f"| hold CAGR {wh['cagr']:.4f} SR {wh['sharpe']:.3f}")
    print(json.dumps(decisions, indent=2))


if __name__ == "__main__":
    main()
