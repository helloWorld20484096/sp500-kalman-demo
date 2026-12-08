"""Heteroscedastic 40->8->2 MLP with online Adam (NumPy)."""
from __future__ import annotations

import numpy as np

D = 40
H = 8
SEED = 20261208
LV_LO, LV_HI = np.log(1e-6), np.log(0.25)


def init_params(seed: int = SEED) -> dict:
    rng = np.random.default_rng(seed)
    return {
        "W1": rng.normal(0.0, np.sqrt(1.0 / D), (H, D)),
        "b1": np.zeros(H),
        "Wmu": rng.normal(0.0, np.sqrt(1.0 / H), H),
        "Wlv": rng.normal(0.0, np.sqrt(1.0 / H), H),
        "bmu": np.zeros(1),
        "blv": np.zeros(1),
    }


def init_adam(params: dict) -> dict:
    return {k: (np.zeros_like(v), np.zeros_like(v)) for k, v in params.items()}


def forward(params, X):
    h = np.tanh(X @ params["W1"].T + params["b1"])
    mu = h @ params["Wmu"] + params["bmu"][0]
    lv = h @ params["Wlv"] + params["blv"][0]
    lvc = np.clip(lv, LV_LO, LV_HI)
    s2 = np.exp(lvc)
    return h, mu, lv, lvc, s2


def loss_grad(params, X, y):
    h, mu, lv, lvc, s2 = forward(params, X)
    n = len(y)
    nll = float(np.mean(0.5 * (lvc + (y - mu) ** 2 / s2)))
    mask = (lv > LV_LO) & (lv < LV_HI)
    dmu = (mu - y) / s2 / n
    dlv = 0.5 * (1.0 - (y - mu) ** 2 / s2) / n * mask
    grads = {
        "Wmu": h.T @ dmu,
        "bmu": np.array([dmu.sum()]),
        "Wlv": h.T @ dlv,
        "blv": np.array([dlv.sum()]),
    }
    dh = dmu[:, None] * params["Wmu"][None, :] + dlv[:, None] * params["Wlv"][None, :]
    da = dh * (1.0 - h * h)
    grads["W1"] = da.T @ X
    grads["b1"] = da.sum(axis=0)
    return nll, grads


def adam_step(params, grads, state, t, lr=1e-3, b1=0.9, b2=0.999, eps=1e-8):
    for k in params:
        m, v = state[k]
        g = grads[k]
        m = b1 * m + (1 - b1) * g
        v = b2 * v + (1 - b2) * g * g
        mhat = m / (1 - b1 ** t)
        vhat = v / (1 - b2 ** t)
        params[k] = params[k] - lr * mhat / (np.sqrt(vhat) + eps)
        state[k] = (m, v)
    return params, state


def predict(params, X):
    _, mu, _, _, s2 = forward(params, X)
    return mu, s2, mu / s2
