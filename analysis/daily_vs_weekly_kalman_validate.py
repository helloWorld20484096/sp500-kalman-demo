"""Synthetic and accounting validation for the daily-vs-weekly Kalman study.

Checks required by the pre-registered plan:
  1. known-signal recovery for the daily and weekly replays;
  2. null calibration of the daily-vs-weekly bootstrap;
  3. lookahead invariant on synthetic records;
  4. cost accounting on a hand-built sequence.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from analysis.daily_vs_weekly_kalman_study import (
    COSTS,
    MODEL_FEATURES,
    RESULTS,
    bootstrap,
    build_cross_sections,
    daily_returns,
    replay_daily,
    replay_weekly,
    run_arm_pair,
    weekly_compounded,
)


def synthetic_panel(n=120, T=500, seed=7, signal=True):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2020-01-01", periods=T)
    tickers = [f"T{i:03d}" for i in range(n)]
    f = np.zeros((T, n, 5))
    f[0] = rng.normal(size=(n, 5))
    for t in range(1, T):
        f[t] = 0.95 * f[t - 1] + 0.05 * rng.normal(size=(n, 5))
    if signal:
        ret = 0.02 * f[..., 0] + 0.01 * f[..., 1] + rng.normal(0, 0.02, (T, n))
    else:
        ret = rng.normal(0, 0.02, (T, n))
    rows = []
    for t in range(T):
        for j in range(n):
            row = {
                "date": dates[t],
                "ticker": tickers[j],
                "in_universe": True,
                "fwd1": ret[t, j],
            }
            for k, name in enumerate(MODEL_FEATURES):
                row[name] = f[t, j, k] if k < 5 else 0.0
            rows.append(row)
    return pd.DataFrame(rows), dates, f


def daily_recovery():
    panel, dates, f = synthetic_panel()
    by = build_cross_sections(panel, "fwd1")
    records, scores, state = replay_daily(by, dates, "fwd1", return_state=True)
    top = np.mean([r["fwd"] for r in records])
    merged = scores.merge(
        panel[["date", "ticker", "fwd1"]], on=["date", "ticker"], how="inner"
    )
    ic = (
        merged.groupby("date")
        .apply(lambda g: g["score"].corr(g["fwd1"], method="spearman"))
        .dropna()
        .mean()
    )
    return {
        "n_records": len(records),
        "top1_gross_mean": float(top),
        "mean_ic": float(ic),
        "beta_f1": float(state.beta[1]),
        "beta_f2": float(state.beta[2]),
        "lookahead_ok": all(
            r["date"] < r["score_time"]
            and r["last_label_exit_date"] <= r["score_time"]
            for r in records
        ),
    }


def weekly_recovery():
    panel, dates, f = synthetic_panel()
    pos = {d: i for i, d in enumerate(dates)}
    signal_dates = [d for d in dates[::5] if pos[d] + 6 < len(dates)]
    rng = np.random.default_rng(11)
    rows = []
    for d in signal_dates:
        t = pos[d]
        for j, ticker in enumerate(sorted(panel["ticker"].unique())):
            row = {"date": d, "ticker": ticker, "in_universe": True}
            row["fwd5"] = (
                0.05 * f[t, j, 0]
                + 0.02 * f[t, j, 1]
                + rng.normal(0, 0.03)
            )
            for k, name in enumerate(MODEL_FEATURES):
                row[name] = f[t, j, k] if k < 5 else 0.0
            rows.append(row)
    weekly = pd.DataFrame(rows)
    by = build_cross_sections(weekly, "fwd5")
    records, scores, state = replay_weekly(
        by, signal_dates, dates, pos, "fwd5", return_state=True
    )
    top = np.mean([r["fwd"] for r in records])
    merged = scores.merge(
        weekly[["date", "ticker", "fwd5"]], on=["date", "ticker"], how="inner"
    )
    ic = (
        merged.groupby("date")
        .apply(lambda g: g["score"].corr(g["fwd5"], method="spearman"))
        .dropna()
        .mean()
    )
    return {
        "n_records": len(records),
        "top1_gross_mean": float(top),
        "mean_ic": float(ic),
        "beta_f1": float(state.beta[1]),
        "beta_f2": float(state.beta[2]),
        "lookahead_ok": all(
            r["signal_date"] < r["score_time"]
            and (
                pd.isna(r["last_label_exit_date"])
                or r["last_label_exit_date"] <= r["score_time"]
            )
            for r in records
        ),
    }


def null_calibration():
    n, T = 120, 600
    rng = np.random.default_rng(23)
    dates = pd.bdate_range("2020-01-01", periods=T)
    tickers = [f"N{i:03d}" for i in range(n)]
    ret = rng.normal(0, 0.01, (T, n))
    prices = 100.0 * np.cumprod(1.0 + ret, axis=0)
    f = rng.normal(0, 1, (n, 5))
    rows = []
    for t in range(T - 2):
        for j in range(n):
            row = {
                "date": dates[t],
                "ticker": tickers[j],
                "in_universe": True,
                "fwd1": prices[t + 2, j] / prices[t + 1, j] - 1.0,
            }
            for k, name in enumerate(MODEL_FEATURES):
                row[name] = f[j, k] if k < 5 else 0.0
            rows.append(row)
    daily = pd.DataFrame(rows)
    pos = {d: i for i, d in enumerate(dates)}
    signal_dates = [d for d in dates[::5] if pos[d] + 6 < len(dates)]
    rows = []
    for d in signal_dates:
        t = pos[d]
        for j, ticker in enumerate(tickers):
            row = {
                "date": d,
                "ticker": ticker,
                "in_universe": True,
                "fwd5": prices[t + 6, j] / prices[t + 1, j] - 1.0,
            }
            for k, name in enumerate(MODEL_FEATURES):
                row[name] = f[j, k] if k < 5 else 0.0
            rows.append(row)
    weekly = pd.DataFrame(rows)
    adj_open = pd.DataFrame(prices, index=dates, columns=tickers)
    pair = run_arm_pair(daily, weekly, adj_open, dates, signal_dates, pos)
    common, D, W = pair["common"], pair["D"], pair["W"]
    boot = bootstrap(D, W, B=1_000, seed=31)
    return {
        "n_common_days": int(len(common)),
        "point_delta_cagr_0bps": float(boot["point_delta_cagr"][0]),
        "ci_0bps": [
            float(boot["ci_lower"][0]),
            float(boot["ci_upper"][0]),
        ],
        "ci_covers_zero_0bps": bool(
            boot["ci_lower"][0] <= 0 <= boot["ci_upper"][0]
        ),
        # At 5.4 bps the null difference is expected to be negative: the
        # daily arm pays far more turnover.  This is the cost differential,
        # not a signal-calibration failure.
        "point_delta_cagr_5p4": float(boot["point_delta_cagr"][1]),
        "ci_5p4": [
            float(boot["ci_lower"][1]),
            float(boot["ci_upper"][1]),
        ],
    }


def cost_accounting():
    dates = pd.Timestamp("2026-01-02") + pd.to_timedelta(np.arange(3), unit="D")
    records = [
        {"ticker": "A", "fwd": 0.01, "exit_date": dates[0]},
        {"ticker": "A", "fwd": 0.02, "exit_date": dates[1]},
        {"ticker": "B", "fwd": 0.03, "exit_date": dates[2]},
    ]
    df = daily_returns(records)
    sub = df[df["cost_index"] == 2].sort_values("date")
    turnover = sub["turnover"].tolist()
    net = sub["net_ret"].tolist()
    holds = [
        {"turnover": 1.0, "gross_ret": 0.01},
        {"turnover": 0.0, "gross_ret": 0.02},
        {"turnover": 2.0, "gross_ret": 0.03},
    ]
    comp = weekly_compounded(holds)["10.0"]
    return {
        "daily_turnover": turnover,
        "daily_net": [float(x) for x in net],
        "daily_expected_net": [0.009, 0.02, 0.028],
        "weekly_compounded_cagr": float(comp["cagr"]),
        "turnover_ok": turnover == [1.0, 0.0, 2.0],
        "net_ok": bool(np.allclose(net, [0.009, 0.02, 0.028])),
    }


def main():
    out = {
        "daily_recovery": daily_recovery(),
        "weekly_recovery": weekly_recovery(),
        "null_calibration": null_calibration(),
        "cost_accounting": cost_accounting(),
    }
    out["passed"] = bool(
        out["daily_recovery"]["mean_ic"] > 0.05
        and out["daily_recovery"]["top1_gross_mean"] > 0
        and out["daily_recovery"]["beta_f1"] > 0
        and out["daily_recovery"]["lookahead_ok"]
        and out["weekly_recovery"]["mean_ic"] > 0.05
        and out["weekly_recovery"]["top1_gross_mean"] > 0
        and out["weekly_recovery"]["beta_f1"] > 0
        and out["weekly_recovery"]["lookahead_ok"]
        and out["null_calibration"]["ci_covers_zero_0bps"]
        and out["cost_accounting"]["turnover_ok"]
        and out["cost_accounting"]["net_ok"]
    )
    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "validation.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    print("VALIDATION", "PASSED" if out["passed"] else "FAILED")


if __name__ == "__main__":
    main()
