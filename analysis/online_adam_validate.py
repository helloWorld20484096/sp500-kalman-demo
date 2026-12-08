"""Validation for the online Adam heteroscedastic network."""
from __future__ import annotations

import json

import numpy as np
from scipy import stats

from analysis.online_adam_core import (
    D,
    init_adam,
    init_params,
    loss_grad,
    adam_step,
    predict,
)

OUT = "data/results/2026-12-08-online-adam/synthetic.json"


def grad_check(seed=20261208):
    rng = np.random.default_rng(seed)
    p = init_params(seed)
    X = rng.normal(size=(50, D))
    y = 0.05 * rng.normal(size=50)
    _, grads = loss_grad(p, X, y)
    eps = 1e-6
    worst = 0.0
    for k, v in p.items():
        it = np.nditer(v, flags=["multi_index"])
        for _ in it:
            idx = it.multi_index
            old = v[idx]
            v[idx] = old + eps
            lp, _ = loss_grad(p, X, y)
            v[idx] = old - eps
            lm, _ = loss_grad(p, X, y)
            v[idx] = old
            num = (lp - lm) / (2 * eps)
            ana = grads[k][idx]
            worst = max(worst, abs(num - ana) / max(abs(num), abs(ana), 1e-8))
    return {"max_rel_err": float(worst), "pass": bool(worst < 1e-5)}


def adam_check(seed=20261208):
    rng = np.random.default_rng(seed)
    p = init_params(seed)
    target = {k: rng.normal(size=v.shape) for k, v in p.items()}
    state = init_adam(p)
    losses = []
    for t in range(1, 2001):
        grads = {k: p[k] - target[k] for k in p}
        losses.append(float(sum(np.sum((p[k] - target[k]) ** 2) for k in p)))
        p, state = adam_step(p, grads, state, t)
    return {"loss_first": losses[0], "loss_last": losses[-1],
            "pass": bool(losses[-1] < 0.05 * losses[0])}


def synthetic(seed=20261208, T=200, n=300):
    rng = np.random.default_rng(seed)
    phi = rng.normal(scale=0.05, size=D)
    psi = rng.normal(scale=0.05, size=D)
    p = init_params(seed)
    state = init_adam(p)
    nis = []
    t = 0
    for _ in range(T):
        X = rng.normal(size=(n, D))
        mu_true = 2.0 * np.tanh(X @ phi)
        s2_true = 0.01 + 0.02 * np.tanh(X @ psi) ** 2
        y = mu_true + rng.normal(scale=np.sqrt(s2_true), size=n)
        mu, s2, _ = predict(p, X)
        nis.append(float(np.mean((y - mu) ** 2 / s2)))
        _, g = loss_grad(p, X, y)
        t += 1
        p, state = adam_step(p, g, state, t)
    X = rng.normal(size=(n, D))
    mu_true = 2.0 * np.tanh(X @ phi)
    mu, s2, _ = predict(p, X)
    rho = float(stats.spearmanr(mu, mu_true).statistic)
    return {"rank_corr": rho, "nis_mean": float(np.mean(nis)),
            "pass": bool(rho >= 0.9 and 0.5 < np.mean(nis) < 2.0)}


def main():
    out = {"gradient": grad_check(), "adam": adam_check(),
           "synthetic": synthetic()}
    out["all_pass"] = all(v["pass"] for v in out.values())
    import os
    os.makedirs("data/results/2026-12-08-online-adam", exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=2)
    print(json.dumps(out, indent=2))
    print("all_pass:", out["all_pass"])


if __name__ == "__main__":
    main()
