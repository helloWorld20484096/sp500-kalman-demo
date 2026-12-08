"""3-state switching Kalman filter core (IMM / GPB2 / GPB1).

Cross-sectional observation at each week: y = X beta_j + e, e ~ N(0, r_j I),
with a random-walk coefficient state and regime-specific scalar q_j, r_j.
The regime posterior is computed from the *joint* cross-sectional likelihood
(Woodbury), not from per-name updates.

State convention: ``P`` is the posterior covariance; the one-step predictive
covariance is ``P + q*I`` (random walk). The likelihood uses the predictive
covariance.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

Q0, R0 = 1e-6, 0.0025
P0 = 10.0
TRANSITION_DIAG = 0.98
Q_SPREADS = np.array([0.25, 1.0, 4.0])
R_SPREADS = np.array([0.75, 1.0, 1.33])


def _sym(P: np.ndarray) -> np.ndarray:
    return 0.5 * (P + P.T)


def _logdet(P: np.ndarray) -> float:
    sign, ld = np.linalg.slogdet(P)
    if sign <= 0:
        raise np.linalg.LinAlgError("non-positive covariance")
    return float(ld)


@dataclass
class SwitchState:
    beta: np.ndarray  # (M, d) posterior means
    P: np.ndarray  # (M, d, d) posterior covariances
    pi: np.ndarray  # (M,) filtered regime probabilities
    q: np.ndarray  # (M,) process variances
    r: np.ndarray  # (M,) observation variances

    @property
    def M(self) -> int:
        return self.beta.shape[0]


def transition_matrix(M: int = 3, diag: float = TRANSITION_DIAG) -> np.ndarray:
    off = (1.0 - diag) / (M - 1)
    Pi = np.full((M, M), off)
    np.fill_diagonal(Pi, diag)
    return Pi


def initial_state(M: int = 3, d: int = 41,
                  q: np.ndarray | None = None,
                  r: np.ndarray | None = None) -> SwitchState:
    q = Q_SPREADS * Q0 if q is None else np.asarray(q, float)
    r = R_SPREADS * R0 if r is None else np.asarray(r, float)
    beta = np.zeros((M, d))
    P = np.tile(np.eye(d) * P0, (M, 1, 1))
    return SwitchState(beta=beta, P=P, pi=np.full(M, 1.0 / M), q=q, r=r)


def _update_one(beta_prior: np.ndarray, P_prior: np.ndarray,
                X: np.ndarray, y: np.ndarray, r: float):
    """One exact joint-cross-section Kalman update + log likelihood.

    ``P_prior`` must already include the process noise. Uses the information
    form and the matrix-determinant/Woodbury identity so the n x n innovation
    covariance is never formed.
    """

    n, d = X.shape
    jitter = 1e-10 * np.eye(d)
    P_inv = np.linalg.inv(P_prior + jitter)
    G = P_inv + (X.T @ X) / r
    P_post = _sym(np.linalg.inv(G + jitter))
    beta_post = P_post @ (P_inv @ beta_prior + (X.T @ y) / r)

    e = y - X @ beta_prior
    Xte = X.T @ e
    logdet_A = n * np.log(r) + _logdet(P_prior) + _logdet(G)
    quad = float(e @ e) / r - float(Xte @ P_post @ Xte) / (r * r)
    logL = -0.5 * (n * np.log(2.0 * np.pi) + logdet_A + quad)
    return beta_post, P_post, logL


def _logsumexp(a: np.ndarray) -> float:
    m = np.max(a)
    return float(m + np.log(np.sum(np.exp(a - m))))


def imm_step(state: SwitchState, X: np.ndarray, y: np.ndarray,
             Pi: np.ndarray, temper: float = 1.0):
    """Interacting multiple model step. Returns new state and log likelihood."""

    M = state.M
    c = Pi.T @ state.pi  # predicted regime probabilities, (M,)
    c = np.maximum(c, 1e-300)
    mix = Pi * state.pi[:, None] / c[None, :]  # (i, j): P(i | j)

    beta0 = mix.T @ state.beta  # (M, d)
    P0 = np.zeros_like(state.P)
    for j in range(M):
        for i in range(M):
            diff = state.beta[i] - beta0[j]
            P0[j] += mix[i, j] * (state.P[i] + np.outer(diff, diff))
        P0[j] = _sym(P0[j])

    beta_post = np.zeros_like(state.beta)
    P_post = np.zeros_like(state.P)
    logL = np.zeros(M)
    for j in range(M):
        P_prior = _sym(P0[j] + state.q[j] * np.eye(X.shape[1]))
        beta_post[j], P_post[j], logL[j] = _update_one(
            beta0[j], P_prior, X, y, state.r[j]
        )

    logpost = np.log(c) + temper * logL
    logZ = _logsumexp(logpost)
    pi = np.exp(logpost - logZ)
    return (SwitchState(beta=beta_post, P=P_post, pi=pi,
                        q=state.q, r=state.r), logZ)


def gpb2_step(state: SwitchState, X: np.ndarray, y: np.ndarray,
              Pi: np.ndarray, temper: float = 1.0):
    """GPB2 step: keep (i,j) components through the update, collapse to j."""

    M = state.M
    d = state.beta.shape[1]
    beta_ij = np.zeros((M, M, d))
    P_ij = np.zeros((M, M, d, d))
    logL = np.zeros((M, M))
    for i in range(M):
        for j in range(M):
            P_prior = _sym(state.P[i] + state.q[j] * np.eye(d))
            beta_ij[i, j], P_ij[i, j], logL[i, j] = _update_one(
                state.beta[i], P_prior, X, y, state.r[j]
            )

    logw = np.log(np.maximum(state.pi[:, None] * Pi, 1e-300)) + temper * logL
    logZ = _logsumexp(logw.ravel())
    w = np.exp(logw - logZ)  # (i, j), sums to 1

    pi = w.sum(axis=0)
    beta_post = np.zeros_like(state.beta)
    P_post = np.zeros_like(state.P)
    for j in range(M):
        wj = np.maximum(w[:, j], 1e-300) / max(pi[j], 1e-300)
        beta_post[j] = np.sum(wj[:, None] * beta_ij[:, j], axis=0)
        for i in range(M):
            diff = beta_ij[i, j] - beta_post[j]
            P_post[j] += wj[i] * (P_ij[i, j] + np.outer(diff, diff))
        P_post[j] = _sym(P_post[j])
    return (SwitchState(beta=beta_post, P=P_post, pi=pi,
                        q=state.q, r=state.r), logZ)


def gpb1_step(state: SwitchState, X: np.ndarray, y: np.ndarray,
              Pi: np.ndarray, temper: float = 1.0):
    """GPB1 ablation: moment-match all regime components to one Gaussian."""

    M = state.M
    d = state.beta.shape[1]
    beta_ij = np.zeros((M, M, d))
    P_ij = np.zeros((M, M, d, d))
    logL = np.zeros((M, M))
    for i in range(M):
        for j in range(M):
            P_prior = _sym(state.P[i] + state.q[j] * np.eye(d))
            beta_ij[i, j], P_ij[i, j], logL[i, j] = _update_one(
                state.beta[i], P_prior, X, y, state.r[j]
            )
    logw = np.log(np.maximum(state.pi[:, None] * Pi, 1e-300)) + temper * logL
    logZ = _logsumexp(logw.ravel())
    w = np.exp(logw - logZ)
    pi = w.sum(axis=0)

    beta_all = beta_ij.reshape(M * M, d)
    w_all = w.ravel()
    beta_bar = np.sum(w_all[:, None] * beta_all, axis=0)
    P_bar = np.zeros((d, d))
    for k in range(M * M):
        diff = beta_all[k] - beta_bar
        P_bar += w_all[k] * (P_ij.reshape(M * M, d, d)[k] + np.outer(diff, diff))
    P_bar = _sym(P_bar)
    beta = np.tile(beta_bar, (M, 1))
    P = np.tile(P_bar, (M, 1, 1))
    return (SwitchState(beta=beta, P=P, pi=pi, q=state.q, r=state.r), logZ)


def mixture_predict(state: SwitchState, X: np.ndarray):
    """Regime-probability-weighted mu, predictive variance, and score."""

    mu_j = X @ state.beta.T  # (n, M)
    var_j = np.empty_like(mu_j)
    for j in range(state.M):
        P_pred = state.P[j] + state.q[j] * np.eye(X.shape[1])
        var_j[:, j] = np.einsum("ij,jk,ik->i", X, P_pred, X) + state.r[j]
    mu = mu_j @ state.pi
    var = (var_j + mu_j ** 2) @ state.pi - mu ** 2
    var = np.maximum(var, 1e-10)
    return mu, var, mu / var


def single_predict(state: SwitchState, X: np.ndarray):
    """Prediction from the GPB1 single Gaussian (for the ablation)."""

    mu = X @ state.beta[0]
    P_pred = state.P[0] + state.q[0] * np.eye(X.shape[1])
    var = np.einsum("ij,jk,ik->i", X, P_pred, X) + state.r[0]
    var = np.maximum(var, 1e-10)
    return mu, var, mu / var
