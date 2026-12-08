"""Synthetic validation for the log10 target and lognormal decision."""
from __future__ import annotations

import json

import numpy as np
from scipy import stats

from analysis.adaptive_kalman import KFState, update_week
from analysis.daily_vs_weekly_kalman_study import score_state
from analysis.sp500_price_features import MODEL_FEATURES

Q0, R0, P0 = 1e-6, 0.0025, 10.0
LN10 = np.log(10.0)
Q0L, R0L = Q0 / LN10 ** 2, R0 / LN10 ** 2
OUT = "data/results/2026-12-08-log10-target/synthetic.json"


def lognormal_checks():
    rng = np.random.default_rng(20261208)
    n = 1_000_000
    mu, s = 0.002, 0.02
    x = rng.normal(mu, s, n)
    r = 10.0 ** x - 1.0
    e_mean = 10.0 ** (mu + 0.5 * LN10 * s ** 2)
    e_var = (10.0 ** (LN10 * s ** 2) - 1.0) * 10.0 ** (2 * mu + LN10 * s ** 2)
    checks = {
        "mean_relerr": float(abs((r.mean() + 1.0) - e_mean) / e_mean),
        "var_relerr": float(abs(r.var() - e_var) / e_var),
    }
    # net (E-1)/Var is increasing affine in mu/sigma^2 for small s
    mu_grid = np.linspace(-0.01, 0.03, 50)
    s_grid = np.full_like(mu_grid, 0.01)
    e = 10.0 ** (mu_grid + 0.5 * LN10 * s_grid ** 2)
    v = (10.0 ** (LN10 * s_grid ** 2) - 1.0) * 10.0 ** (
        2 * mu_grid + LN10 * s_grid ** 2)
    net = (e - 1.0) / v
    kelly = mu_grid / s_grid ** 2
    slope, intercept = np.polyfit(kelly, net, 1)
    checks["net_affine_slope"] = float(slope)
    checks["net_affine_intercept"] = float(intercept)
    checks["net_rank_corr"] = float(stats.spearmanr(net, kelly).statistic)
    checks["pass"] = bool(
        checks["mean_relerr"] < 1e-3 and checks["var_relerr"] < 5e-3
        and 0.35 < slope < 0.50
        and checks["net_rank_corr"] > 0.999
    )
    return checks


def known_signal_check():
    rng = np.random.default_rng(20261208)
    d = len(MODEL_FEATURES) + 1
    n = 500
    beta = rng.normal(scale=0.01, size=d)
    beta[0] = 0.001
    state = KFState(beta=np.zeros(d), P=np.eye(d) * P0, q=Q0L, r=R0L)
    for t in range(20):
        X = rng.normal(size=(n, d))
        X[:, 0] = 1.0
        y = X @ beta + rng.normal(scale=np.sqrt(R0L), size=n)
        state, _ = update_week(state, X, y)
    X = rng.normal(size=(n, d))
    X[:, 0] = 1.0
    mu, var, score = score_state(state, X)
    true_mu = X @ beta
    rho = float(stats.spearmanr(mu, true_mu).statistic)
    top_match = bool(np.argmax(mu) == np.argmax(true_mu))
    # no-look-ahead: score computed from the state before the next update
    return {
        "rank_corr": rho,
        "top1_match": top_match,
        "pass": bool(rho >= 0.9 and top_match),
    }


def main():
    out = {
        "lognormal": lognormal_checks(),
        "known_signal": known_signal_check(),
    }
    out["all_pass"] = bool(
        out["lognormal"]["pass"] and out["known_signal"]["pass"])
    import os
    os.makedirs("data/results/2026-12-08-log10-target", exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))
    print("all_pass:", out["all_pass"])


if __name__ == "__main__":
    main()
