"""Execute the frozen sector-varying Kalman study (prereg freeze 426c606).

Runs the four registered arms on the eligible sector panel, backtests the
weekly top-1 at 5.4 bps per side, and applies the frozen decision rule.

Writes ``data/results/2026-12-08-sector-kalman/results.json``.
"""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from analysis import config
from analysis.daily_vs_weekly_kalman_study import (
    arm_metrics,
    bootstrap,
    weekly_daily_returns,
)
from analysis.ndx_union_kalman_study import weekly_panel
from analysis.sector_kalman_core import (
    COSTS,
    HOLD_END,
    HOLD_START,
    PRIMARY,
    RECORD_START,
    replay_hier,
    replay_pooled,
    replay_separate,
    select_topk,
    top1_records,
)
from analysis.sp500_price_features import PRICE_FEATURES, SECTORS

OUT = config.REPO / "data" / "results" / "2026-12-08-sector-kalman"
PANEL = config.DERIVED / "sector_kalman" / "panel.parquet"
SEED = 20261208
PREREG = "426c606ab71aadb03311d5afb6f409e4bc180d0f"
DUMMIES = [f"sector_{s.replace(' ', '_')}" for s in SECTORS[:-1]]
B = 10_000
MEAN_BLOCK = 10


def build_sections(panel: pd.DataFrame, feature_cols: list[str], by_sector: bool):
    pooled = {}
    sectors = {}
    for d, group in panel.groupby("date", sort=True):
        X = np.column_stack(
            [np.ones(len(group)), group[feature_cols].fillna(0.5).to_numpy(float)]
        )
        y = group["fwd5"].to_numpy(float)
        pooled[pd.Timestamp(d)] = (group["ticker"].to_numpy(), X, y)
        if by_sector:
            sec_map = {}
            for sec, sub in group.groupby("sector", sort=True):
                Xs = np.column_stack(
                    [np.ones(len(sub)), sub[feature_cols].fillna(0.5).to_numpy(float)]
                )
                sec_map[sec] = (
                    sub["ticker"].to_numpy(),
                    Xs,
                    sub["fwd5"].to_numpy(float),
                )
            sectors[pd.Timestamp(d)] = sec_map
    return pooled, sectors


def backtest_top1(frame, adj, dates, pos, score_col="score"):
    picks = select_topk(frame, 1, score_col)
    records = top1_records(picks)
    ret, holds = weekly_daily_returns(records, adj, dates, pos, COSTS)
    return ret, holds


def period_metrics(ret_df, start, end):
    sub = ret_df[(ret_df["date"] >= start) & (ret_df["date"] <= end)]
    common = sub["date"].unique()
    return arm_metrics(sub, common, COSTS), sub


def weekly_metrics(ret_df, start, end):
    sub = ret_df[(ret_df["date"] >= start) & (ret_df["date"] <= end)]
    out = {}
    for ci, bps in enumerate(COSTS):
        s = sub[sub["cost_index"] == ci].sort_values("date")
        r = s["net_ret"].to_numpy(float)
        if len(r) < 2:
            out[str(bps)] = {"n": int(len(r))}
            continue
        eq = np.cumprod(1.0 + r)
        out[str(bps)] = {
            "n": int(len(r)),
            "cagr": float(eq[-1] ** (52.0 / len(r)) - 1.0),
            "sharpe": float(r.mean() / r.std(ddof=1) * math.sqrt(52.0)),
            "max_dd": float((eq / np.maximum.accumulate(eq) - 1.0).min()),
            "avg_turnover": float(s["turnover"].mean()),
        }
    return out


def topk_weekly(frame, k, score_col):
    picks = select_topk(frame, k, score_col)
    rows = []
    prev: set[str] = set()
    for p in picks:
        names = p["tickers"]
        gross = float(np.mean(p["fwd"]))
        new = set(names) - prev
        turnover = 1.0 if not prev else 2.0 * len(new) / k
        for ci, bps in enumerate(COSTS):
            rows.append(
                {
                    "date": p["exit_date"],
                    "cost_index": ci,
                    "cost_bps": bps,
                    "gross_ret": gross,
                    "turnover": turnover,
                    "net_ret": gross - turnover * bps / 1e4,
                }
            )
        prev = set(names)
    return pd.DataFrame(rows)


def align_returns(df_a, df_b):
    a = df_a.pivot(
        index="date", columns="cost_index", values="net_log_ret"
    ).sort_index()
    b = df_b.pivot(
        index="date", columns="cost_index", values="net_log_ret"
    ).sort_index()
    common = a.index.intersection(b.index).sort_values()
    return a.loc[common].to_numpy(float), b.loc[common].to_numpy(float)


def contrast(df_a, df_b, start, end):
    a = df_a[(df_a["date"] >= start) & (df_a["date"] <= end)]
    b = df_b[(df_b["date"] >= start) & (df_b["date"] <= end)]
    A, Bm = align_returns(a, b)
    return bootstrap(A, Bm, COSTS, B=B, mean_block=MEAN_BLOCK, seed=SEED)


def eligible_benchmark(panel, dates, pos):
    rows = []
    for d, group in panel.groupby("date", sort=True):
        d = pd.Timestamp(d)
        i = pos[d]
        if i + 6 >= len(dates):
            continue
        rows.append(
            {"date": dates[i + 6], "ret": float(group["fwd5"].mean())}
        )
    return pd.DataFrame(rows).drop_duplicates("date").sort_values("date")


def benchmark_metrics(bench, start, end):
    sub = bench[(bench["date"] >= start) & (bench["date"] <= end)]
    r = sub["ret"].to_numpy(float)
    if len(r) < 2:
        return {"n": int(len(r))}
    eq = np.cumprod(1.0 + r)
    return {
        "n": int(len(r)),
        "cagr": float(eq[-1] ** (52.0 / len(r)) - 1.0),
        "sharpe": float(r.mean() / r.std(ddof=1) * math.sqrt(52.0)),
        "max_dd": float((eq / np.maximum.accumulate(eq) - 1.0).min()),
    }


def main() -> None:
    panel = pd.read_parquet(PANEL)
    _lab, adj, dates = weekly_panel()
    pos = {d: i for i, d in enumerate(dates)}
    signal_dates = pd.DatetimeIndex(sorted(panel["date"].unique()))

    live_secs, _ = build_sections(panel, PRICE_FEATURES + DUMMIES, False)
    p30_secs, sector_secs = build_sections(panel, PRICE_FEATURES, True)

    frame_live, _, _ = replay_pooled(
        live_secs, signal_dates, dates, pos, PRICE_FEATURES + DUMMIES,
        record_start=RECORD_START,
    )
    frame_30, snaps, _ = replay_pooled(
        p30_secs, signal_dates, dates, pos, PRICE_FEATURES,
        record_start=RECORD_START,
    )
    frame_hier, tau_path, _logs, _states, chosen_tau = replay_hier(
        sector_secs, signal_dates, dates, pos, snaps,
        record_start=RECORD_START,
    )
    frame_sep, _sep_states = replay_separate(
        sector_secs, signal_dates, dates, pos, PRICE_FEATURES,
        record_start=RECORD_START,
    )

    arms = {
        "pooled_live": frame_live,
        "pooled_30": frame_30,
        "hier": frame_hier,
        "separate_pct": frame_sep,
        "separate_raw": frame_sep,
    }
    score_cols = {
        "pooled_live": "score",
        "pooled_30": "score",
        "hier": "score",
        "separate_pct": "score_pct",
        "separate_raw": "score",
    }
    rets = {}
    holds = {}
    metrics_full = {}
    metrics_hold = {}
    top5 = {}
    for name, frame in arms.items():
        ret, hold = backtest_top1(
            frame, adj, dates, pos, score_cols[name]
        )
        rets[name] = ret
        holds[name] = hold
        metrics_full[name], _ = period_metrics(
            ret, RECORD_START, HOLD_END
        )
        metrics_hold[name], _ = period_metrics(ret, HOLD_START, HOLD_END)
        top5[name] = {
            "full": weekly_metrics(
                topk_weekly(frame, 5, score_cols[name]), RECORD_START, HOLD_END
            ),
            "holdout": weekly_metrics(
                topk_weekly(frame, 5, score_cols[name]), HOLD_START, HOLD_END
            ),
        }

    bench = eligible_benchmark(panel, dates, pos)
    bench_metrics = {
        "full": benchmark_metrics(bench, RECORD_START, HOLD_END),
        "holdout": benchmark_metrics(bench, HOLD_START, HOLD_END),
    }

    boot_full_live = contrast(
        rets["hier"], rets["pooled_live"], RECORD_START, HOLD_END
    )
    boot_hold_live = contrast(
        rets["hier"], rets["pooled_live"], HOLD_START, HOLD_END
    )
    boot_full_30 = contrast(
        rets["hier"], rets["pooled_30"], RECORD_START, HOLD_END
    )
    boot_hold_30 = contrast(
        rets["hier"], rets["pooled_30"], HOLD_START, HOLD_END
    )

    d_full = float(boot_full_live["point_delta_cagr"][PRIMARY])
    ci_lo = float(boot_full_live["ci_lower"][PRIMARY])
    d_hold = float(boot_hold_live["point_delta_cagr"][PRIMARY])
    d_full_30 = float(boot_full_30["point_delta_cagr"][PRIMARY])
    d_hold_30 = float(boot_hold_30["point_delta_cagr"][PRIMARY])
    m_full = metrics_full["hier"]["5.4"]
    m_live = metrics_full["pooled_live"]["5.4"]
    checks = {
        "full_delta_positive": bool(d_full > 0),
        "full_ci_lower_positive": bool(ci_lo > 0),
        "holdout_delta_positive": bool(d_hold > 0),
        "full_30_delta_positive": bool(d_full_30 > 0),
        "holdout_30_delta_positive": bool(d_hold_30 > 0),
        "sharpe_tolerance": bool(
            m_full["sharpe"] >= m_live["sharpe"] - 0.10
        ),
        "mdd_tolerance": bool(
            m_full["max_dd"] >= m_live["max_dd"] - 0.05
        ),
    }

    result = {
        "prereg_freeze": PREREG,
        "seed": SEED,
        "tau_final": chosen_tau,
        "tau_path_last": (
            {
                "signal_date": str(tau_path[-1]["signal_date"]),
                "tau2": tau_path[-1]["tau2"],
            }
            if tau_path
            else None
        ),
        "metrics_full": metrics_full,
        "metrics_holdout": metrics_hold,
        "benchmark": bench_metrics,
        "top5": top5,
        "bootstrap_full_vs_live": boot_full_live,
        "bootstrap_holdout_vs_live": boot_hold_live,
        "bootstrap_full_vs_30": boot_full_30,
        "bootstrap_holdout_vs_30": boot_hold_30,
        "decision": {
            "delta_full": d_full,
            "ci_lower_full": ci_lo,
            "delta_holdout": d_hold,
            "delta_full_vs_30": d_full_30,
            "delta_holdout_vs_30": d_hold_30,
            "checks": checks,
            "switch": bool(all(checks.values())),
            "decision": (
                "switch" if all(checks.values()) else "no switch"
            ),
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    print(json.dumps(result["decision"], indent=2))
    for name in arms:
        f = metrics_full[name]["5.4"]
        h = metrics_hold[name]["5.4"]
        print(
            f"{name:<14} full CAGR {f['cagr']:.4f} SR {f['sharpe']:.3f} "
            f"MDD {f['max_dd']:.3f} | hold CAGR {h['cagr']:.4f} "
            f"SR {h['sharpe']:.3f}"
        )
    print("benchmark:", bench_metrics)


if __name__ == "__main__":
    main()
