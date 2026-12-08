"""Log10(1+fwd5) target tensor for the log-target study."""
from __future__ import annotations

import numpy as np
import pandas as pd

from analysis import config
from analysis.daily_vs_weekly_kalman_study import (
    RECORD_START,
    build_cross_sections,
)
from analysis.sp500_price_features import MODEL_FEATURES

PRIOR = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"


def load_log_inputs(clip_simple: bool = False):
    weekly = pd.read_parquet(PRIOR / "weekly_panel.parquet")
    fwd = weekly["fwd5"].astype(float)
    if clip_simple:
        lo = fwd.groupby(weekly["date"]).transform(lambda s: s.quantile(0.01))
        hi = fwd.groupby(weekly["date"]).transform(lambda s: s.quantile(0.99))
        fwd = fwd.clip(lo, hi)
    weekly["log_fwd5"] = np.log10(1.0 + fwd)
    by_date = build_cross_sections(weekly, "log_fwd5")
    signal_dates = pd.DatetimeIndex(
        pd.read_parquet(PRIOR / "weekly_signal_dates.parquet")["signal_date"]
    )
    dates = pd.DatetimeIndex(pd.read_parquet(PRIOR / "calendar.parquet")["date"])
    adj_open = pd.read_parquet(PRIOR / "adj_open.parquet")
    return by_date, signal_dates, dates, adj_open


def check() -> dict:
    by_date, signal_dates, dates, adj_open = load_log_inputs()
    lens = np.array([len(v[2]) for v in by_date.values()])
    rec = [d for d in signal_dates if d >= RECORD_START and d in by_date]
    out = {
        "signal_dates": int(len(signal_dates)),
        "cross_sections": int(len(by_date)),
        "recorded_dates": int(len(rec)),
        "features": int(len(MODEL_FEATURES) + 1),
        "min_names": int(lens.min()),
        "max_names": int(lens.max()),
        "first_signal": str(signal_dates[0].date()),
        "last_signal": str(signal_dates[-1].date()),
        "all_finite": bool(all(np.isfinite(v[2]).all() for v in by_date.values())),
    }
    assert out["features"] == 41
    assert out["min_names"] >= 50
    assert out["recorded_dates"] >= 600
    assert out["all_finite"]
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(check(), indent=2))
