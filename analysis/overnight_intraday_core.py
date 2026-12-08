"""Component replay for the overnight/intraday study.

The panel stores, per feature date ``t``:
- ``f_*``: close-t features (MODEL_FEATURES)
- ``lag1_*``: close-(t-1) features
- ``overnight`` / ``intraday`` / ``combined`` labels
- entry/exit date columns for each component

The replay scores date ``t`` with the chosen feature columns and updates the
state with date ``t-1``'s label, which is observable at the decision time by
construction.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from analysis.adaptive_kalman import KFState, update_week

MIN_NAMES = 50


def _valid(day: pd.DataFrame, feature_cols: list[str], label_col: str):
    y = day[label_col].to_numpy(dtype=float)
    mask = np.isfinite(y)
    sub = day.loc[mask]
    X = np.column_stack(
        [np.ones(len(sub)), sub[feature_cols].fillna(0.5).to_numpy(float)]
    )
    return sub, X, y[mask]


def replay_component(
    panel: pd.DataFrame,
    feature_cols: list[str],
    label_col: str,
    entry_col: str,
    exit_col: str,
    *,
    min_names: int = MIN_NAMES,
):
    """Return (records, score_frame).

    records: one row per decision date with ticker, fwd, entry/exit, score.
    score_frame: date, ticker, score, fwd for the full cross-section.
    """

    dates = sorted(pd.Timestamp(d) for d in panel["date"].unique())
    state = KFState.initial(len(feature_cols))
    records, frames = [], []
    prev = None
    for d in dates:
        day = panel[panel["date"] == d]
        if prev is not None:
            pday = panel[panel["date"] == prev]
            psub, Xp, yp = _valid(pday, feature_cols, label_col)
            if len(yp) >= min_names:
                lo, hi = np.quantile(yp, [0.01, 0.99])
                state = update_week(state, Xp, np.clip(yp, lo, hi))[0]
        sub, X, y = _valid(day, feature_cols, label_col)
        if len(y) < min_names:
            prev = d
            continue
        P_pred = state.P + state.q * np.eye(state.beta.size)
        mu = X @ state.beta
        var = np.maximum(
            np.einsum("ij,jk,ik->i", X, P_pred, X) + state.r, 1e-8
        )
        score = mu / var
        j = int(np.argmax(score))
        row = sub.iloc[j]
        records.append(
            {
                "date": pd.Timestamp(row[exit_col]),
                "signal_date": d,
                "ticker": row["ticker"],
                "fwd": float(y[j]),
                "entry_date": pd.Timestamp(row[entry_col]),
                "exit_date": pd.Timestamp(row[exit_col]),
                "score": float(score[j]),
            }
        )
        frames.append(
            pd.DataFrame(
                {
                    "date": d,
                    "ticker": sub["ticker"].to_numpy(),
                    "score": score,
                    "fwd": y,
                    "sector": sub["sector"].to_numpy()
                    if "sector" in sub.columns
                    else None,
                }
            )
        )
        prev = d
    rec = pd.DataFrame(records)
    frame = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return rec, frame


def rank_ic(frame: pd.DataFrame) -> pd.DataFrame:
    """Daily cross-sectional Spearman IC of score vs fwd."""

    rows = []
    for d, g in frame.groupby("date", sort=True):
        if len(g) < 10:
            continue
        ic = g["score"].corr(g["fwd"], method="spearman")
        rows.append({"date": d, "ic": float(ic), "n": int(len(g))})
    return pd.DataFrame(rows)
