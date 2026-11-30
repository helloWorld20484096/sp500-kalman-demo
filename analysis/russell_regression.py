"""EXPLORATORY variant: XGBoost regression on log10(1+forward return), rank by prediction.

Same features, folds, costs and holdout as analysis.russell_study (LTR). The holdout has
already been used for the LTR exploratory run; all results here are exploratory, reported
alongside the LTR results, and cannot support a confirmatory claim.
"""
import json

import numpy as np
import pandas as pd
from xgboost import XGBRegressor

from analysis.russell_study import (DEV_END, DEV_START, FOLDS, HOLDOUT_END, HOLDOUT_START,
                                    OUTDIR, _bootstrap_ci, _ic, _load, _trim, _universe, _wide)
from analysis.backtest import run_backtest, summarize
from analysis.io import save_json
from analysis.russell_study import MODEL_FEATURES
from analysis import config


def _fit_reg(train, val, params):
    train = train.sort_values(["date", "ticker"])
    val = val.sort_values(["date", "ticker"])
    model = XGBRegressor(**params)
    model.fit(train[MODEL_FEATURES], train["target"],
              eval_set=[(val[MODEL_FEATURES], val["target"])], verbose=False)
    return model


def run() -> dict:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df = _load()
    df = df[(df["date"] >= pd.Timestamp(DEV_START)) & (df["date"] <= pd.Timestamp(HOLDOUT_END))].copy()
    df["target"] = np.log10(1 + df["fwd_ret"])
    dates = np.array(sorted(df["date"].unique()))
    idx = {d: i for i, d in enumerate(dates)}

    base = dict(n_estimators=500, learning_rate=0.05, subsample=0.7, colsample_bytree=0.7,
                reg_lambda=1.0, tree_method="hist", random_state=config.SEED, n_jobs=4,
                early_stopping_rounds=30, objective="reg:squarederror", eval_metric="rmse")
    configs = {"C1": {**base, "max_depth": 3, "min_child_weight": 10},
               "C2": {**base, "max_depth": 4, "min_child_weight": 30}}

    trials = []
    for name, spec in FOLDS.items():
        tr = df[(df["date"] >= pd.Timestamp(spec["train"][0])) & (df["date"] <= pd.Timestamp(spec["train"][1]))]
        va = df[(df["date"] >= pd.Timestamp(spec["val"][0])) & (df["date"] <= pd.Timestamp(spec["val"][1]))]
        te = df[(df["date"] >= pd.Timestamp(spec["test"][0])) & (df["date"] <= pd.Timestamp(spec["test"][1]))]
        tr_dates = _trim(dates, idx[va["date"].min()], idx[dates[0]])
        tr = tr[tr["date"] <= tr_dates[-1]] if len(tr_dates) else tr
        va_dates = _trim(dates, idx[te["date"].min()], idx[va["date"].min()])
        va = va[va["date"] <= va_dates[-1]] if len(va_dates) else va
        for cfg_name, cfg in configs.items():
            model = _fit_reg(tr, va, cfg)
            vp = va[["date", "ticker", "fwd_ret"]].copy()
            vp["pred"] = model.predict(va[MODEL_FEATURES])
            tp = te[["date", "ticker", "fwd_ret"]].copy()
            tp["pred"] = model.predict(te[MODEL_FEATURES])
            vic, _ = _ic(vp); tic, _ = _ic(tp)
            bt = run_backtest(tp[["date", "ticker", "pred"]], top_n=1, cost_bps_side=6,
                              wide=_wide(), universe_df=_universe())
            st = summarize(bt)
            trials.append({"fold": name, "config": cfg_name, "val_ic": vic, "test_ic": tic,
                           "test_sharpe": st["sharpe"],
                           "best_iteration": int(model.best_iteration) if model.best_iteration is not None else None})
            print(f"{name} {cfg_name}: val IC {vic:.4f}, test IC {tic:.4f}, Sharpe {st['sharpe']:.2f}")

    summary = {c: float(np.mean([t["val_ic"] for t in trials if t["config"] == c])) for c in configs}
    selected = max(summary, key=lambda c: (summary[c], c == "C1"))
    iters = [t["best_iteration"] for t in trials if t["config"] == selected and t["best_iteration"] is not None]
    cfg = dict(configs[selected]); cfg.pop("early_stopping_rounds", None)
    cfg["n_estimators"] = max(1, int(np.median(iters))) if iters else cfg["n_estimators"]

    dev = df[df["date"] <= pd.Timestamp(DEV_END)]
    hold = df[df["date"] >= pd.Timestamp(HOLDOUT_START)]
    model = XGBRegressor(**cfg)
    dev = dev.sort_values(["date", "ticker"])
    model.fit(dev[MODEL_FEATURES], dev["target"], verbose=False)
    hp = hold[["date", "ticker", "fwd_ret"]].copy()
    hp["pred"] = model.predict(hold[MODEL_FEATURES])

    results = {"variant": "XGBRegressor on log10(1+fwd_ret), rank by prediction",
               "status": "EXPLORATORY; holdout reused from LTR exploratory run",
               "trials": trials, "mean_val_ic": summary, "selected": selected,
               "n_trees": cfg["n_estimators"], "holdout": [HOLDOUT_START, HOLDOUT_END]}
    for cost in [6, 20, 50]:
        bt = run_backtest(hp[["date", "ticker", "pred"]], top_n=1, cost_bps_side=cost,
                          wide=_wide(), universe_df=_universe())
        s = summarize(bt)
        s["mean_daily_excess_ci95"] = _bootstrap_ci(bt["excess"].to_numpy())
        results[f"holdout_top1_cost{cost}bps"] = s
        bt.to_parquet(OUTDIR / f"backtest_regression_cost{cost}.parquet", index=False)
    results["holdout_rank_ic"] = dict(zip(["mean", "hac_t"], _ic(hp)))
    save_json(OUTDIR / "results_regression.json", results)
    _write_report(results)
    print(json.dumps({k: v for k, v in results.items() if k.startswith("holdout_top1")}, indent=2, default=str))
    return results


def _write_report(r):
    lines = ["# Exploratory variant: XGBoost regression on log10(1+return), rank by prediction", "",
             "**Status: exploratory. Holdout 2022-06-24 → 2023-06-23 was already used by the LTR exploratory run; "
             "this is a modeling comparison, not a confirmatory test.**", "",
             f"Selected {r['selected']} ({r['n_trees']} trees). Target: log10(1 + fwd_ret).", "",
             "## Holdout top-1", "| cost/side | CAGR | Sharpe | MDD | mean excess | 95% CI |",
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
    lines += ["", "## Comparison", "See `results.json` (LTR) and `results_regression.json` (this run) for the same "
              "holdout and cost grid. Both are exploratory upper bounds on a 31–62% covered universe."]
    (OUTDIR / "report_regression.md").write_text("\n".join(lines))


if __name__ == "__main__":
    run()
