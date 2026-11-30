"""EXPLORATORY S&P 500 regime timing with a causal Gaussian HMM.

2-state HMM on [weekly return, log 13w vol]; 10y rolling refits every 52 weeks; forward-filtered
state probabilities only (no smoothing); long index if P(bull)>=0.5 else cash; 5bp/side costs.
No perp funding/leverage modelled; final-vintage FRED not used. Exploratory only.
"""
import json
import math
import warnings

import numpy as np
import pandas as pd
from scipy.special import logsumexp
from hmmlearn.hmm import GaussianHMM

from analysis import config
from analysis.io import save_json
from analysis.spx_kalman_study import fetch_index, weekly_execution

OUT = config.RESULTS.parent / "2026-12-01-spx-hmm-exploratory"
HOLD_START, HOLD_END = "2025-11-01", "2026-11-27"
COST_BPS = 5.0
TRAIN_WEEKS, REFIT_EVERY = 520, 52


def weekly_frame():
    daily = fetch_index().set_index("date").sort_index()
    close = daily["close"]
    ret = close.pct_change()
    feats = pd.DataFrame({"vol13": ret.rolling(65).std()}, index=daily.index)
    ser = pd.Series(daily.index, index=daily.index)
    iso = ser.index.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    wd = pd.DatetimeIndex(ser.groupby(key).max().sort_values().values)
    out = feats.reindex(wd).copy()
    out["past_ret"] = close.reindex(wd).pct_change()
    out["log_vol13"] = np.log(out["vol13"].where(out["vol13"] > 0))
    out = out.dropna()
    ex = weekly_execution(fetch_index(), pd.DatetimeIndex(out.index))
    out = out.reset_index().rename(columns={"index": "date"}).merge(ex, on="date", how="inner")
    return out.sort_values("date").reset_index(drop=True)


def emission_logprob(x, means, covars):
    var = np.asarray(covars, dtype=float)
    if var.ndim == 3:
        var = np.diagonal(var, axis1=1, axis2=2)
    var = np.clip(var, 1e-8, None)
    return -0.5 * np.sum(np.log(2 * np.pi * var) + (x - means) ** 2 / var, axis=1)


def forward_last(obs, params):
    startprob, transmat = params["startprob"], params["transmat"]
    means, covars = params["means"], params["covars"]
    logA = np.log(np.clip(transmat, 1e-12, 1))
    la = np.log(np.clip(startprob, 1e-12, 1)) + emission_logprob(obs[0], means, covars)
    for t in range(1, len(obs)):
        la = logsumexp(la[:, None] + logA, axis=0) + emission_logprob(obs[t], means, covars)
        la -= logsumexp(la)
    return np.exp(la)


def fit_hmm(train):
    best = None
    for seed in range(5):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                m = GaussianHMM(n_components=2, covariance_type="diag", n_iter=300,
                                random_state=seed, tol=1e-4)
                m.fit(train)
            if best is None or m.score(train) > best.score(train):
                best = m
        except Exception:
            continue
    if best is None:
        return None
    order = np.argsort(best.means_[:, 0])  # bull = higher mean weekly return
    cov = np.asarray(best.covars_, dtype=float)
    if cov.ndim == 3:
        cov = np.diagonal(cov, axis1=1, axis2=2)
    return {
        "startprob": np.asarray(best.startprob_)[order],
        "transmat": np.asarray(best.transmat_)[order][:, order],
        "means": np.asarray(best.means_)[order],
        "covars": np.clip(cov[order], 1e-8, None),
    }


def run():
    OUT.mkdir(parents=True, exist_ok=True)
    df = weekly_frame()
    raw = df[["past_ret", "log_vol13"]].to_numpy(float)
    probs, signals = [], []
    model, scaler, alpha_prev = None, None, None
    for i in range(len(df)):
        if i >= TRAIN_WEEKS and (i - TRAIN_WEEKS) % REFIT_EVERY == 0:
            train_raw = raw[i - TRAIN_WEEKS:i]
            scaler = (train_raw.mean(0), train_raw.std(0) + 1e-12)
            train = (train_raw - scaler[0]) / scaler[1]
            model = fit_hmm(train)
            if model is not None:
                alpha_prev = forward_last(train, model)
        if model is None or i < TRAIN_WEEKS:
            probs.append(np.nan); signals.append(np.nan); continue
        x = (raw[i] - scaler[0]) / scaler[1]
        logA = np.log(np.clip(model["transmat"], 1e-12, 1))
        la = logsumexp(np.log(np.clip(alpha_prev, 1e-12, 1))[:, None] + logA, axis=0) \
            + emission_logprob(x, model["means"], model["covars"])
        la -= logsumexp(la)
        alpha_prev = np.exp(la)
        p_bull = float(alpha_prev[1])
        probs.append(p_bull)
        signals.append(1 if p_bull >= 0.5 else 0)
    df["p_bull"] = probs
    df["pos"] = signals
    df = df.dropna(subset=["p_bull"]).reset_index(drop=True)
    df["switch"] = df["pos"].diff().abs().fillna(df["pos"].iloc[0])
    df["strat"] = df["pos"] * df["ret_exec"] - df["switch"] * COST_BPS / 1e4

    def evaluate(mask, label):
        d = df[mask].reset_index(drop=True)
        n = len(d); A = 52
        eq = (1 + d["strat"]).cumprod(); beq = (1 + d["ret_exec"]).cumprod()
        sr = d["strat"].mean() / d["strat"].std(ddof=1) * math.sqrt(A) if d["strat"].std(ddof=1) > 0 else np.nan
        bsr = d["ret_exec"].mean() / d["ret_exec"].std(ddof=1) * math.sqrt(A) if d["ret_exec"].std(ddof=1) > 0 else np.nan
        return {"label": label, "weeks": int(n),
                "hit_rate": float((d["pos"] == (d["ret_exec"] > 0)).mean()),
                "corr_pbull_ret": float(d["p_bull"].corr(d["ret_exec"])),
                "cagr": float(eq.iloc[-1] ** (A / n) - 1),
                "sharpe": float(sr), "max_dd": float((eq / eq.cummax() - 1).min()),
                "benchmark_cagr": float(beq.iloc[-1] ** (A / n) - 1),
                "benchmark_sharpe": float(bsr), "exposure": float(d["pos"].mean()),
                "switches_per_year": float(d["switch"].sum() / n * A)}

    rows = [evaluate(df.date >= pd.Timestamp(HOLD_START), "holdout 2025-11..2026-11"),
            evaluate(df.date >= pd.Timestamp("2015-01-01"), "walk-forward 2015-2026"),
            evaluate(df.date >= pd.Timestamp("2005-01-01"), "walk-forward 2005-2026")]
    results = {"model": "2-state Gaussian HMM regime timing (causal filter)", "cost": "5bp/side",
               "note": "long/cash; no perp funding/leverage; exploratory", "results": rows}
    save_json(OUT / "spx_hmm_results.json", results)
    df.to_parquet(OUT / "spx_hmm_weekly.parquet", index=False)
    print(json.dumps(results, indent=2, default=str))


if __name__ == "__main__":
    run()
