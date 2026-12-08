"""Core estimator for the sector-varying Kalman study.

Four arms share the same weekly cross-sections and no-lookahead timing:

- pooled: one adaptive Kalman filter over all eligible names.
- hierarchical: pooled-30 dynamics plus per-sector posteriors with prior
  ``N(beta_pooled, P_pred + tau2 * I)``; ``tau2`` selected online by
  expanding-window predictive log density.
- separate: one independent adaptive Kalman filter per sector.
- pooled-30: the pooled arm without sector dummies (the hierarchical common
  component).

The module is deliberately data-agnostic; the real panel builder and the
synthetic validator both feed it dicts of cross-sections.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from analysis.adaptive_kalman import KFState, update_week
from analysis.sp500_price_features import PRICE_FEATURES, SECTORS

RECORD_START = pd.Timestamp("2015-01-01")
HOLD_START = pd.Timestamp("2025-11-01")
HOLD_END = pd.Timestamp("2026-11-27")
COSTS = np.array([0.0, 5.4, 10.0, 20.0])
PRIMARY = 1
TAU_GRID = (1e-4, 1e-3, 1e-2, 1e-1, 1.0)
DEFAULT_TAU = 1e-2
MIN_SECTOR_NAMES = 15
MIN_POOLED_NAMES = 50


def _clip(y: np.ndarray) -> np.ndarray:
    lo, hi = np.quantile(y, [0.01, 0.99])
    return np.clip(y, lo, hi)


def _update(state: KFState, X: np.ndarray, y: np.ndarray) -> KFState:
    return update_week(state, X, _clip(y))[0]


@dataclass
class GammaState:
    """Sector deviation from the pooled fit: beta_sector = beta_pooled + gamma."""

    gamma: np.ndarray
    P: np.ndarray


def gamma_update(
    state: GammaState,
    X: np.ndarray,
    resid: np.ndarray,
    P_prior: np.ndarray,
    r: float,
) -> GammaState:
    """Information-form Kalman update on the residual y - X beta_pooled."""

    d = state.gamma.size
    jitter = 1e-9 * np.eye(d)
    A = np.linalg.inv(P_prior + jitter)
    A_post = A + (X.T @ X) / r
    b = A @ state.gamma + (X.T @ resid) / r
    inv = np.linalg.inv(A_post + jitter)
    P_post = 0.5 * (inv + inv.T)
    return GammaState(P_post @ b, P_post)


def section_frame(
    date: pd.Timestamp,
    tickers: np.ndarray,
    X: np.ndarray,
    y: np.ndarray,
    score: np.ndarray,
    entry_date: pd.Timestamp,
    exit_date: pd.Timestamp,
    sector: np.ndarray | None = None,
    **extra,
) -> pd.DataFrame:
    data = {
        "signal_date": date,
        "entry_date": entry_date,
        "exit_date": exit_date,
        "ticker": tickers,
        "score": score,
        "fwd": y,
    }
    if sector is not None:
        data["sector"] = sector
    data.update(extra)
    return pd.DataFrame(data)


def replay_pooled(
    sections: dict,
    signal_dates: pd.DatetimeIndex,
    dates: pd.DatetimeIndex,
    pos: dict,
    feature_cols: list[str],
    *,
    record_start: pd.Timestamp = RECORD_START,
    min_names: int = MIN_POOLED_NAMES,
):
    """Audited no-lookahead pooled replay.

    Returns (score_frame, snapshots, final_state). ``snapshots[k]`` is
    ``(beta, P_pred, q, r)`` before scoring signal date ``k``.
    """

    state = KFState.initial(len(feature_cols))
    next_label = 0
    frames = []
    snapshots = {}
    for k, d in enumerate(signal_dates):
        if pos[d] + 6 >= len(dates):
            break
        entry = dates[pos[d] + 1]
        while next_label < k:
            s = signal_dates[next_label]
            exit_i = pos[s] + 6
            if exit_i >= len(dates):
                break
            if dates[exit_i] > entry:
                break
            item = sections.get(s)
            if item is not None and len(item[2]) >= min_names:
                state = _update(state, item[1], item[2])
            next_label += 1

        P_pred = state.P + state.q * np.eye(state.beta.size)
        snapshots[k] = (state.beta.copy(), P_pred.copy(), state.q, state.r)
        if d < record_start or pos[d] + 6 >= len(dates):
            continue
        item = sections.get(d)
        if item is None or len(item[2]) < min_names:
            continue
        tickers, X, y = item
        mu = X @ state.beta
        var = np.maximum(
            np.einsum("ij,jk,ik->i", X, P_pred, X) + state.r, 1e-8
        )
        frames.append(
            section_frame(
                d, tickers, X, y, mu / var, entry, dates[pos[d] + 6]
            )
        )
    frame = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return frame, snapshots, state


def replay_hier(
    sector_sections: dict,
    signal_dates: pd.DatetimeIndex,
    dates: pd.DatetimeIndex,
    pos: dict,
    pooled_snapshots: dict,
    *,
    tau_grid: tuple[float, ...] = TAU_GRID,
    default_tau: float = DEFAULT_TAU,
    record_start: pd.Timestamp = RECORD_START,
    min_names: int = MIN_SECTOR_NAMES,
    default_weeks: int = 26,
):
    """Hierarchical replay with online tau selection.

    Each sector carries a random-walk deviation ``gamma`` from the pooled
    slopes; the prior is ``N(gamma_prev, P + q I)`` and the observations are
    the residuals ``y - X beta_pooled``. The initial ``P`` is ``tau2 * I``.

    Returns (score_frame, tau_path, log_density_history, final_states,
    final_tau).
    """

    n_features = len(next(iter(pooled_snapshots.values()))[0])
    states = {
        tau: {
            sec: GammaState(np.zeros(n_features), tau * np.eye(n_features))
            for sec in SECTORS
        }
        for tau in tau_grid
    }
    log_density: dict[float, list[float]] = {tau: [] for tau in tau_grid}
    tau_path = []
    frames = []
    next_label = 0
    chosen = default_tau
    for k, d in enumerate(signal_dates):
        if pos[d] + 6 >= len(dates):
            break
        entry = dates[pos[d] + 1]
        while next_label < k:
            s = signal_dates[next_label]
            exit_i = pos[s] + 6
            if exit_i >= len(dates):
                break
            if dates[exit_i] > entry:
                break
            beta0, _P_pred, q, r = pooled_snapshots[next_label]
            label_items = sector_sections.get(s, {})
            for tau in tau_grid:
                for sec, (_tickers, X, y) in label_items.items():
                    if len(y) < min_names:
                        continue
                    state = states[tau][sec]
                    P_prior = state.P + q * np.eye(state.gamma.size)
                    resid = _clip(y) - X @ beta0
                    mu = X @ state.gamma
                    var = np.maximum(
                        np.einsum("ij,jk,ik->i", X, P_prior, X) + r, 1e-12
                    )
                    ll = -0.5 * (
                        np.log(2.0 * np.pi * var) + (resid - mu) ** 2 / var
                    )
                    log_density[tau].extend(ll.tolist())
                    states[tau][sec] = gamma_update(
                        state, X, resid, P_prior, r
                    )
            next_label += 1

        if k < default_weeks or not any(log_density[t] for t in tau_grid):
            chosen = default_tau
        else:
            chosen = max(
                tau_grid,
                key=lambda t: (
                    float(np.mean(log_density[t])),
                    -t,
                ),
            )
        tau_path.append({"signal_date": d, "tau2": chosen})

        if d < record_start or pos[d] + 6 >= len(dates):
            continue
        beta0, P_pred, _q, r = pooled_snapshots[k]
        week_items = sector_sections.get(d, {})
        rows = []
        for sec, (tickers, X, y) in week_items.items():
            if len(tickers) < min_names:
                continue
            beta_s = beta0 + states[chosen][sec].gamma
            mu = X @ beta_s
            var = np.maximum(
                np.einsum("ij,jk,ik->i", X, P_pred, X) + r, 1e-8
            )
            rows.append(
                section_frame(
                    d, tickers, X, y, mu / var, entry, dates[pos[d] + 6],
                    sector=np.full(len(tickers), sec, dtype=object),
                )
            )
        if rows:
            frames.append(pd.concat(rows, ignore_index=True))
    frame = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return frame, tau_path, log_density, states[chosen], chosen


def replay_separate(
    sector_sections: dict,
    signal_dates: pd.DatetimeIndex,
    dates: pd.DatetimeIndex,
    pos: dict,
    feature_cols: list[str],
    *,
    record_start: pd.Timestamp = RECORD_START,
    min_names: int = MIN_SECTOR_NAMES,
):
    """Fully separate per-sector filters, with within-sector percentiles."""

    states = {sec: KFState.initial(len(feature_cols)) for sec in SECTORS}
    frames = []
    next_label = 0
    for k, d in enumerate(signal_dates):
        if pos[d] + 6 >= len(dates):
            break
        entry = dates[pos[d] + 1]
        while next_label < k:
            s = signal_dates[next_label]
            exit_i = pos[s] + 6
            if exit_i >= len(dates):
                break
            if dates[exit_i] > entry:
                break
            for sec, (_tickers, X, y) in sector_sections.get(s, {}).items():
                if len(y) >= min_names:
                    states[sec] = _update(states[sec], X, y)
            next_label += 1

        if d < record_start or pos[d] + 6 >= len(dates):
            continue
        rows = []
        for sec, (tickers, X, y) in sector_sections.get(d, {}).items():
            if len(tickers) < min_names:
                continue
            state = states[sec]
            P_pred = state.P + state.q * np.eye(state.beta.size)
            mu = X @ state.beta
            var = np.maximum(
                np.einsum("ij,jk,ik->i", X, P_pred, X) + state.r, 1e-8
            )
            score = mu / var
            pct = pd.Series(score).rank(pct=True).to_numpy(dtype=float) * 100.0
            rows.append(
                section_frame(
                    d, tickers, X, y, score, entry, dates[pos[d] + 6],
                    sector=np.full(len(tickers), sec, dtype=object),
                    score_pct=pct,
                )
            )
        if rows:
            frames.append(pd.concat(rows, ignore_index=True))
    frame = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return frame, states


def select_topk(frame: pd.DataFrame, k: int, score_col: str = "score") -> list[dict]:
    """One record per signal date with the top-k names and their labels."""

    out = []
    for d, group in frame.groupby("signal_date", sort=True):
        ordered = group.sort_values(
            [score_col, "score"], ascending=[False, False]
        ).head(k)
        if ordered.empty:
            continue
        out.append(
            {
                "signal_date": pd.Timestamp(d),
                "tickers": ordered["ticker"].tolist(),
                "fwd": ordered["fwd"].tolist(),
                "entry_date": pd.Timestamp(ordered["entry_date"].iloc[0]),
                "exit_date": pd.Timestamp(ordered["exit_date"].iloc[0]),
            }
        )
    return out


def top1_records(picks: list[dict]) -> list[dict]:
    return [
        {
            "signal_date": p["signal_date"],
            "ticker": p["tickers"][0],
            "fwd": float(p["fwd"][0]),
            "entry_date": p["entry_date"],
            "exit_date": p["exit_date"],
        }
        for p in picks
    ]
