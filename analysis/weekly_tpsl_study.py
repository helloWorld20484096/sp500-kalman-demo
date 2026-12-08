"""Close-based stop-loss on the weekly Kalman top-1.

Signal: the audited ``weekly_predictions.parquet`` (top-1 with mu and var).
Stop: SL = entry_adj_open * (1 + mu - z*sqrt(var)), triggered on the daily
adjusted close, exit at the next adjusted open, cash to the next weekly entry.
Daily-marked open-to-open ledger; 5.4 bps per side.

``--synthetic`` runs hand-checkable path validations and exits.
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from analysis.daily_vs_weekly_kalman_study import (
    COSTS,
    PRIMARY,
    arm_metrics,
    bootstrap,
    hac_se,
)
from analysis import config

OUT = config.REPO / "data" / "results" / "2026-12-08-dynamic-tpsl"
PRIOR = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
SIGNALS = PRIOR / "weekly_predictions.parquet"
ADJ_OPEN = PRIOR / "adj_open.parquet"
ADJ_CLOSE = PRIOR / "adj_close.parquet"
CAL = PRIOR / "calendar.parquet"
WEEKLY = PRIOR / "weekly_returns.parquet"
SEED = 20261208
B = 10_000
MEAN_BLOCK = 10
FULL_START = pd.Timestamp("2015-01-01")
HOLD_START = pd.Timestamp("2025-11-01")
END = pd.Timestamp("2026-11-27")


def load_inputs():
    sig = pd.read_parquet(SIGNALS).sort_values("signal_date").reset_index(drop=True)
    sig["sigma"] = np.sqrt(sig["var"].astype(float))
    ao = pd.read_parquet(ADJ_OPEN)
    ac = pd.read_parquet(ADJ_CLOSE)
    dates = pd.DatetimeIndex(pd.read_parquet(CAL)["date"])
    return sig, ao, ac, dates


def stop_ledger(sig: pd.DataFrame, ao: pd.DataFrame, ac: pd.DataFrame,
                dates: pd.DatetimeIndex, z: float = 1.5):
    """Daily open-to-open gross/turnover ledger for the stop arm."""

    pos_idx = {d: i for i, d in enumerate(dates)}
    n = len(dates)
    gross = np.zeros(n)
    turn = np.zeros(n)
    held = np.zeros(n, dtype=bool)
    position = None
    stopped = False

    def price(frame, i, ticker):
        try:
            v = float(frame.iloc[i][ticker])
        except (KeyError, IndexError):
            return np.nan
        return v if np.isfinite(v) else np.nan

    for k in range(len(sig)):
        row = sig.iloc[k]
        e = pos_idx[pd.Timestamp(row["entry_date"])]
        if k + 1 < len(sig):
            next_e = pos_idx[pd.Timestamp(sig.iloc[k + 1]["entry_date"])]
        else:
            next_e = pos_idx[pd.Timestamp(row["exit_date"])]
        ticker = row["ticker"]
        level = float(row["mu"]) - z * float(row["sigma"])

        if position is not None and not stopped:
            if position["ticker"] != ticker:
                turn[e] += 1.0  # sell old
                position = None
            else:
                px = price(ao, e, position["ticker"])
                if np.isfinite(px):
                    position["sl"] = px * (1.0 + level)
                # hold through; no trade
        if position is None:
            px = price(ao, e, ticker)
            if not np.isfinite(px):
                continue
            turn[e] += 1.0  # buy new
            position = {"ticker": ticker, "sl": px * (1.0 + level)}
            stopped = False

        for d in range(e, next_e):
            if position is None or stopped:
                gross[d] = 0.0
                continue
            t = position["ticker"]
            p0 = price(ao, d, t)
            p1 = price(ao, d + 1, t)
            c0 = price(ac, d, t)
            if not (np.isfinite(p0) and np.isfinite(p1) and np.isfinite(c0) and p0 > 0):
                gross[d] = 0.0
                continue
            gross[d] = p1 / p0 - 1.0
            held[d] = True
            if c0 <= position["sl"]:
                turn[d + 1] += 1.0  # sell at next open
                position = None
                stopped = True

    if position is not None and not stopped:
        last_e = pos_idx[pd.Timestamp(sig.iloc[-1]["exit_date"])]
        turn[last_e] += 1.0
    # A turnover on the final calendar day has no following interval; charge
    # it on the last held interval so the final exit cost is not lost.
    if len(turn) >= 2 and turn[-1] != 0.0:
        turn[-2] += turn[-1]
        turn[-1] = 0.0

    ledger = pd.DataFrame(
        {"date": dates[1:], "gross_ret": gross[:-1], "turnover": turn[:-1],
         "held": held[:-1]}
    )
    return ledger


def net_frame(ledger: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for ci, bps in enumerate(COSTS):
        net = ledger["gross_ret"].to_numpy(float) - ledger["turnover"].to_numpy(float) * bps / 1e4
        rows.append(
            pd.DataFrame(
                {
                    "date": ledger["date"].to_numpy(),
                    "cost_index": ci,
                    "cost_bps": bps,
                    "gross_ret": ledger["gross_ret"].to_numpy(float),
                    "turnover": ledger["turnover"].to_numpy(float),
                    "net_ret": net,
                    "net_log_ret": np.log1p(net),
                }
            )
        )
    return pd.concat(rows, ignore_index=True)


def metrics_period(df: pd.DataFrame, start, end):
    sub = df[(df["date"] >= start) & (df["date"] <= end)]
    return arm_metrics(sub, sub["date"].unique(), COSTS)


def align(stop_net: pd.DataFrame, wk: pd.DataFrame, start, end):
    a = stop_net[(stop_net["date"] >= start) & (stop_net["date"] <= end)].pivot(
        index="date", columns="cost_index", values="net_log_ret"
    ).sort_index()
    b = wk[(wk["date"] >= start) & (wk["date"] <= end)].pivot(
        index="date", columns="cost_index", values="net_log_ret"
    ).sort_index()
    common = a.index.intersection(b.index).sort_values()
    return a.loc[common].to_numpy(float), b.loc[common].to_numpy(float)


def boot(stop_net, wk, start, end):
    A, Bm = align(stop_net, wk, start, end)
    return bootstrap(A, Bm, COSTS, B=B, mean_block=MEAN_BLOCK, seed=SEED)


def synthetic_check() -> None:
    dates = pd.bdate_range("2020-01-06", periods=16)
    # three weekly entries: day 0, 5, 10; last exit day 15
    sig = pd.DataFrame(
        {
            "signal_date": [dates[0] - pd.Timedelta(days=3)] * 3,
            "ticker": ["AAA", "BBB", "CCC"],
            "mu": [0.02, 0.02, 0.02],
            "sigma": [0.03, 0.03, 0.03],
            "entry_date": [dates[0], dates[5], dates[10]],
            "exit_date": [dates[15]] * 3,
        }
    )
    level = 0.02 - 1.5 * 0.03  # -0.025
    # Path A: rising prices, no stop
    ao_a = pd.DataFrame(
        {
            "AAA": np.linspace(100, 110, 16),
            "BBB": np.linspace(100, 108, 16),
            "CCC": np.linspace(100, 106, 16),
        },
        index=dates,
    )
    ac_a = ao_a.copy()
    led_a = stop_ledger(sig, ao_a, ac_a, dates)
    turn = dict(zip(led_a["date"], led_a["turnover"]))
    assert turn[dates[1]] == 1.0, "entry buy missing"
    assert turn[dates[6]] == 2.0, "switch not charged"
    assert turn[dates[11]] == 2.0, "switch not charged"
    assert turn[dates[15]] == 1.0, "final exit missing"
    assert led_a["gross_ret"].iloc[0] > 0.0

    # Path B: AAA closes below SL on day 2, exits day 3 open; cash to day 5
    ao_b = ao_a.copy()
    ac_b = ac_a.copy()
    sl = 100 * (1 + level)
    ac_b.loc[dates[2], "AAA"] = sl - 0.1
    led_b = stop_ledger(sig, ao_b, ac_b, dates)
    tb = dict(zip(led_b["date"], led_b["turnover"]))
    assert tb[dates[4]] == 1.0, "stop exit not charged at next open"
    # days 3,4 (intervals ending dates 4,5) are cash after the exit
    cash = led_b.set_index("date").loc[dates[5], "held"]
    assert not bool(cash), "expected cash before the next entry"
    assert led_b.set_index("date").loc[dates[3], "gross_ret"] != 0

    # Path C: gap below SL at the exit open: the gap is in the open-to-open return
    ao_c = ao_a.copy()
    ac_c = ac_a.copy()
    ac_c.loc[dates[2], "AAA"] = sl - 0.1
    ao_c.loc[dates[3], "AAA"] = ao_c.loc[dates[2], "AAA"] * 0.5
    led_c = stop_ledger(sig, ao_c, ac_c, dates)
    g = led_c.set_index("date").loc[dates[3], "gross_ret"]
    assert g < -0.4, "gap not realized in the exit open"

    # Path D: same ticker all weeks: hold-through, no weekly round trip
    sig_d = sig.copy()
    sig_d["ticker"] = "AAA"
    led_d = stop_ledger(sig_d, ao_a, ac_a, dates)
    td = dict(zip(led_d["date"], led_d["turnover"]))
    assert td[dates[6]] == 0.0 and td[dates[11]] == 0.0, "hold-through traded"
    assert td[dates[1]] == 1.0 and td[dates[15]] == 1.0

    print("synthetic stop checks: PASS")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    if args.synthetic:
        synthetic_check()
        return
    sig, ao, ac, dates = load_inputs()
    wk = pd.read_parquet(WEEKLY)
    z = 1.5
    ledger = stop_ledger(sig, ao, ac, dates, z=z)
    stop_net = net_frame(ledger)
    wk_full = metrics_period(wk, FULL_START, END)
    wk_hold = metrics_period(wk, HOLD_START, END)
    stop_full = metrics_period(stop_net, FULL_START, END)
    stop_hold = metrics_period(stop_net, HOLD_START, END)
    bf = boot(stop_net, wk, FULL_START, END)
    bh = boot(stop_net, wk, HOLD_START, END)
    checks = {
        "sharpe_or_mdd_full": bool(
            stop_full["5.4"]["sharpe"] >= wk_full["5.4"]["sharpe"] + 0.05
            or stop_full["5.4"]["max_dd"] >= wk_full["5.4"]["max_dd"] + 0.05
        ),
        "cagr_tolerance_full": bool(
            stop_full["5.4"]["cagr"] >= wk_full["5.4"]["cagr"] - 0.05
        ),
        "sharpe_or_mdd_hold": bool(
            stop_hold["5.4"]["sharpe"] >= wk_hold["5.4"]["sharpe"] + 0.05
            or stop_hold["5.4"]["max_dd"] >= wk_hold["5.4"]["max_dd"] + 0.05
        ),
        "cagr_tolerance_hold": bool(
            stop_hold["5.4"]["cagr"] >= wk_hold["5.4"]["cagr"] - 0.05
        ),
    }
    result = {
        "z": z,
        "stop_full": stop_full,
        "stop_holdout": stop_hold,
        "weekly_full": wk_full,
        "weekly_holdout": wk_hold,
        "bootstrap_full": bf,
        "bootstrap_holdout": bh,
        "checks": checks,
        "adoptable": bool(all(checks.values())),
        "ledger": {
            "held_days": int(ledger["held"].sum()),
            "cash_days": int((~ledger["held"]).sum()),
            "stop_exits": int((ledger["turnover"] == 1.0).sum()),
        },
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "results_z1.5.json").write_text(
        json.dumps(result, indent=2, default=str), encoding="utf-8"
    )
    ledger.to_parquet(OUT / "ledger_z1.5.parquet", index=False)
    print(json.dumps(checks, indent=2))
    print("stop full:", stop_full["5.4"])
    print("weekly full:", wk_full["5.4"])
    print("adoptable:", result["adoptable"])


if __name__ == "__main__":
    main()
