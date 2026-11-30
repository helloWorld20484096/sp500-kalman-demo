"""Tasks 6-7: walk-forward training, config selection, final fit, holdout prediction."""
import json
import time

import numpy as np
import pandas as pd
from xgboost import XGBRanker

from analysis import config
from analysis.backtest import run_backtest, summarize
from analysis.features import MODEL_FEATURES
from analysis.io import save_json, save_parquet, sha256


def _load_panel() -> pd.DataFrame:
    feats = pd.read_parquet(config.FEATURES)
    labels = pd.read_parquet(config.LABELS)
    df = feats.merge(labels[["date", "ticker", "fwd_ret", "label_grade"]],
                     on=["date", "ticker"], how="inner")
    df = df.sort_values(["date", "ticker"]).reset_index(drop=True)
    return df


def _spearman_ic(df: pd.DataFrame, pred_col: str = "pred") -> tuple[float, float]:
    ics = (df.groupby("date")
             .apply(lambda g: g[pred_col].corr(g["fwd_ret"], method="spearman"), include_groups=False)
             .dropna())
    if len(ics) == 0:
        return float("nan"), float("nan")
    mean = float(ics.mean())
    # Newey-West HAC standard error on the mean IC
    x = ics.to_numpy()
    n = len(x)
    lag = config.HAC_LAG
    gamma0 = np.var(x, ddof=1)
    var = gamma0
    for lag_i in range(1, min(lag, n - 1) + 1):
        cov = np.cov(x[lag_i:], x[:-lag_i], ddof=1)[0, 1]
        var += 2 * (1 - lag_i / (lag + 1)) * cov
    se = np.sqrt(var / n)
    tstat = mean / se if se > 0 else float("nan")
    return mean, float(tstat)


def _fit_ranker(frame: pd.DataFrame, cfg: dict, val_frame: pd.DataFrame | None):
    features = MODEL_FEATURES
    train = frame.sort_values(["date", "ticker"])
    groups = train.groupby("date", sort=True).size().to_numpy()
    model = XGBRanker(**cfg)
    if val_frame is not None and len(val_frame):
        val = val_frame.sort_values(["date", "ticker"])
        val_groups = val.groupby("date", sort=True).size().to_numpy()
        model.fit(train[features], train["label_grade"], group=groups,
                  eval_set=[(val[features], val["label_grade"])],
                  eval_group=[val_groups], verbose=False)
    else:
        params = dict(cfg)
        params.pop("early_stopping_rounds", None)
        model = XGBRanker(**params)
        model.fit(train[features], train["label_grade"], group=groups, verbose=False)
    return model


def _trim_train(dates: np.ndarray, boundary_idx: int, mine: int) -> np.ndarray:
    # label at date i spans positions i+1..i+2; require i+2 < boundary
    label_safe = boundary_idx - 3
    embargo_safe = boundary_idx - 1 - config.EMBARGO_DAYS
    cutoff = min(label_safe, embargo_safe)
    return dates[mine:cutoff + 1]


def run_development() -> dict:
    df = _load_panel()
    dev = df[(df["date"] >= pd.Timestamp(config.DEV_START)) & (df["date"] <= pd.Timestamp(config.DEV_END))].copy()
    all_dates = np.array(sorted(dev["date"].unique()))
    idx = {d: i for i, d in enumerate(all_dates)}

    trials = []
    selected_per_fold = {}
    for fold_name, spec in config.FOLDS.items():
        tr_start, tr_end = pd.Timestamp(spec["train"][0]), pd.Timestamp(spec["train"][1])
        va_start, va_end = pd.Timestamp(spec["val"][0]), pd.Timestamp(spec["val"][1])
        te_start, te_end = pd.Timestamp(spec["test"][0]), pd.Timestamp(spec["test"][1])

        train_dates = all_dates[(all_dates >= tr_start) & (all_dates <= tr_end)]
        val_dates = all_dates[(all_dates >= va_start) & (all_dates <= va_end)]
        test_dates = all_dates[(all_dates >= te_start) & (all_dates <= te_end)]
        assert len(train_dates) and len(val_dates) and len(test_dates)

        b_val = idx[val_dates[0]]
        train_dates = _trim_train(all_dates, b_val, 0)
        train_dates = train_dates[(train_dates >= tr_start) & (train_dates <= tr_end)]
        b_test = idx[test_dates[0]]
        val_dates = _trim_train(all_dates, b_test, idx[val_dates[0]])
        val_dates = val_dates[(val_dates >= va_start) & (val_dates <= va_end)]

        tr = dev[dev["date"].isin(train_dates)]
        va = dev[dev["date"].isin(val_dates)]
        te = dev[dev["date"].isin(test_dates)]
        assert not set(te["date"]).intersection(set(tr["date"]))
        assert not set(va["date"]).intersection(set(tr["date"]))

        for cfg_name, cfg in config.CONFIGS.items():
            model = _fit_ranker(tr, cfg, va)
            va_pred = va[["date", "ticker"]].copy()
            va_pred["pred"] = model.predict(va[MODEL_FEATURES])
            te_pred = te[["date", "ticker"]].copy()
            te_pred["pred"] = model.predict(te[MODEL_FEATURES])
            va_ic, va_t = _spearman_ic(va_pred.merge(va[["date", "ticker", "fwd_ret"]], on=["date", "ticker"]))
            te_ic, te_t = _spearman_ic(te_pred.merge(te[["date", "ticker", "fwd_ret"]], on=["date", "ticker"]))
            bt = run_backtest(te_pred, top_n=1, cost_bps_side=config.COST_BPS_SIDE)
            st = summarize(bt)
            trials.append({
                "fold": fold_name, "config": cfg_name,
                "best_iteration": (int(model.best_iteration)
                                   if model.best_iteration is not None else cfg["n_estimators"]),
                "val_ic": va_ic, "val_ic_t": va_t,
                "test_ic": te_ic, "test_ic_t": te_t,
                "test_sharpe": st["sharpe"], "test_cagr": st["cagr"],
                "test_mean_excess": st["mean_daily_excess"],
                "train_dates": [str(train_dates[0].date()), str(train_dates[-1].date())],
                "val_dates": [str(val_dates[0].date()), str(val_dates[-1].date())],
                "test_dates": [str(test_dates[0].date()), str(test_dates[-1].date())],
            })
            print(f"fold {fold_name} {cfg_name}: val IC={va_ic:.4f} (t={va_t:.2f}), "
                  f"test IC={te_ic:.4f}, test Sharpe={st['sharpe']:.2f}, best_iter={model.best_iteration}")
            selected_per_fold[(fold_name, cfg_name)] = (va_pred, te_pred, model)

    # Selection: highest mean validation IC across folds; tie -> C1
    summary = {}
    for cfg_name in config.CONFIGS:
        ics = [t["val_ic"] for t in trials if t["config"] == cfg_name]
        summary[cfg_name] = float(np.mean(ics))
    selected = max(summary, key=lambda c: (summary[c], c == "C1"))
    out = {"trials": trials, "mean_val_ic": summary, "selected": selected}
    save_json(config.DEV_TRIALS, out)
    save_json(config.SELECTED_CONFIG, {"selected": selected, "mean_val_ic": summary})
    print("selection:", selected, summary)
    return out


def run_final() -> dict:
    df = _load_panel()
    dev = df[(df["date"] >= pd.Timestamp(config.DEV_START)) & (df["date"] <= pd.Timestamp(config.DEV_END))]
    holdout = df[(df["date"] >= pd.Timestamp(config.HOLDOUT_START)) & (df["date"] <= pd.Timestamp(config.HOLDOUT_END))]
    assert len(holdout), "holdout empty"
    assert not set(dev["date"]).intersection(set(holdout["date"])), "holdout leaked into development"

    trials = json.loads(config.DEV_TRIALS.read_text()) if config.DEV_TRIALS.exists() else None
    assert trials is not None, "run development first"
    selected = trials["selected"]
    iter_vals = [t["best_iteration"] for t in trials["trials"] if t["config"] == selected]
    n_trees = int(np.median(iter_vals)) if iter_vals else config.CONFIGS[selected]["n_estimators"]

    cfg = dict(config.CONFIGS[selected])
    cfg.pop("early_stopping_rounds", None)
    cfg["n_estimators"] = max(1, n_trees)
    model = XGBRanker(**cfg)
    train = dev.sort_values(["date", "ticker"])
    groups = train.groupby("date", sort=True).size().to_numpy()
    model.fit(train[MODEL_FEATURES], train["label_grade"], group=groups, verbose=False)

    preds = holdout[["date", "ticker"]].copy()
    preds["pred"] = model.predict(holdout[MODEL_FEATURES])
    save_parquet(config.HOLDOUT_PREDICTIONS, preds)
    lock = {
        "created_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "selected_config": selected,
        "n_estimators": cfg["n_estimators"],
        "sha256": sha256(config.HOLDOUT_PREDICTIONS),
        "holdout_range": [config.HOLDOUT_START, config.HOLDOUT_END],
        "dev_range": [config.DEV_START, config.DEV_END],
        "assertion_no_overlap": True,
        "trials_file_sha256": sha256(config.DEV_TRIALS),
    }
    save_json(config.HOLDOUT_LOCK, lock)
    print(f"final fit: {selected}, trees={cfg['n_estimators']}, holdout preds={len(preds)}, sha256={lock['sha256'][:16]}...")
    return lock


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "final":
        run_final()
    else:
        run_development()
