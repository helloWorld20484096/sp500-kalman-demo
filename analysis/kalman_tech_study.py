"""EXPLORATORY technical-indicator extension of the self-tuning Kalman model.

Adds 10 compact indicators, reports redundancy vs existing features and univariate IC,
then runs one controlled base-vs-tech comparison on the same weekly/Futu holdout.
"""
import json
import math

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
from analysis.technical_features import TECH


def _ic(df, col):
    m = df[["date", col, "fwd_ret"]].dropna()
    ics = (m.groupby("date").apply(lambda g: g[col].corr(g["fwd_ret"], method="spearman"),
                                   include_groups=False).dropna())
    n = len(ics)
    if n == 0:
        return float("nan"), float("nan")
    mean = float(ics.mean()); x = ics.to_numpy(); lag = 5
    var = np.var(x, ddof=1)
    for l in range(1, min(lag, n - 1) + 1):
        var += 2 * (1 - l / (lag + 1)) * np.cov(x[l:], x[:-l], ddof=1)[0, 1]
    return mean, float(mean / math.sqrt(max(var, 1e-18) / n))


def main():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    f, raw, adj, dates, _ = panel()
    tech = pd.read_parquet(config.DERIVED / "tech_weekly.parquet")
    df = f.merge(tech, on=["date", "ticker"], how="left")
    for c in TECH:
        df[c] = df[c].fillna(0.5)

    # redundancy + univariate IC
    diag = []
    sample = df.dropna(subset=["fwd_ret"]).sample(min(200_000, len(df)), random_state=config.SEED)
    for c in TECH:
        corr = sample[[c] + MODEL_FEATURES].corr(method="spearman")[c].drop(c)
        ic, t = _ic(df, c)
        diag.append({"feature": c, "max_abs_corr_existing": float(corr.abs().max()),
                     "argmax_corr": (str(corr.abs().idxmax()) if corr.abs().notna().any() else None),
                     "univariate_ic": ic, "hac_t": t})
    print("diagnostics:")
    for d in diag:
        print(f"  {d['feature']}: corr={d['max_abs_corr_existing']:.2f} ({d['argmax_corr']}), "
              f"IC={d['univariate_ic']:.4f} (t={d['hac_t']:.2f})")

    feature_cols = MODEL_FEATURES + TECH
    state, hist, preds = replay(df, feature_cols, prediction_start=HOLD_START)
    hist.to_parquet(OUTDIR / "kalman_tech_qr_history.parquet", index=False)
    results = {"model": "adaptive KF + 10 technical indicators", "capital_hkd": CAPITAL_HKD,
               "features": TECH, "diagnostics": diag,
               "holdout": [str(HOLD_START.date()), str(HOLD_END.date())],
               "n_features": len(feature_cols)}
    for spread in [0, 10]:
        eq, meta = engine(preds, raw, adj, dates, spread)
        met = metrics(eq)
        key = "futu_fees_only" if spread == 0 else "futu_plus_10bp_spread"
        results[key] = {**met, **meta}
        eq.to_parquet(OUTDIR / f"kalman_tech_equity_{spread}bp.parquet", index=False)
    save_json(OUTDIR / "kalman_tech_results.json", results)
    print(json.dumps({k: v for k, v in results.items() if k.startswith("futu")}, indent=2, default=str))


if __name__ == "__main__":
    main()
