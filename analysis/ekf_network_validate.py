"""Validation for the EKF-trained network core."""
from __future__ import annotations

import json

import numpy as np
from scipy import stats

from analysis.adaptive_kalman import KFState, update_week, P0, Q0, R0
from analysis.ekf_network_core import (
    D,
    HID,
    P,
    ekf_step,
    forward_jac,
    init_theta,
    initial_state,
)

OUT = "data/results/2026-12-08-ekf-network/synthetic.json"


def jac_check(seed=20261208):
    rng = np.random.default_rng(seed)
    theta = init_theta(seed)
    X = rng.normal(size=(20, D))
    _, J = forward_jac(theta, X)
    eps = 1e-6
    Jn = np.empty_like(J)
    for k in range(theta.size):
        tp = theta.copy(); tp[k] += eps
        tm = theta.copy(); tm[k] -= eps
        yp, _ = forward_jac(tp, X)
        ym, _ = forward_jac(tm, X)
        Jn[:, k] = (yp - ym) / (2 * eps)
    abs_err = float(np.max(np.abs(J - Jn)))
    return {"max_abs_err": abs_err, "pass": bool(abs_err < 1e-5)}


def linear_check(seed=20261208):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(80, D))
    y = X @ rng.normal(scale=0.05, size=D) + rng.normal(scale=0.05, size=80)
    X41 = np.column_stack([np.ones(len(X)), X])
    state = KFState(beta=np.zeros(D + 1), P=np.eye(D + 1) * P0, q=Q0, r=R0)
    state, _ = update_week(state, X41, y)
    theta, Pmat, q, r = initial_state(linear=True, seed=seed)
    out = ekf_step(theta, Pmat, q, r, X, y, linear=True)
    perm = np.r_[D, np.arange(D)]  # prior intercept first; EKF bias last
    beta_eq = np.r_[out["theta"][D], out["theta"][:D]]
    P_eq = out["P"][np.ix_(perm, perm)]
    return {
        "d_theta": float(np.max(np.abs(state.beta - beta_eq))),
        "d_P": float(np.max(np.abs(state.P - P_eq))),
        "d_q": float(abs(state.q - out["q"])),
        "d_r": float(abs(state.r - out["r"])),
        "pass": bool(
            np.max(np.abs(state.beta - beta_eq)) < 1e-6
            and np.max(np.abs(state.P - P_eq)) < 1e-4
            and abs(state.q - out["q"]) < 1e-8
            and abs(state.r - out["r"]) < 1e-8
        ),
    }


def nonlinear_check(seed=20261208, T=50, n=300):
    rng = np.random.default_rng(seed)
    b = rng.normal(size=D)
    phi = rng.normal(scale=0.05, size=D)
    theta, Pmat, q, r = initial_state()
    nis = []
    innov_mean = []
    for _ in range(T):
        X = rng.normal(size=(n, D))
        y = 2.0 * np.tanh(X @ phi) + rng.normal(scale=0.05, size=n)
        out = ekf_step(theta, Pmat, q, r, X, y)
        theta, Pmat, q, r = out["theta"], out["P"], out["q"], out["r"]
        e = out["innov"]
        nis.append(float(e @ np.linalg.solve(out["S"], e) / n))
        innov_mean.append(float(np.mean(e)))
    X = rng.normal(size=(n, D))
    y_true = 2.0 * np.tanh(X @ phi)
    yhat, _ = forward_jac(theta, X)
    rho = float(stats.spearmanr(yhat, y_true).statistic)
    top = bool(np.argmax(yhat) == np.argmax(y_true))
    ac = float(np.corrcoef(innov_mean[:-1], innov_mean[1:])[0, 1])
    return {
        "rank_corr": rho, "top1_match": top,
        "nis_mean": float(np.mean(nis)),
        "innov_mean_autocorr": ac,
        "pass": bool(rho >= 0.9 and top and 0.5 < np.mean(nis) < 2.0),
    }


def main():
    out = {"jacobian": jac_check(), "linear_kalman": linear_check(),
           "nonlinear": nonlinear_check()}
    out["all_pass"] = all(v["pass"] for v in out.values())
    import os
    os.makedirs("data/results/2026-12-08-ekf-network", exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))
    print("all_pass:", out["all_pass"])


if __name__ == "__main__":
    main()
