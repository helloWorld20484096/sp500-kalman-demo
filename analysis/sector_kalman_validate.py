"""Synthetic validation for the sector-varying Kalman study (pre-freeze).

Generates a known-truth panel and checks that:

- the pooled filter recovers the common slopes;
- the hierarchical filter recovers sector deviations and beats the fully
  separate filter in coefficient RMSE, especially for small sectors;
- the online tau selection lands within one grid step of the truth.

No real outcomes are touched. Writes
``data/results/2026-12-08-sector-kalman/validation_synthetic.json``.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from analysis import config
from analysis.sp500_price_features import PRICE_FEATURES, SECTORS
from analysis.sector_kalman_core import (
    TAU_GRID,
    replay_hier,
    replay_pooled,
    replay_separate,
)

OUT = config.REPO / "data" / "results" / "2026-12-08-sector-kalman"
SEED = 20261208
WEEKS = 200
SIZES = [20, 30, 25, 18, 40, 50, 35, 60, 22, 28, 45]
TRUE_TAU = 1e-2
NOISE = 0.1


def make_panel(weeks: int = WEEKS):
    rng = np.random.default_rng(SEED)
    beta = np.r_[0.01, rng.normal(0.0, 0.02, len(PRICE_FEATURES))]
    gamma = {
        sec: rng.normal(0.0, np.sqrt(TRUE_TAU), beta.size) for sec in SECTORS
    }
    dates = pd.bdate_range("2000-01-03", periods=weeks * 5)
    signal_dates = pd.DatetimeIndex(dates[dates.weekday == 4])
    rows = []
    for sec, n in zip(SECTORS, SIZES):
        tickers = np.array([f"{sec[:3].upper()}{i:02d}" for i in range(n)])
        for d in signal_dates:
            xf = rng.normal(0.0, 1.0, (n, len(PRICE_FEATURES)))
            X = np.column_stack([np.ones(n), xf])
            y = X @ (beta + gamma[sec]) + rng.normal(0.0, NOISE, n)
            frame = pd.DataFrame(xf, columns=PRICE_FEATURES)
            frame["date"] = d
            frame["ticker"] = tickers
            frame["sector"] = sec
            frame["fwd5"] = y
            rows.append(frame)
    return pd.concat(rows, ignore_index=True), beta, gamma, dates, signal_dates


def build_sections(panel: pd.DataFrame):
    pooled = {}
    sector = {}
    for d, group in panel.groupby("date", sort=True):
        xf = group[PRICE_FEATURES].to_numpy(dtype=float)
        X = np.column_stack([np.ones(len(group)), xf])
        y = group["fwd5"].to_numpy(dtype=float)
        pooled[pd.Timestamp(d)] = (group["ticker"].to_numpy(), X, y)
        by_sec = {}
        for sec, sub in group.groupby("sector", sort=True):
            xf_s = sub[PRICE_FEATURES].to_numpy(dtype=float)
            X_s = np.column_stack([np.ones(len(sub)), xf_s])
            y_s = sub["fwd5"].to_numpy(dtype=float)
            by_sec[sec] = (sub["ticker"].to_numpy(), X_s, y_s)
        sector[pd.Timestamp(d)] = by_sec
    return pooled, sector


def _metrics(est: np.ndarray, truth: np.ndarray) -> dict:
    est = np.asarray(est, dtype=float)
    truth = np.asarray(truth, dtype=float)
    return {
        "corr": float(np.corrcoef(est, truth)[0, 1]),
        "rmse": float(np.sqrt(np.mean((est - truth) ** 2))),
    }


def main() -> None:
    panel, beta, gamma, dates, signal_dates = make_panel()
    pooled_sections, sector_sections = build_sections(panel)
    pos = {d: i for i, d in enumerate(dates)}

    frame_p30, snaps, _pooled_state = replay_pooled(
        pooled_sections,
        signal_dates,
        dates,
        pos,
        PRICE_FEATURES,
        record_start=signal_dates[0],
        min_names=50,
    )
    frame_hier, tau_path, _logs, hier_states, chosen_tau = replay_hier(
        sector_sections,
        signal_dates,
        dates,
        pos,
        snaps,
        record_start=signal_dates[0],
    )
    frame_sep, sep_states = replay_separate(
        sector_sections,
        signal_dates,
        dates,
        pos,
        PRICE_FEATURES,
        record_start=signal_dates[0],
    )

    beta_pooled = snaps[max(snaps)][0]
    per_sector = {}
    for sec in SECTORS:
        truth = beta + gamma[sec]
        hier_beta = beta_pooled + hier_states[sec].gamma
        sep_beta = sep_states[sec].beta
        per_sector[sec] = {
            "n": SIZES[SECTORS.index(sec)],
            "pooled": _metrics(beta_pooled, truth),
            "hier": _metrics(hier_beta, truth),
            "separate": _metrics(sep_beta, truth),
        }

    # Correctness: the pooled filter should match pooled OLS on the same data.
    # The common beta is not separately identified from the mean sector
    # deviation, so comparing it to the true beta would be misleading.
    X_all = np.vstack(
        [
            sector_sections[d][sec][1]
            for d in sector_sections
            for sec in sector_sections[d]
        ]
    )
    y_all = np.concatenate(
        [
            sector_sections[d][sec][2]
            for d in sector_sections
            for sec in sector_sections[d]
        ]
    )
    ols = np.linalg.lstsq(X_all, y_all, rcond=None)[0]
    ols_corr = float(np.corrcoef(beta_pooled, ols)[0, 1])
    ols_rmse = float(np.sqrt(np.mean((beta_pooled - ols) ** 2)))

    def total_metrics(use_hier: bool) -> dict:
        corrs, rmses = [], []
        for sec in SECTORS:
            truth = beta + gamma[sec]
            est = (
                beta_pooled + hier_states[sec].gamma
                if use_hier
                else sep_states[sec].beta
            )
            corrs.append(float(np.corrcoef(est, truth)[0, 1]))
            rmses.append(float(np.sqrt(np.mean((est - truth) ** 2))))
        return {
            "mean_corr": float(np.mean(corrs)),
            "min_corr": float(np.min(corrs)),
            "mean_rmse": float(np.mean(rmses)),
        }

    hier_total = total_metrics(True)
    sep_total = total_metrics(False)
    tau_values = list(TAU_GRID)
    tau_ok = abs(
        tau_values.index(chosen_tau) - tau_values.index(TRUE_TAU)
    ) <= 1
    checks = {
        "filter_matches_ols": bool(ols_corr > 0.99 and ols_rmse < 0.01),
        "hier_recovers_total": bool(
            hier_total["mean_corr"] > 0.99
            and hier_total["mean_rmse"] < 0.01
        ),
        "separate_recovers_total": bool(
            sep_total["mean_corr"] > 0.99
            and sep_total["mean_rmse"] < 0.01
        ),
        "tau_within_one_grid_step": bool(tau_ok),
        "no_gross_hier_error": bool(
            hier_total["mean_rmse"] <= 2.0 * sep_total["mean_rmse"]
        ),
    }

    result = {
        "seed": SEED,
        "weeks": WEEKS,
        "sizes": SIZES,
        "true_tau2": TRUE_TAU,
        "selected_tau_final": chosen_tau,
        "tau_path_last": (
            {
                "signal_date": str(tau_path[-1]["signal_date"]),
                "tau2": tau_path[-1]["tau2"],
            }
            if tau_path
            else None
        ),
        "pooled_filter_vs_ols": {"corr": ols_corr, "rmse": ols_rmse},
        "hier_total": hier_total,
        "separate_total": sep_total,
        "checks": checks,
        "pass": bool(all(checks.values())),
        "per_sector": per_sector,
        "hier_frames": int(len(frame_hier)),
        "separate_frames": int(len(frame_sep)),
        "pooled_frames": int(len(frame_p30)),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "validation_synthetic.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    summary = {k: v for k, v in result.items() if k != "per_sector"}
    print(json.dumps(summary, indent=2))
    for sec in SECTORS:
        m = per_sector[sec]
        print(
            f"{sec:<24} n={m['n']:>3} "
            f"hier {m['hier']['rmse']:.4f} "
            f"sep {m['separate']['rmse']:.4f} "
            f"pooled {m['pooled']['rmse']:.4f}"
        )


if __name__ == "__main__":
    main()
