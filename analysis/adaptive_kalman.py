"""Self-tuning Kalman filter for pooled cross-sectional dynamic linear regression.

State: beta_t (intercept + features), random walk with scalar process variance q.
Observation: y = X beta + e, scalar observation variance r.

Self-tuning (innovation / covariance matching, Sage-Husa style):
  r_est = mean(e_i^2) - mean(x_i' P^- x_i)          (innovation variance minus feature uncertainty)
  q_est = mean(dbeta^2) - mean(diag(P^- - P_post))  (coefficient correction minus information gain)
  q <- (1-alpha) q + alpha * q_est, clipped to [q_min, q_max]
  r <- (1-alpha) r + alpha * r_est, clipped to [r_min, r_max]
Numerical safeguards: floor/caps, P symmetrisation, jitter in inversions.
"""
from dataclasses import dataclass

import numpy as np
import pandas as pd

ALPHA = 0.05
Q0, R0 = 1e-6, 0.0025
Q_MIN, Q_MAX = 1e-10, 1e-2
R_MIN, R_MAX = 1e-6, 1.0
P0 = 10.0


@dataclass
class KFState:
    beta: np.ndarray
    P: np.ndarray
    q: float
    r: float

    @classmethod
    def initial(cls, n_features: int) -> "KFState":
        d = n_features + 1
        return cls(beta=np.zeros(d), P=np.eye(d) * P0, q=Q0, r=R0)


def _sym(P: np.ndarray) -> np.ndarray:
    return 0.5 * (P + P.T)


def update_week(state: KFState, X: np.ndarray, y: np.ndarray,
                alpha: float = ALPHA) -> tuple[KFState, np.ndarray]:
    """One weekly cross-sectional update with innovation-based self-tuning."""
    d = state.beta.size
    Pt = state.P + state.q * np.eye(d)
    pred = X @ state.beta
    e = y - pred

    # --- observation noise: innovation minus feature uncertainty ---
    xPx = np.einsum("ij,jk,ik->i", X, Pt, X)
    r_est = float(np.mean(e ** 2) - np.mean(xPx))
    r_new = float(np.clip((1 - alpha) * state.r + alpha * max(r_est, R_MIN), R_MIN, R_MAX))

    # --- information-form measurement update ---
    jitter = 1e-9 * np.eye(d)
    A = np.linalg.inv(Pt + jitter)
    A_post = A + (X.T @ X) / r_new
    b = A @ state.beta + (X.T @ y) / r_new
    P_post = _sym(np.linalg.inv(A_post + jitter))
    beta_post = P_post @ b

    # --- process noise: correction covariance minus information gain ---
    dbeta = beta_post - state.beta
    gain_var = float(np.mean(np.diag(Pt - P_post)))
    q_est = float(np.mean(dbeta ** 2) - gain_var)
    q_new = float(np.clip((1 - alpha) * state.q + alpha * max(q_est, Q_MIN), Q_MIN, Q_MAX))

    return KFState(beta=beta_post, P=P_post, q=q_new, r=r_new), pred


def _day_matrix(day: pd.DataFrame, feature_cols: list[str]):
    X = np.column_stack([np.ones(len(day)), day[feature_cols].fillna(0.5).to_numpy(float)])
    y = day["fwd_ret"].to_numpy(float)
    mask = np.isfinite(y)
    X, y = X[mask], y[mask]
    lo, hi = np.quantile(y, [0.01, 0.99])
    return X, np.clip(y, lo, hi)


def replay(df: pd.DataFrame, feature_cols: list[str], prediction_start=None,
           alpha: float = ALPHA):
    """Replay weekly updates. Returns (state, history, predictions).

    predictions are recorded for dates >= prediction_start (or all if None),
    using the state BEFORE that week's update (no lookahead).
    """
    state = KFState.initial(len(feature_cols))
    history, records = [], []
    for s in sorted(df["date"].unique()):
        day = df[df["date"] == s]
        if len(day) < 50:
            continue
        X, y = _day_matrix(day, feature_cols)
        pred = X @ state.beta
        if prediction_start is None or pd.Timestamp(s) >= pd.Timestamp(prediction_start):
            records.append(pd.DataFrame({"date": pd.Timestamp(s),
                                         "ticker": day["ticker"].to_numpy(),
                                         "pred": pred}))
        state, _ = update_week(state, X, y, alpha=alpha)
        history.append({"date": pd.Timestamp(s), "q": state.q, "r": state.r,
                        "mean_abs_e": float(np.mean(np.abs(y - pred)))})
    preds = pd.concat(records, ignore_index=True) if records else pd.DataFrame()
    return state, pd.DataFrame(history), preds


def predict_cross_section(state: KFState, day: pd.DataFrame, feature_cols: list[str]) -> np.ndarray:
    X = np.column_stack([np.ones(len(day)), day[feature_cols].to_numpy(float)])
    return X @ state.beta
