"""FRED macro x stock interactions for the weekly cross-sectional model.

Each macro series is z-scored on an expanding window through the prior week
(minimum 52 weeks), then interacted with the centered stock characteristic:
``z_macro * (stock - 0.5)``. Final-vintage FRED with the builder's
publication lags; revisions are not modeled.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from analysis import config
from analysis.daily_vs_weekly_kalman_study import RECORD_START
from analysis.sp500_price_features import MODEL_FEATURES

PRIOR = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
FRED = config.DERIVED / "fred_weekly.parquet"

MACRO = ["term_spread", "term_3m", "credit_baa", "vix_log", "nfci", "dff_chg",
         "dgs10_chg", "dollar_ret", "oil_ret", "cpi_yoy", "unrate",
         "indpro_yoy", "umich", "claims_chg", "walcl_yoy", "payrolls_yoy"]
STOCK_X = ["mom_63", "mom_252", "vol_60", "beta_252", "dist_high_252"]
INTERACTIONS = [f"{m}__x__{s}" for m in MACRO for s in STOCK_X]
FEATURES = MODEL_FEATURES + INTERACTIONS
MIN_HISTORY = 52


def macro_z(fred: pd.DataFrame) -> pd.DataFrame:
    fred = fred.sort_values("date").reset_index(drop=True)
    out = pd.DataFrame({"date": fred["date"]})
    for m in MACRO:
        s = fred[m].astype(float)
        mean = s.expanding(min_periods=MIN_HISTORY).mean().shift(1)
        std = s.expanding(min_periods=MIN_HISTORY).std().shift(1)
        out[m] = (s - mean) / std.replace(0.0, np.nan)
    return out


def build_panel(clip_simple: bool = False) -> pd.DataFrame:
    weekly = pd.read_parquet(PRIOR / "weekly_panel.parquet")
    fred = pd.read_parquet(FRED)
    z = macro_z(fred)
    weekly = weekly.merge(z, on="date", how="left")
    for s in STOCK_X:
        weekly[s] = weekly[s].fillna(0.5)
    for m in MACRO:
        for s in STOCK_X:
            weekly[f"{m}__x__{s}"] = weekly[m] * (weekly[s] - 0.5)
    weekly[INTERACTIONS] = weekly[INTERACTIONS].fillna(0.0)
    return weekly


def build_cross_sections(panel: pd.DataFrame, label_col: str = "fwd5",
                         interactions=None):
    inter_cols = INTERACTIONS if interactions is None else list(interactions)
    out = {}
    for date, g in panel.groupby("date", sort=True):
        g = g[np.isfinite(g[label_col])]
        if len(g) < 50:
            continue
        base = g[MODEL_FEATURES].fillna(0.5).to_numpy(float)
        inter = g[inter_cols].fillna(0.0).to_numpy(float)
        X = np.column_stack([np.ones(len(g)), base, inter])
        y = g[label_col].to_numpy(float)
        out[pd.Timestamp(date)] = (g["ticker"].to_numpy(), X, y)
    return out


def load_inputs():
    panel = build_panel()
    by = build_cross_sections(panel, "fwd5")
    signal_dates = pd.DatetimeIndex(
        pd.read_parquet(PRIOR / "weekly_signal_dates.parquet")["signal_date"])
    dates = pd.DatetimeIndex(pd.read_parquet(PRIOR / "calendar.parquet")["date"])
    adj_open = pd.read_parquet(PRIOR / "adj_open.parquet")
    return by, signal_dates, dates, adj_open, panel


def check() -> dict:
    by, sd, dates, adj, panel = load_inputs()
    lens = np.array([len(v[2]) for v in by.values()])
    rec = [d for d in sd if d >= RECORD_START and d in by]
    out = {
        "cross_sections": int(len(by)),
        "recorded_dates": int(len(rec)),
        "features": int(by[rec[0]][1].shape[1]),
        "interactions": len(INTERACTIONS),
        "min_names": int(lens.min()),
        "max_names": int(lens.max()),
        "all_finite": bool(all(np.isfinite(v[1]).all() for v in by.values())),
        "first_signal": str(sd[0].date()),
        "last_signal": str(sd[-1].date()),
    }
    assert out["features"] == 121
    assert out["interactions"] == 80
    assert out["min_names"] >= 50
    assert out["recorded_dates"] >= 600
    assert out["all_finite"]
    return out


def no_lookahead_check():
    """Perturbing future FRED values must not change earlier z-scores."""
    fred = pd.read_parquet(FRED).sort_values("date").reset_index(drop=True)
    base = macro_z(fred)
    perturbed = fred.copy()
    cut = len(perturbed) // 2
    for m in MACRO:
        perturbed.loc[cut:, m] = perturbed.loc[cut:, m] * 10.0 + 1.0
    alt = macro_z(perturbed)
    diff = (base.iloc[:cut][MACRO] - alt.iloc[:cut][MACRO]).abs().max().max()
    return {"max_abs_z_diff_before_cut": float(diff), "pass": bool(diff < 1e-12)}


if __name__ == "__main__":
    import json
    print(json.dumps(check(), indent=2))
    print(json.dumps(no_lookahead_check(), indent=2))
