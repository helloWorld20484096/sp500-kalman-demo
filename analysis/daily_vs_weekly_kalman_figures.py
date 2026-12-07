"""Figures for the frozen daily-vs-weekly Kalman study."""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis import config

RESULTS = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
FIG = RESULTS / "figures"
COSTS = [0.0, 5.4, 10.0, 20.0]


def aligned_equity(arm_df, cost_index=1):
    d = arm_df[arm_df["cost_index"] == cost_index].set_index("date").sort_index()
    return d["net_ret"]


def main():
    FIG.mkdir(parents=True, exist_ok=True)
    daily = pd.read_parquet(RESULTS / "daily_returns.parquet")
    weekly = pd.read_parquet(RESULTS / "weekly_returns.parquet")
    results = json.loads((RESULTS / "results.json").read_text())

    d = aligned_equity(daily)
    w = aligned_equity(weekly)
    common = d.index.intersection(w.index).sort_values()
    d, w = d.loc[common], w.loc[common]
    eq_d = (1.0 + d).cumprod()
    eq_w = (1.0 + w).cumprod()

    plt.style.use("seaborn-v0_8-whitegrid")
    fig, ax = plt.subplots(figsize=(11, 5.5))
    ax.plot(common, eq_d, label="Daily 1-day hold", color="#c0392b")
    ax.plot(common, eq_w, label="Weekly 5-day hold", color="#1f6f8b")
    ax.set_yscale("log")
    ax.set_ylabel("Equity (log scale, 5.4 bps/side)")
    ax.set_title("Daily vs weekly top-1 Kalman: net equity")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "equity_curves.png", dpi=160)
    plt.close(fig)

    dd_d = eq_d / eq_d.cummax() - 1.0
    dd_w = eq_w / eq_w.cummax() - 1.0
    fig, ax = plt.subplots(figsize=(11, 4.5))
    ax.fill_between(common, dd_d, 0, alpha=0.45, color="#c0392b", label="Daily")
    ax.fill_between(common, dd_w, 0, alpha=0.45, color="#1f6f8b", label="Weekly")
    ax.set_ylabel("Drawdown")
    ax.set_title("Drawdowns (5.4 bps/side)")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "drawdown.png", dpi=160)
    plt.close(fig)

    boot = results["bootstrap"]
    point = np.array(boot["point_delta_cagr"]) * 100
    lo = np.array(boot["ci_lower"]) * 100
    hi = np.array(boot["ci_upper"]) * 100
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.errorbar(
        COSTS, point, yerr=[point - lo, hi - point],
        fmt="o-", capsize=4, color="#333333"
    )
    ax.axhline(0, color="#888888", lw=1)
    ax.set_xlabel("Per-side cost (bps)")
    ax.set_ylabel("ΔCAGR daily − weekly (pp)")
    ax.set_title("Net CAGR difference vs cost")
    fig.tight_layout()
    fig.savefig(FIG / "cost_curve.png", dpi=160)
    plt.close(fig)

    ic_d = results["ic"]
    ic_w = results["exploratory_weekly_ic"]
    horizons = [1, 5, 10, 21]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(horizons, [ic_d[str(h)]["mean_ic"] for h in horizons],
            "o-", label="Daily score", color="#c0392b")
    ax.plot(horizons, [ic_w[str(h)]["mean_ic"] for h in horizons],
            "o-", label="Weekly score", color="#1f6f8b")
    ax.axhline(0, color="#888888", lw=1)
    ax.set_xlabel("Forward horizon (trading days)")
    ax.set_ylabel("Mean cross-sectional Spearman IC")
    ax.set_title("Score IC decay")
    ax.legend()
    fig.tight_layout()
    fig.savefig(FIG / "ic_decay.png", dpi=160)
    plt.close(fig)

    print(f"wrote figures to {FIG}")


if __name__ == "__main__":
    main()
