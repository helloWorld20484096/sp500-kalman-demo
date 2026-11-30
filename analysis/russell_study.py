"""Exploratory Russell 3000 price-feature LTR top-1 study (survivorship-bounded).

Free data: current IWV members only (prices 1962->2026), PIT membership snapshots 2010-2023.
Labels, features, model, costs and decision-style reporting are EXPLORATORY (no confirmatory claim).
"""
import json
import math
import time

import numpy as np
import pandas as pd
from scipy import stats
from xgboost import XGBRanker

from analysis import config
from analysis.backtest import run_backtest, summarize
from analysis.io import save_json, save_parquet, sha256
from analysis.price_features import PRICE_FEATURES, SECTORS

OUTDIR = config.RESULTS.parent / "2026-11-30-russell3000-price-exploratory"
MODEL_FEATURES = PRICE_FEATURES + [f"sector_{s.replace(' ', '_').replace('/', '_')}" for s in SECTORS[:-1]]

DEV_START = "2010-06-28"
DEV_END = "2022-06-23"
HOLDOUT_START = "2022-06-24"
HOLDOUT_END = "2023-06-23"
FOLDS = {
    "A": {"train": ("2010-06-28", "2018-12-31"), "val": ("2019-01-01", "2019-12-31"),
          "test": ("2020-07-01", "2021-06-30")},
    "B": {"train": ("2010-06-28", "2020-12-31"), "val": ("2021-01-01", "2021-06-30"),
          "test": ("2021-07-01", "2022-06-23")},
}
EMBARGO = 20
PURGE = 2


def _load():
    lo, hi = pd.Timestamp(DEV_START), pd.Timestamp(HOLDOUT_END)
    feats = pd.read_parquet(config.DERIVED / "russell_features.parquet")
    feats = feats[(feats["date"] >= lo) & (feats["date"] <= hi)]
    labels = pd.read_parquet(config.DERIVED / "russell_labels.parquet")
    labels = labels[(labels["date"] >= lo) & (labels["date"] <= hi)]
    mem = pd.read_parquet(config.DERIVED / "russell_membership_pit.parquet")
    mem = mem[(mem["date"] >= lo) & (mem["date"] <= hi)]
    df = feats.merge(labels[["date", "ticker", "fwd_ret", "label_grade"]], on=["date", "ticker"], how="inner")
    df = df.merge(mem[["date", "ticker", "in_universe"]], on=["date", "ticker"], how="inner")
    return df.sort_values(["date", "ticker"]).reset_index(drop=True)


def _ic(df):
    ics = (df.groupby("date").apply(lambda g: g["pred"].corr(g["fwd_ret"], method="spearman"),
                                    include_groups=False).dropna())
    mean = float(ics.mean())
    x = ics.to_numpy(); n = len(x); lag = 5
    var = np.var(x, ddof=1)
    for l in range(1, min(lag, n - 1) + 1):
        var += 2 * (1 - l / (lag + 1)) * np.cov(x[l:], x[:-l], ddof=1)[0, 1]
    return mean, float(mean / math.sqrt(max(var, 1e-18) / n))


def _trim(dates, boundary_idx, mine):
    cutoff = min(boundary_idx - 3, boundary_idx - 1 - EMBARGO)
    return dates[mine:cutoff + 1]


def _fit(train, val, cfg):
    feats = MODEL_FEATURES
    train = train.sort_values(["date", "ticker"])
    model = XGBRanker(**cfg)
    vg = val.sort_values(["date", "ticker"]).groupby("date", sort=True).size().to_numpy()
    model.fit(train[feats], train["label_grade"],
              group=train.groupby("date", sort=True).size().to_numpy(),
              eval_set=[(val.sort_values(["date", "ticker"])[feats],
                         val.sort_values(["date", "ticker"])["label_grade"])],
              eval_group=[vg], verbose=False)
    return model


def run() -> dict:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df = _load()
    df = df[(df["date"] >= pd.Timestamp(DEV_START)) & (df["date"] <= pd.Timestamp(HOLDOUT_END))]
    dates = np.array(sorted(df["date"].unique()))
    idx = {d: i for i, d in enumerate(dates)}

    # coverage diagnostics
    cov = []
    for y, g in df.groupby(df["date"].dt.year):
        per = g.groupby("date").size()
        cov.append({"year": int(y), "avg_names_with_features": float(per.mean())})
    print("coverage:", cov)

    trials = []
    for name, spec in FOLDS.items():
        tr = df[(df["date"] >= pd.Timestamp(spec["train"][0])) & (df["date"] <= pd.Timestamp(spec["train"][1]))]
        va = df[(df["date"] >= pd.Timestamp(spec["val"][0])) & (df["date"] <= pd.Timestamp(spec["val"][1]))]
        te = df[(df["date"] >= pd.Timestamp(spec["test"][0])) & (df["date"] <= pd.Timestamp(spec["test"][1]))]
        tr_dates = _trim(dates, idx[va["date"].min()], idx[dates[0]])
        if len(tr_dates):
            tr = tr[tr["date"] <= tr_dates[-1]]
        va_dates = _trim(dates, idx[te["date"].min()], idx[va["date"].min()])
        if len(va_dates):
            va = va[va["date"] <= va_dates[-1]]
        for cfg_name, cfg in config.CONFIGS.items():
            model = _fit(tr, va, cfg)
            vp = va[["date", "ticker", "fwd_ret"]].copy()
            vp["pred"] = model.predict(va[MODEL_FEATURES])
            tp = te[["date", "ticker", "fwd_ret"]].copy()
            tp["pred"] = model.predict(te[MODEL_FEATURES])
            vic, _ = _ic(vp); tic, _ = _ic(tp)
            bt = run_backtest(tp[["date", "ticker", "pred"]], top_n=1, cost_bps_side=6,
                              wide=_wide(), universe_df=_universe())
            st = summarize(bt)
            trials.append({"fold": name, "config": cfg_name, "val_ic": vic, "test_ic": tic,
                           "test_sharpe": st["sharpe"], "best_iteration": int(model.best_iteration)
                           if model.best_iteration is not None else None})
            print(f"{name} {cfg_name}: val IC {vic:.4f}, test IC {tic:.4f}, Sharpe {st['sharpe']:.2f}")

    summary = {c: float(np.mean([t["val_ic"] for t in trials if t["config"] == c])) for c in config.CONFIGS}
    selected = max(summary, key=lambda c: (summary[c], c == "C1"))
    iter_vals = [t["best_iteration"] for t in trials if t["config"] == selected and t["best_iteration"] is not None]
    cfg = dict(config.CONFIGS[selected]); cfg.pop("early_stopping_rounds", None)
    cfg["n_estimators"] = max(1, int(np.median(iter_vals))) if iter_vals else cfg["n_estimators"]

    dev = df[df["date"] <= pd.Timestamp(DEV_END)]
    hold = df[df["date"] >= pd.Timestamp(HOLDOUT_START)]
    model = XGBRanker(**cfg)
    dev_s = dev.sort_values(["date", "ticker"])
    model.fit(dev_s[MODEL_FEATURES], dev_s["label_grade"],
              group=dev_s.groupby("date", sort=True).size().to_numpy(), verbose=False)
    hp = hold[["date", "ticker", "fwd_ret"]].copy()
    hp["pred"] = model.predict(hold[MODEL_FEATURES])

    results = {"trials": trials, "mean_val_ic": summary, "selected": selected,
               "n_trees": cfg["n_estimators"], "coverage": cov,
               "holdout": [HOLDOUT_START, HOLDOUT_END], "note": "EXPLORATORY / survivorship upper bound"}
    for cost in [6, 20, 50]:
        bt = run_backtest(hp[["date", "ticker", "pred"]], top_n=1, cost_bps_side=cost,
                          wide=_wide(), universe_df=_universe())
        s = summarize(bt)
        s["mean_daily_excess_ci95"] = _bootstrap_ci(bt["excess"].to_numpy())
        results[f"holdout_top1_cost{cost}bps"] = s
        bt.to_parquet(OUTDIR / f"backtest_cost{cost}.parquet", index=False)
    results["holdout_rank_ic"] = dict(zip(["mean", "hac_t"], _ic(hp)))
    save_json(OUTDIR / "results.json", results)
    _report(results, hp, hold)
    print(json.dumps({k: v for k, v in results.items() if k.startswith("holdout_top1")}, indent=2, default=str))
    return results


from functools import lru_cache


@lru_cache(maxsize=1)
def _wide():
    p = pd.read_parquet(config.RAW / "prices" / "russell3000_daily.parquet",
                        columns=["date", "ticker", "adj_close"])
    p = p[(p["date"] >= pd.Timestamp("2009-01-01")) & (p["date"] <= pd.Timestamp("2023-06-23"))]
    return p.pivot(index="date", columns="ticker", values="adj_close").sort_index()


@lru_cache(maxsize=1)
def _universe():
    m = pd.read_parquet(config.DERIVED / "russell_membership_pit.parquet")
    return m[["date", "ticker", "in_universe"]]


def _bootstrap_ci(x, n=5000):
    rng = np.random.default_rng(config.SEED)
    T = len(x); out = np.empty(n); p = 1 / 20
    for i in range(n):
        idx = np.empty(T, dtype=np.int64); idx[0] = rng.integers(T)
        for t in range(1, T):
            idx[t] = rng.integers(T) if rng.random() < p else (idx[t - 1] + 1) % T
        out[i] = x[idx].mean()
    return [float(np.quantile(out, .025)), float(np.quantile(out, .975))]


def _report(r, hp, hold):
    lines = ["# Exploratory Russell 3000 price-feature LTR top-1 (FREE DATA)", "",
             "**Status: exploratory / survivorship upper bound. Not a confirmatory result.**", "",
             f"Selected {r['selected']} ({r['n_trees']} trees); holdout {HOLDOUT_START} → {HOLDOUT_END}", "",
             "## Coverage (names with features vs ~3,000 index members)"]
    for c in r["coverage"]:
        lines.append(f"- {c['year']}: {c['avg_names_with_features']:.0f} names")
    lines += ["", "## Holdout top-1", "| cost/side | CAGR | Sharpe | MDD | mean excess | 95% CI |",
              "|---|---|---|---|---|---|"]
    for cost in [6, 20, 50]:
        s = r[f"holdout_top1_cost{cost}bps"]
        lo, hi = s["mean_daily_excess_ci95"]
        lines.append(f"| {cost} bp | {s['cagr']:.2%} | {s['sharpe']:.2f} | {s['max_drawdown']:.2%} | "
                     f"{s['mean_daily_excess']:.4%} | [{lo:.4%}, {hi:.4%}] |")
    lines += ["", "## Trials"]
    for t in r["trials"]:
        lines.append(f"- {t['fold']} {t['config']}: val IC {t['val_ic']:.4f}, test IC {t['test_ic']:.4f}, "
                     f"test Sharpe {t['test_sharpe']:.2f}")
    lines += ["", "## Limitations", "- Current IWV members only: 39% (2010) to 68% (2023) of true membership covered; "
              "4,004 of 6,214 historical members have no free prices.", "- PIT membership is annual snapshots (2013 missing).",
              "- No delisted returns; results are an upper bound. Do not interpret as implementable alpha."]
    (OUTDIR / "report.md").write_text("\n".join(lines))


if __name__ == "__main__":
    t0 = time.time()
    run()
    print(f"elapsed {time.time()-t0:.1f}s")
