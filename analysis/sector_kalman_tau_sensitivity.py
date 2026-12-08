"""EXPLORATORY tau sensitivity for the sector-varying Kalman study.

The frozen online rule selected tau2=1e-4 (the grid boundary), so the
registered hierarchical arm is effectively the pooled-30 common component.
This script reruns each pre-specified tau value as a fixed shrinkage to show
the performance trade-off. It is exploratory and cannot justify a switch.
"""
from __future__ import annotations

import json

import pandas as pd

from analysis.ndx_union_kalman_study import weekly_panel
from analysis.sector_kalman_core import (
    HOLD_END,
    HOLD_START,
    RECORD_START,
    TAU_GRID,
    replay_hier,
    replay_pooled,
)
from analysis.sector_kalman_study import (
    OUT,
    PANEL,
    backtest_top1,
    build_sections,
    period_metrics,
)
from analysis.sp500_price_features import PRICE_FEATURES


def main() -> None:
    panel = pd.read_parquet(PANEL)
    _lab, adj, dates = weekly_panel()
    pos = {d: i for i, d in enumerate(dates)}
    signal_dates = pd.DatetimeIndex(sorted(panel["date"].unique()))
    p30_secs, sector_secs = build_sections(panel, PRICE_FEATURES, True)
    _frame, snaps, _ = replay_pooled(
        p30_secs, signal_dates, dates, pos, PRICE_FEATURES,
        record_start=RECORD_START,
    )

    res = {}
    for tau in TAU_GRID:
        frame, _path, _logs, _states, chosen = replay_hier(
            sector_secs,
            signal_dates,
            dates,
            pos,
            snaps,
            tau_grid=(tau,),
            default_tau=tau,
            record_start=RECORD_START,
        )
        ret, _holds = backtest_top1(frame, adj, dates, pos)
        full, _ = period_metrics(ret, RECORD_START, HOLD_END)
        hold, _ = period_metrics(ret, HOLD_START, HOLD_END)
        res[str(tau)] = {
            "chosen": chosen,
            "full": full["5.4"],
            "holdout": hold["5.4"],
        }
        print(
            f"tau2={tau:<8} full CAGR {full['5.4']['cagr']:.4f} "
            f"SR {full['5.4']['sharpe']:.3f} | hold CAGR "
            f"{hold['5.4']['cagr']:.4f} SR {hold['5.4']['sharpe']:.3f}",
            flush=True,
        )
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "tau_sensitivity.json").write_text(
        json.dumps(res, indent=2, default=str), encoding="utf-8"
    )
    print(f"wrote {OUT / 'tau_sensitivity.json'}")


if __name__ == "__main__":
    main()
