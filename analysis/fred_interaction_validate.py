"""Synthetic validation for the FRED-interaction pipeline."""
from __future__ import annotations

import json

import numpy as np
from scipy import stats

from analysis.adaptive_kalman import KFState, update_week
from analysis.daily_vs_weekly_kalman_study import score_state
from analysis.fred_interaction_data import no_lookahead_check

Q0, R0, P0 = 1e-6, 0.0025, 10.0
D = 121
OUT = "data/results/2026-12-08-fred-interactions/synthetic.json"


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


def alignment_placebo():
    """Macro-aligned interactions must beat date-permuted interactions."""
    rng = np.random.default_rng(20261208)
    T, n, d = 40, 250, D
    beta = rng.normal(scale=0.01, size=d)
    beta[0] = 0.001
    beta[-80:] = rng.normal(scale=0.03, size=80)  # interaction block drives the signal
    Xs, ys = [], []
    for t in range(T):
        X = rng.normal(size=(n, d))
        X[:, 0] = 1.0
        X[:, 41:] = rng.normal(size=(n, 80)) * rng.normal(size=80)
        Xs.append(X)
        ys.append(X @ beta + rng.normal(scale=np.sqrt(R0), size=n))
    X_test = rng.normal(size=(n, d))
    X_test[:, 0] = 1.0
    X_test[:, 41:] = rng.normal(size=(n, 80)) * rng.normal(size=80)
    true_mu = X_test @ beta

    def fit_rank(X_list):
        state = KFState(beta=np.zeros(d), P=np.eye(d) * P0, q=Q0, r=R0)
        for X, y in zip(X_list, ys):
            state, _ = update_week(state, X, y)
        mu, _, _ = score_state(state, X_test)
        return float(stats.spearmanr(mu, true_mu).statistic)

    aligned = fit_rank(Xs)
    perm = list(range(T))
    rng.shuffle(perm)
    permuted = fit_rank([Xs[i] for i in perm])
    return {"aligned_rank_corr": aligned, "permuted_rank_corr": permuted,
            "pass": bool(aligned >= 0.9 and aligned > permuted + 0.1)}


def main():
    out = {
        "no_lookahead": no_lookahead_check(),
        "known_signal": known_signal(),
        "alignment_placebo": alignment_placebo(),
    }
    out["all_pass"] = bool(
        out["no_lookahead"]["pass"] and out["known_signal"]["pass"]
        and out["alignment_placebo"]["pass"])
    import os
    os.makedirs("data/results/2026-12-08-fred-interactions", exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))
    print("all_pass:", out["all_pass"])


if __name__ == "__main__":
    main()
