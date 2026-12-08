"""Daily log10 Kalman, the remaining-week sum, and the cost-aware switch."""
from __future__ import annotations

import numpy as np
import pandas as pd

from analysis.adaptive_kalman import KFState, update_week
from analysis.daily_vs_weekly_kalman_study import (
    RECORD_START,
    build_cross_sections,
    score_state,
)

Q0, R0, P0 = 1e-6, 0.0025, 10.0
LN10 = np.log(10.0)
Q0L, R0L = Q0 / LN10 ** 2, R0 / LN10 ** 2


def daily_frames(daily: pd.DataFrame, dates: pd.DatetimeIndex):
    daily = daily.copy()
    daily["log_fwd1"] = np.log10(1.0 + daily["fwd1"])
    by = build_cross_sections(daily, "log_fwd1")
    state = KFState(beta=np.zeros(41), P=np.eye(41) * P0, q=Q0L, r=R0L)
    rows = []
    for i, date in enumerate(dates):
        if i >= 1:
            item = by.get(dates[i - 1])
            if item is not None and len(item[2]) >= 50:
                lo, hi = np.quantile(item[2], [0.01, 0.99])
                state, _ = update_week(state, item[1], np.clip(item[2], lo, hi))
        if date < RECORD_START:
            continue
        item = by.get(date)
        if item is None:
            continue
        mu, var, score = score_state(state, item[1])
        rows.append(pd.DataFrame({
            "date": date, "ticker": item[0], "score": score, "mu": mu,
        }))
    return pd.concat(rows, ignore_index=True)


def switch_returns(frames, weekly, dates, pos, adj_open, threshold,
                   cost_bps=5.4, final_exit=True):
    """Name-to-name book with the cost-aware daily switch.

    The weekly top-1 opens the book; at each close, if the daily top-1's
    remaining-week sum beats the current holding's by the threshold, switch at
    the next open. The switch cost is charged on the interval starting at the
    switch open.
    """
    frames = frames.sort_values(["date", "score"], ascending=[True, False])
    by_date = {d: g for d, g in frames.groupby("date")}
    rows = []
    current = None
    turn_at_open = 0.0
    last_date = None
    for k in range(len(weekly)):
        entry = pos[pd.Timestamp(weekly.iloc[k]["entry_date"])]
        if k + 1 < len(weekly):
            next_e = pos[pd.Timestamp(weekly.iloc[k + 1]["entry_date"])]
        else:
            next_e = pos[pd.Timestamp(weekly.iloc[k]["exit_date"])]
        target = weekly.iloc[k]["ticker"]
        if current is None:
            turn_at_open = 1.0
            current = target
        elif current != target:
            turn_at_open = 2.0
            current = target
        else:
            turn_at_open = 0.0
        for d in range(entry, next_e):
            g = by_date.get(dates[d])
            p0 = adj_open.iloc[d].get(current, np.nan)
            p1 = adj_open.iloc[d + 1].get(current, np.nan)
            if np.isfinite(p0) and np.isfinite(p1) and p0 > 0:
                gross = p1 / p0 - 1.0
                net = gross - turn_at_open * cost_bps / 1e4
                rows.append({"date": dates[d + 1], "gross_ret": gross,
                             "turnover": turn_at_open, "net_ret": net,
                             "net_log_ret": float(np.log1p(net))})
            next_turn = 0.0
            if g is not None:
                cur = g.loc[g["ticker"] == current, "mu"]
                top = g.iloc[0]
                if len(cur) and np.isfinite(cur.iloc[0]) and top["ticker"] != current:
                    benefit = (top["mu"] - cur.iloc[0]) * (next_e - d)
                    if benefit > threshold:
                        current = top["ticker"]
                        next_turn = 2.0
            turn_at_open = next_turn
        last_date = dates[next_e] if next_e < len(dates) else dates[-1]
    if final_exit and rows:
        rows[-1]["net_ret"] -= cost_bps / 1e4
        rows[-1]["net_log_ret"] = float(np.log1p(rows[-1]["net_ret"]))
        rows[-1]["turnover"] += 1.0
    return pd.DataFrame(rows).sort_values("date")
