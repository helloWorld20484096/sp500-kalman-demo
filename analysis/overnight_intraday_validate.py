"""Synthetic known-signal validation for the overnight/intraday split.

Generates a panel where one feature predicts the overnight label and nothing
predicts the intraday label, then checks:
- the overnight replay recovers a positive IC;
- the intraday replay's IC is ~0;
- a null panel yields ~0;
- future-label perturbation does not change past scores.

Writes ``data/results/2026-12-08-overnight-intraday/validation_synthetic.json``.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from analysis import config
from analysis.overnight_intraday_core import rank_ic, replay_component
from analysis.sp500_price_features import MODEL_FEATURES

OUT = config.REPO / "data" / "results" / "2026-12-08-overnight-intraday"
SEED = 20261208
DAYS = 250
NAMES = 120
SIGNAL = 0.05


def make_panel(days=DAYS, names=NAMES, seed=SEED, signal=SIGNAL, null=False):
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2010-01-04", periods=days)
    tickers = np.array([f"T{i:03d}" for i in range(names)])
    f = rng.normal(0.0, 1.0, (days, names, len(MODEL_FEATURES)))
    lag = np.vstack(
        [np.zeros((1, names, len(MODEL_FEATURES))), f[:-1]]
    )
    sig_idx = MODEL_FEATURES.index("mom_21")
    beta = 0.0 if null else signal
    overnight = beta * lag[:, :, sig_idx] + rng.normal(0.0, 0.01, (days, names))
    intraday = rng.normal(0.0, 0.02, (days, names))
    combined = overnight + intraday

    rows = []
    for t, d in enumerate(dates):
        frame = pd.DataFrame(f[t], columns=MODEL_FEATURES)
        frame["date"] = d
        frame["ticker"] = tickers
        frame["overnight"] = overnight[t]
        frame["intraday"] = intraday[t]
        frame["combined"] = combined[t]
        for j, c in enumerate(MODEL_FEATURES):
            frame[f"lag1_{c}"] = lag[t, :, j]
        nxt = dates[t + 1] if t + 1 < days else pd.NaT
        nxt2 = dates[t + 2] if t + 2 < days else pd.NaT
        frame["overnight_entry"] = d
        frame["overnight_exit"] = nxt
        frame["intraday_entry"] = nxt
        frame["intraday_exit"] = nxt
        frame["combined_entry"] = nxt
        frame["combined_exit"] = nxt2
        rows.append(frame)
    panel = pd.concat(rows, ignore_index=True)
    return panel.dropna(
        subset=["overnight_exit", "intraday_exit", "combined_exit"]
    )


def run(panel):
    lag_cols = [f"lag1_{c}" for c in MODEL_FEATURES]
    rec_o, frame_o = replay_component(
        panel, lag_cols, "overnight", "overnight_entry", "overnight_exit"
    )
    rec_i, frame_i = replay_component(
        panel, MODEL_FEATURES, "intraday", "intraday_entry", "intraday_exit"
    )
    return rec_o, frame_o, rec_i, frame_i


def main() -> None:
    panel = make_panel()
    rec_o, frame_o, rec_i, frame_i = run(panel)
    ic_o = float(rank_ic(frame_o)["ic"].mean())
    ic_i = float(rank_ic(frame_i)["ic"].mean())

    null_panel = make_panel(null=True)
    _, null_o, _, _ = run(null_panel)
    ic_null = float(rank_ic(null_o)["ic"].mean())

    # Future-label placebo: perturb labels after day 200; past records must match.
    cutoff = 200
    perturbed = panel.copy()
    late = perturbed["date"] > panel["date"].unique()[cutoff]
    rng = np.random.default_rng(SEED + 1)
    perturbed.loc[late, "overnight"] = rng.normal(0.0, 0.01, int(late.sum()))
    rec_p, _, _, _ = run(perturbed)
    past_orig = rec_o[rec_o["signal_date"] <= panel["date"].unique()[cutoff]]
    past_new = rec_p[rec_p["signal_date"] <= panel["date"].unique()[cutoff]]
    lookahead_ok = past_orig["ticker"].tolist() == past_new["ticker"].tolist()

    checks = {
        "overnight_ic_positive": ic_o > 0.10,
        "intraday_ic_null": abs(ic_i) < 0.05,
        "null_ic_zero": abs(ic_null) < 0.05,
        "no_lookahead": bool(lookahead_ok),
    }
    result = {
        "seed": SEED,
        "days": DAYS,
        "names": NAMES,
        "signal": SIGNAL,
        "overnight_ic": ic_o,
        "intraday_ic": ic_i,
        "null_overnight_ic": ic_null,
        "checks": checks,
        "pass": bool(all(checks.values())),
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "validation_synthetic.json").write_text(
        json.dumps(result, indent=2), encoding="utf-8"
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
