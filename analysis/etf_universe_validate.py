"""Synthetic validation for the pooled stocks+ETFs model."""
from __future__ import annotations

import json

import numpy as np
from scipy import stats

from analysis.adaptive_kalman import KFState, update_week
from analysis.daily_vs_weekly_kalman_study import score_state

Q0, R0, P0 = 1e-6, 0.0025, 10.0
D = 45
OUT = "data/results/2026-12-08-etf-universe/synthetic.json"


def known_signal():
    rng = np.random.default_rng(20261208)
    n = 400
    beta = rng.normal(scale=0.01, size=D)
    beta[0] = 0.001
    state = KFState(beta=np.zeros(D), P=np.eye(D) * P0, q=Q0, r=R0)
    for _ in range(20):
        X = rng.normal(size=(n, D))
        X[:, 0] = 1.0
        y = X @ beta + rng.normal(scale=np.sqrt(R0), size=n)
        state, _ = update_week(state, X, y)
    X = rng.normal(size=(n, D))
    X[:, 0] = 1.0
    mu, var, score = score_state(state, X)
    true_mu = X @ beta
    rho = float(stats.spearmanr(mu, true_mu).statistic)
    top = bool(np.argmax(mu) == np.argmax(true_mu))
    return {"rank_corr": rho, "top1_match": top,
            "pass": bool(rho >= 0.9 and top)}


def etf_placebo():
    rng = np.random.default_rng(20261208)
    T, n_stock, n_etf = 30, 275, 25
    n = n_stock + n_etf
    beta = rng.normal(scale=0.01, size=D)
    beta[0] = 0.001
    beta[41:45] = np.array([0.05, -0.05, 0.03, -0.03])
    Xs, ys = [], []
    for _ in range(T):
        X = rng.normal(size=(n, D))
        X[:, 0] = 1.0
        X[:, 41:45] = 0.0
        cls = rng.integers(0, 4, size=n_etf)
        X[n_stock:, 41 + cls] = 1.0
        Xs.append(X)
        ys.append(X @ beta + rng.normal(scale=np.sqrt(R0), size=n))
    X_test = rng.normal(size=(n, D))
    X_test[:, 0] = 1.0
    X_test[:, 41:45] = 0.0
    cls = rng.integers(0, 4, size=n_etf)
    X_test[n_stock:, 41 + cls] = 1.0
    true_mu = X_test @ beta

    def fit_rank(seq):
        state = KFState(beta=np.zeros(D), P=np.eye(D) * P0, q=Q0, r=R0)
        for X, y in zip(seq, ys):
            state, _ = update_week(state, X, y)
        mu, _, _ = score_state(state, X_test)
        return float(stats.spearmanr(mu[n_stock:], true_mu[n_stock:]).statistic)

    aligned = fit_rank(Xs)
    shifted = []
    for i in range(T):
        X = Xs[i].copy()
        X[n_stock:] = Xs[max(i - 1, 0)][n_stock:]
        shifted.append(X)
    perm = fit_rank(shifted)
    return {"aligned_rank_corr": aligned, "shifted_rank_corr": perm,
            "pass": bool(aligned >= 0.9 and aligned > perm + 0.1)}


def main():
    out = {"known_signal": known_signal(), "etf_placebo": etf_placebo()}
    out["all_pass"] = bool(out["known_signal"]["pass"]
                           and out["etf_placebo"]["pass"])
    import os
    os.makedirs("data/results/2026-12-08-etf-universe", exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))
    print("all_pass:", out["all_pass"])


if __name__ == "__main__":
    main()
