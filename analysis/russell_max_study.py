"""EXPLORATORY max-period Russell 3000 study (current members only; extreme survivor universe).

Max free history: prices 1962->2026, features from ~1990 (>=300 names with 252d history).
No point-in-time membership before 2010; static current members are used throughout, so this is
an extreme upper-bound experiment. Fixed C1 config for both LTR and log-return regression.
"""
import json
import math
import time

import numpy as np
import pandas as pd
from xgboost import XGBRanker, XGBRegressor

from analysis import config
from analysis.backtest import run_backtest, summarize
from analysis.io import save_json
from analysis.price_features import MODEL_FEATURES, PRICE_FEATURES
from analysis.russell_study import _bootstrap_ci, _ic

OUTDIR = config.RESULTS.parent / "2026-11-30-russell3000-max-exploratory"
DEV_END = "2025-10-31"
HOLDOUT_START = "2025-11-01"
HOLDOUT_END = "2026-11-27"
EMBARGO = 20
FOLDS = {
    "A": {"train_end": "2016-12-31", "val": ("2017-01-01", "2017-12-31"),
          "test": ("2018-01-01", "2019-12-31")},
    "B": {"train_end": "2019-12-31", "val": ("2020-01-01", "2020-12-31"),
          "test": ("2021-01-01", "2022-12-31")},
}
CFG_LTR = dict(config.CONFIGS["C1"])
CFG_REG = dict(objective="reg:squarederror", eval_metric="rmse", n_estimators=500,
               learning_rate=0.05, max_depth=3, min_child_weight=10, subsample=0.7,
               colsample_bytree=0.7, reg_lambda=1.0, tree_method="hist",
               random_state=config.SEED, n_jobs=4, early_stopping_rounds=30)


def _load():
    feats = pd.read_parquet(config.DERIVED / "russell_features_max.parquet")
    labels = pd.read_parquet(config.DERIVED / "russell_labels_max.parquet")
    df = feats.merge(labels[["date", "ticker", "fwd_ret", "label_grade"]],
                     on=["date", "ticker"], how="inner")
    df = df.sort_values(["date", "ticker"]).reset_index(drop=True)
    df["target"] = np.log10(1 + df["fwd_ret"])
    return df


def _trim_dates(dates, idx, boundary, mine):
    return dates[mine:min(boundary - 3, boundary - 1 - EMBARGO) + 1]


def _fit_ltr(tr, va):
    tr = tr.sort_values(["date", "ticker"]); va = va.sort_values(["date", "ticker"])
    m = XGBRanker(**CFG_LTR)
    m.fit(tr[MODEL_FEATURES], tr["label_grade"],
          group=tr.groupby("date", sort=True).size().to_numpy(),
          eval_set=[(va[MODEL_FEATURES], va["label_grade"])],
          eval_group=[va.groupby("date", sort=True).size().to_numpy()], verbose=False)
    return m


def _fit_reg(tr, va):
    tr = tr.sort_values(["date", "ticker"]); va = va.sort_values(["date", "ticker"])
    m = XGBRegressor(**CFG_REG)
    m.fit(tr[MODEL_FEATURES], tr["target"],
          eval_set=[(va[MODEL_FEATURES], va["target"])], verbose=False)
    return m


def run() -> dict:
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df = _load()
    df = df[df["date"] <= pd.Timestamp(HOLDOUT_END)]
    dates = np.array(sorted(df["date"].unique()))
    idx = {d: i for i, d in enumerate(dates)}
    dev_start = dates[0]
    cov = [{"year": int(y), "avg_names": float(g.groupby("date").size().mean())}
           for y, g in df.groupby(df["date"].dt.year)]
    print("coverage:", cov[:6], '...', cov[-4:])

    trials = []
    for name, spec in FOLDS.items():
        tr = df[df["date"] <= pd.Timestamp(spec["train_end"])]
        va = df[(df["date"] >= pd.Timestamp(spec["val"][0])) & (df["date"] <= pd.Timestamp(spec["val"][1]))]
        te = df[(df["date"] >= pd.Timestamp(spec["test"][0])) & (df["date"] <= pd.Timestamp(spec["test"][1]))]
        cut = _trim_dates(dates, idx, idx[pd.Timestamp(spec["val"][0])], 0)
        tr = tr[tr["date"] <= cut[-1]]
        cutv = _trim_dates(dates, idx, idx[pd.Timestamp(spec["test"][0])], idx[pd.Timestamp(spec["val"][0])])
        va = va[va["date"] <= cutv[-1]]
        for variant, fit in [("ltr", _fit_ltr), ("reg", _fit_reg)]:
            m = fit(tr, va)
            vp = va[["date", "ticker", "fwd_ret"]].copy(); vp["pred"] = m.predict(va[MODEL_FEATURES])
            tp = te[["date", "ticker", "fwd_ret"]].copy(); tp["pred"] = m.predict(te[MODEL_FEATURES])
            vic, _ = _ic(vp); tic, _ = _ic(tp)
            bt = run_backtest(tp[["date", "ticker", "pred"]], top_n=1,
                              cost_bps_side=config.COST_BPS_SIDE, wide=_wide(), universe_df=_universe(df))
            st = summarize(bt)
            trials.append({"fold": name, "variant": variant, "val_ic": vic, "test_ic": tic,
                           "test_sharpe": st["sharpe"],
                           "best_iteration": int(m.best_iteration) if m.best_iteration is not None else None})
            print(f"{name} {variant}: val IC {vic:.4f}, test IC {tic:.4f}, Sharpe {st['sharpe']:.2f}")

    dev = df[df["date"] <= pd.Timestamp(DEV_END)]
    hold = df[df["date"] >= pd.Timestamp(HOLDOUT_START)]
    results = {"status": "EXPLORATORY; extreme survivor universe (static current members, no PIT)",
               "dev_start": str(dev_start.date()), "holdout": [HOLDOUT_START, HOLDOUT_END],
               "coverage": cov, "trials": trials}
    for variant, cfg, fit in [("ltr", CFG_LTR, _fit_ltr), ("reg", CFG_REG, None)]:
        cfg = dict(cfg); cfg.pop("early_stopping_rounds", None)
        if variant == "ltr":
            m = XGBRanker(**cfg)
            ds = dev.sort_values(["date", "ticker"])
            m.fit(ds[MODEL_FEATURES], ds["label_grade"],
                  group=ds.groupby("date", sort=True).size().to_numpy(), verbose=False)
        else:
            m = XGBRegressor(**cfg)
            ds = dev.sort_values(["date", "ticker"])
            m.fit(ds[MODEL_FEATURES], ds["target"], verbose=False)
        hp = hold[["date", "ticker", "fwd_ret"]].copy()
        hp["pred"] = m.predict(hold[MODEL_FEATURES])
        results[f"{variant}_holdout_rank_ic"] = dict(zip(["mean", "hac_t"], _ic(hp)))
        for cost in [6, 20, 50]:
            bt = run_backtest(hp[["date", "ticker", "pred"]], top_n=1, cost_bps_side=cost,
                              wide=_wide(), universe_df=_universe(df))
            s = summarize(bt)
            s["mean_daily_excess_ci95"] = _bootstrap_ci(bt["excess"].to_numpy())
            results[f"{variant}_holdout_cost{cost}bps"] = s
    save_json(OUTDIR / "results.json", results)
    _report(results)
    print(json.dumps({k: v for k, v in results.items() if "holdout_cost" in k}, indent=2, default=str))
    return results


def _wide():
    p = pd.read_parquet(config.RAW / "prices" / "russell3000_daily.parquet",
                        columns=["date", "ticker", "adj_close"])
    p = p[p["date"] <= pd.Timestamp(HOLDOUT_END)]
    return p.pivot(index="date", columns="ticker", values="adj_close").sort_index()


def _universe(df):
    return df[["date", "ticker"]].drop_duplicates().assign(in_universe=True)


def _report(r):
    lines = ["# EXPLORATORY max-period Russell 3000 (free data, static current members)", "",
             "**Not confirmatory. Universe is today's IWV membership applied across all history — extreme "
             "survivor bias; no PIT membership before 2010.**", "",
             f"Development starts {r['dev_start']}; holdout {HOLDOUT_START} → {HOLDOUT_END}. Fixed C1 config.", "",
             "## Coverage (names with features, selected years)"]
    cov = {c["year"]: c["avg_names"] for c in r["coverage"]}
    for y in [1990, 1995, 2000, 2005, 2010, 2015, 2020, 2025, 2026]:
        if y in cov:
            lines.append(f"- {y}: {cov[y]:.0f}")
    lines += ["", "## Holdout (top-1)", "| variant | cost/side | CAGR | Sharpe | MDD | mean excess | 95% CI |",
              "|---|---|---|---|---|---|---|"]
    for variant in ["ltr", "reg"]:
        for cost in [6, 20, 50]:
            s = r[f"{variant}_holdout_cost{cost}bps"]
            lo, hi = s["mean_daily_excess_ci95"]
            lines.append(f"| {variant} | {cost} bp | {s['cagr']:.2%} | {s['sharpe']:.2f} | "
                         f"{s['max_drawdown']:.2%} | {s['mean_daily_excess']:.4%} | [{lo:.4%}, {hi:.4%}] |")
    lines += ["", "## Trials"]
    for t in r["trials"]:
        lines.append(f"- {t['fold']} {t['variant']}: val IC {t['val_ic']:.4f}, test IC {t['test_ic']:.4f}, "
                     f"Sharpe {t['test_sharpe']:.2f}")
    lines += ["", "## Limitations", "- Static current-member universe over 1990–2026: delisted/removed names absent; "
              "extreme upper bound.", "- Free Yahoo prices; survivorship, restatement of splits/dividends, and ticker "
              "reuse unaddressed.", "- Exploratory; multiple models/holdout reuse; no confirmatory claim."]
    (OUTDIR / "report.md").write_text("\n".join(lines))


if __name__ == "__main__":
    t0 = time.time(); run(); print(f"elapsed {time.time()-t0:.1f}s")
