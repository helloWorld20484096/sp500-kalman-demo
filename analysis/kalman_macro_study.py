"""EXPLORATORY macro-conditioned Kalman model: FRED regime interactions with stock features.

Macro series are identical across stocks within a week, so raw macro columns cannot change a
cross-sectional ranking. We use interactions macro_z x (stock_feature - 0.5) so the regime
changes the slope on stock characteristics. Same weekly/Futu backtest as the base KF.
"""
import json
import os

import numpy as np
import pandas as pd

from analysis import config
from analysis.io import save_json
from analysis.sp500_price_features import MODEL_FEATURES
from analysis.adaptive_kalman import replay
from analysis.futu_weekly_kalman_backtest import panel
from analysis.futu_weekly_reg_backtest import (
    CAPITAL_HKD, HOLD_START, HOLD_END, OUTDIR, engine, metrics,
)

MACRO = ["term_spread", "credit_baa", "vix_log", "nfci", "dff_chg",
         "dollar_ret", "oil_ret", "cpi_yoy", "unrate", "indpro_yoy"]
STOCK_X = ["mom_63", "mom_252", "vol_60", "beta_252", "dist_high_252"]


def build_panel():
    f, raw, adj, dates, _ = panel()
    fred = pd.read_parquet(config.DERIVED / "fred_weekly.parquet")
    f = f.merge(fred, on="date", how="left")
    for m in MACRO:
        f[m] = f[m].fillna(0.0)
    for s in STOCK_X:
        f[s] = f[s].fillna(0.5)
    inter = []
    for m in MACRO:
        for s in STOCK_X:
            name = f"{m}__x__{s}"
            f[name] = f[m] * (f[s] - 0.5)
            inter.append(name)
    return f, raw, adj, dates, MODEL_FEATURES + inter


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    f, raw, adj, dates, feature_cols = build_panel()
    print(f"features: base {len(MODEL_FEATURES)} + interactions {len(feature_cols)-len(MODEL_FEATURES)}")
    state, hist, preds = replay(f, feature_cols, prediction_start=HOLD_START)
    hist.to_parquet(OUTDIR / "kalman_macro_qr_history.parquet", index=False)
    print(f"predictions: {len(preds):,} rows, {preds.date.nunique()} weeks")

    results = {"model": "adaptive KF + FRED macro interactions", "capital_hkd": CAPITAL_HKD,
               "macro": MACRO, "stock_interactions": STOCK_X,
               "holdout": [str(HOLD_START.date()), str(HOLD_END.date())],
               "n_features": len(feature_cols)}
    for spread in [0, 10]:
        eq, meta = engine(preds, raw, adj, dates, spread)
        met = metrics(eq)
        key = "futu_fees_only" if spread == 0 else "futu_plus_10bp_spread"
        results[key] = {**met, **meta}
        eq.to_parquet(OUTDIR / f"kalman_macro_equity_{spread}bp.parquet", index=False)
    save_json(OUTDIR / "kalman_macro_results.json", results)
    print(json.dumps({k: v for k, v in results.items() if k.startswith("futu")}, indent=2, default=str))


if __name__ == "__main__":
    main()
