"""Small MLP trained by an extended Kalman filter (weights as the state)."""
from __future__ import annotations

import numpy as np

from analysis.adaptive_kalman import ALPHA, Q0, R0, Q_MIN, Q_MAX, R_MIN, R_MAX, P0

HID = 8
D = 40
P = D * HID + HID + HID + 1  # 337
SEED = 20261208


def init_theta(seed: int = SEED) -> np.ndarray:
    rng = np.random.default_rng(seed)
    W1 = rng.normal(0.0, np.sqrt(1.0 / D), (HID, D))
    b1 = np.zeros(HID)
    w2 = rng.normal(0.0, np.sqrt(1.0 / HID), HID)
    b2 = np.zeros(1)
    return np.concatenate([W1.ravel(), b1, w2, b2])


def unpack(theta):
    W1 = theta[:D * HID].reshape(HID, D)
    b1 = theta[D * HID:D * HID + HID]
    w2 = theta[D * HID + HID:D * HID + 2 * HID]
    b2 = theta[-1]
    return W1, b1, w2, b2


def forward_jac(theta, X, linear=False):
    n = len(X)
    if linear:
        w = theta[:D]
        b = theta[D]
        y = X @ w + b
        J = np.empty((n, D + 1))
        J[:, :D] = X
        J[:, D] = 1.0
        return y, J
    W1, b1, w2, b2 = unpack(theta)
    h = np.tanh(X @ W1.T + b1)
    y = h @ w2 + b2
    d = 1.0 - h * h
    J = np.empty((n, P))
    J[:, :D * HID] = (d[:, :, None] * w2[None, :, None]
                      * X[:, None, :]).reshape(n, D * HID)
    J[:, D * HID:D * HID + HID] = d * w2
    J[:, D * HID + HID:D * HID + 2 * HID] = h
    J[:, -1] = 1.0
    return y, J


def ekf_step(theta, Pmat, q, r, X, y, alpha=ALPHA, linear=False):
    yhat, J = forward_jac(theta, X, linear=linear)
    n = len(y)
    p = theta.size
    Pt = Pmat + q * np.eye(p)
    JP = J @ Pt  # (n, p)
    S = JP @ J.T + r * np.eye(n)
    e = y - yhat
    K = np.linalg.solve(S, JP).T  # Pt J' S^-1
    theta_new = theta + K @ e
    I_KJ = np.eye(p) - K @ J
    P_new = I_KJ @ Pt @ I_KJ.T + (K * r) @ K.T
    P_new = 0.5 * (P_new + P_new.T)
    xpx = np.einsum("ij,ij->i", JP, J)
    r_est = float(np.mean(e * e) - np.mean(xpx))
    q_est = float(np.mean((theta_new - theta) ** 2)
                  - np.mean(np.diag(Pt - P_new)))
    r_new = float(np.clip((1 - alpha) * r + alpha * max(r_est, R_MIN),
                          R_MIN, R_MAX))
    q_new = float(np.clip((1 - alpha) * q + alpha * max(q_est, Q_MIN),
                          Q_MIN, Q_MAX))
    pred_var = np.maximum(xpx + r, 1e-10)
    return {
        "theta": theta_new, "P": P_new, "q": q_new, "r": r_new,
        "yhat": yhat, "var": pred_var, "score": yhat / pred_var,
        "innov": e, "S": S, "J": J, "Pt": Pt,
    }


def initial_state(linear=False, seed=SEED):
    p = D + 1 if linear else P
    theta = np.zeros(p) if linear else init_theta(seed)
    return theta, np.eye(p) * P0, Q0, R0


def predict(theta, Pmat, q, r, X, linear=False):
    """Prediction before the update: yhat, predictive variance, and score."""
    yhat, J = forward_jac(theta, X, linear=linear)
    Pt = Pmat + q * np.eye(theta.size)
    xpx = np.einsum("ij,ij->i", J @ Pt, J)
    var = np.maximum(xpx + r, 1e-10)
    return yhat, var, yhat / var, J, Pt
