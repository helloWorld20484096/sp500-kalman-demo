"""EXPLORATORY max-period S&P 500 price-feature study (current 503 members, PIT membership).

Free data only: delisted/removed members absent -> survivorship upper bound. LTR vs log-return
regression, fixed C1, costs 6/20/50 bp, single last-12-months holdout. Not confirmatory.
"""
import json
import os
import time

import numpy as np
import pandas as pd
from xgboost import XGBRanker, XGBRegressor

from analysis import config
from analysis.backtest import run_backtest, summarize
from analysis.io import save_json
from analysis.russell_study import _bootstrap_ci, _ic
from analysis.sp500_price_features import MODEL_FEATURES

FEATURES_FILE = os.environ.get("SP500_FEATURES_FILE",
                               str(config.DERIVED / "sp500_price_features.parquet"))
LABELS_FILE = os.environ.get("SP500_LABELS_FILE",
                             str(config.DERIVED / "sp500_price_labels.parquet"))
UNIVERSE_FILE = os.environ.get("SP500_UNIVERSE_FILE", str(config.UNIVERSE_PARQUET))
PRICE_FILE = os.environ.get("SP500_PRICE_FILE", str(config.PRICES))
OUTDIR = config.RESULTS.parent / os.environ.get("SP500_OUTDIR", "2026-11-30-sp500-price-max-exploratory")
DEV_END = "2025-10-31"
HOLDOUT_START = "2025-11-01"
HOLDOUT_END = "2026-11-27"
EMBARGO = 20
FOLDS = {
    "A": {"train_end": "2012-12-31", "val": ("2013-01-01", "2013-12-31"),
          "test": ("2014-01-01", "2015-12-31")},
    "B": {"train_end": "2015-12-31", "val": ("2016-01-01", "2016-12-31"),
          "test": ("2017-01-01", "2019-12-31")},
}
CFG_LTR = dict(config.CONFIGS["C1"])
CFG_REG = dict(objective="reg:squarederror", eval_metric="rmse", n_estimators=500,
               learning_rate=0.05, max_depth=3, min_child_weight=10, subsample=0.7,
               colsample_bytree=0.7, reg_lambda=1.0, tree_method="hist",
               random_state=config.SEED, n_jobs=4, early_stopping_rounds=30)


def _load():
    f = pd.read_parquet(FEATURES_FILE)
    l = pd.read_parquet(LABELS_FILE)
    df = f.merge(l[["date", "ticker", "fwd_ret", "label_grade"]], on=["date", "ticker"], how="inner")
    df = df.sort_values(["date", "ticker"]).reset_index(drop=True)
    df["target"] = np.log10(1 + df["fwd_ret"])
    df = df[np.isfinite(df["target"])].reset_index(drop=True)  # drop 1+r<=0 data artifacts
    return df


def _pos_on_or_after(dates, ts) -> int:
    return int(np.searchsorted(dates, np.datetime64(pd.Timestamp(ts)), side="left"))


def _trim(dates, idx, boundary, mine):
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


def run():
    OUTDIR.mkdir(parents=True, exist_ok=True)
    df = _load()
    df = df[df["date"] <= pd.Timestamp(HOLDOUT_END)]
    dates = np.array(sorted(df["date"].unique()))
    idx = {d: i for i, d in enumerate(dates)}
    cov = [{"year": int(y), "avg_names": float(g.groupby("date").size().mean())}
           for y, g in df.groupby(df["date"].dt.year)]
    print("start:", dates[0].date(), "| coverage:", cov[:3], cov[-2:])

    trials = []
    for name, spec in FOLDS.items():
        tr = df[df["date"] <= pd.Timestamp(spec["train_end"])]
        va = df[(df["date"] >= pd.Timestamp(spec["val"][0])) & (df["date"] <= pd.Timestamp(spec["val"][1]))]
        te = df[(df["date"] >= pd.Timestamp(spec["test"][0])) & (df["date"] <= pd.Timestamp(spec["test"][1]))]
        val_pos = _pos_on_or_after(dates, spec["val"][0])
        test_pos = _pos_on_or_after(dates, spec["test"][0])
        tr = tr[tr["date"] <= _trim(dates, idx, val_pos, 0)[-1]]
        va = va[va["date"] <= _trim(dates, idx, test_pos, val_pos)[-1]]
        for variant, fit in [("ltr", _fit_ltr), ("reg", _fit_reg)]:
            m = fit(tr, va)
            vp = va[["date", "ticker", "fwd_ret"]].copy(); vp["pred"] = m.predict(va[MODEL_FEATURES])
            tp = te[["date", "ticker", "fwd_ret"]].copy(); tp["pred"] = m.predict(te[MODEL_FEATURES])
            vic, _ = _ic(vp); tic, _ = _ic(tp)
            bt = run_backtest(tp[["date", "ticker", "pred"]], top_n=1, cost_bps_side=6,
                              wide=_wide(), universe_df=_universe())
            st = summarize(bt)
            trials.append({"fold": name, "variant": variant, "val_ic": vic, "test_ic": tic,
                           "test_sharpe": st["sharpe"],
                           "best_iteration": int(m.best_iteration) if m.best_iteration is not None else None})
            print(f"{name} {variant}: val IC {vic:.4f}, test IC {tic:.4f}, Sharpe {st['sharpe']:.2f}")

    dev = df[df["date"] <= pd.Timestamp(DEV_END)]
    hold = df[df["date"] >= pd.Timestamp(HOLDOUT_START)]
    results = {"status": "EXPLORATORY; current-503 survivor universe; not confirmatory",
               "dev_start": str(dates[0].date()), "holdout": [HOLDOUT_START, HOLDOUT_END],
               "coverage": cov, "trials": trials}
    for variant in ["ltr", "reg"]:
        if variant == "ltr":
            cfg = dict(CFG_LTR); cfg.pop("early_stopping_rounds", None)
            m = XGBRanker(**cfg)
            ds = dev.sort_values(["date", "ticker"])
            m.fit(ds[MODEL_FEATURES], ds["label_grade"],
                  group=ds.groupby("date", sort=True).size().to_numpy(), verbose=False)
        else:
            cfg = dict(CFG_REG); cfg.pop("early_stopping_rounds", None)
            m = XGBRegressor(**cfg)
            ds = dev.sort_values(["date", "ticker"])
            m.fit(ds[MODEL_FEATURES], ds["target"], verbose=False)
        hp = hold[["date", "ticker", "fwd_ret"]].copy()
        hp["pred"] = m.predict(hold[MODEL_FEATURES])
        results[f"{variant}_holdout_rank_ic"] = dict(zip(["mean", "hac_t"], _ic(hp)))
        for cost in [6, 20, 50]:
            bt = run_backtest(hp[["date", "ticker", "pred"]], top_n=1, cost_bps_side=cost,
                              wide=_wide(), universe_df=_universe())
            s = summarize(bt); s["mean_daily_excess_ci95"] = _bootstrap_ci(bt["excess"].to_numpy())
            results[f"{variant}_holdout_cost{cost}bps"] = s
    save_json(OUTDIR / "results.json", results)
    _report(results)
    print(json.dumps({k: v for k, v in results.items() if "holdout_cost" in k}, indent=2, default=str))
    return results


def _wide():
    p = pd.read_parquet(PRICE_FILE, columns=["date", "ticker", "adj_close"])
    p = p[(p["date"] >= pd.Timestamp("1994-01-01")) & (p["date"] <= pd.Timestamp(HOLDOUT_END))]
    return p.pivot(index="date", columns="ticker", values="adj_close").sort_index()


def _universe():
    u = pd.read_parquet(UNIVERSE_FILE)
    return u[u["in_universe"]][["date", "ticker", "in_universe"]]


def _report(r):
    lines = ["# EXPLORATORY max-period S&P 500 price-feature study (free data)", "",
             "**Not confirmatory: PIT membership with 268 recovered past members; genuinely delisted "
             "names remain absent (coverage by year below).**", "",
             f"Development starts {r['dev_start']}; holdout {HOLDOUT_START} → {HOLDOUT_END}. Fixed C1. "
             "LTR = rank:pairwise; REG = XGBRegressor on log10(1+return).", "",
             "## Coverage (names with features)"]
    cov = {c["year"]: c["avg_names"] for c in r["coverage"]}
    for y in [1996, 2000, 2005, 2010, 2013, 2015, 2020, 2025, 2026]:
        if y in cov:
            lines.append(f"- {y}: {cov[y]:.0f} (index ~500; survivor subset)")
    lines += ["", "## Holdout (top-1)", "| variant | cost/side | CAGR | Sharpe | MDD | mean excess | 95% CI |",
              "|---|---|---|---|---|---|---|"]
    for v in ["ltr", "reg"]:
        for c in [6, 20, 50]:
            s = r[f"{v}_holdout_cost{c}bps"]; lo, hi = s["mean_daily_excess_ci95"]
            lines.append(f"| {v} | {c} bp | {s['cagr']:.2%} | {s['sharpe']:.2f} | {s['max_drawdown']:.2%} | "
                         f"{s['mean_daily_excess']:.4%} | [{lo:.4%}, {hi:.4%}] |")
    lines += ["", "## Trials"]
    for t in r["trials"]:
        lines.append(f"- {t['fold']} {t['variant']}: val IC {t['val_ic']:.4f}, test IC {t['test_ic']:.4f}, "
                     f"Sharpe {t['test_sharpe']:.2f}")
    cov_note = "coverage vs true spell-defined membership unavailable"
    cov_file = config.DERIVED / "sp500_member_coverage.json"
    if cov_file.exists():
        cj = json.loads(cov_file.read_text())["yearly"]
        picks = {y: cj[str(y)]["coverage"] for y in (1996, 2010, 2020, 2026) if str(y) in cj}
        cov_note = ", ".join(f"{y}: {v:.0%}" for y, v in picks.items())
    lines += ["", "## Limitations", f"- PIT membership coverage (true members with data): {cov_note}. "
              "Unrecovered delisted names remain absent.", "- Yahoo adjusted prices; no delisting returns; "
              "recovered past members may include ticker-reuse mismatches.", "- Results are an exploratory "
              "upper bound and cannot support a confirmatory claim."]
    (OUTDIR / "report.md").write_text("\n".join(lines))


if __name__ == "__main__":
    t0 = time.time(); run(); print(f"elapsed {time.time()-t0:.1f}s")
