"""Task 5: mandatory ground-truth validation on simulated data (no real outcomes)."""
import numpy as np
import pandas as pd
from xgboost import XGBRanker

from analysis import config
from analysis.backtest import run_backtest
from analysis.features import _winsorize_rank
from analysis.io import save_json, save_parquet

FEATS = [f"f{i}" for i in range(10)]


def _make_panel(signal: float, seed: int = config.SEED) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rows = []
    for d in range(400):
        X = rng.normal(size=(500, 10))
        ret = signal * np.tanh(X[:, 0]) + rng.normal(scale=0.02, size=500)
        df = pd.DataFrame(X, columns=FEATS)
        df["date"] = pd.Timestamp("2020-01-01") + pd.Timedelta(days=d)
        df["ret"] = ret
        rows.append(df)
    return pd.concat(rows, ignore_index=True)


def _run(signal: float) -> float:
    df = _make_panel(signal)
    df["ticker"] = np.tile([f"T{i:03d}" for i in range(500)], 400)
    df = df.sort_values(["date", "ticker"])
    # reuse the production transform
    df = _winsorize_rank(df, FEATS)
    grades = df.groupby("date")["ret"].rank(pct=True)
    df["grade"] = np.clip(np.floor(grades * 10), 0, 9).astype(int)

    dates = sorted(df["date"].unique())
    train = df[df["date"].isin(dates[:280])].sort_values(["date", "ticker"])
    test = df[df["date"].isin(dates[280:])].sort_values(["date", "ticker"])
    cfg = dict(config.CONFIGS["C1"])
    cfg.pop("early_stopping_rounds", None)
    cfg["n_estimators"] = 200
    model = XGBRanker(**cfg)
    groups = train.groupby("date", sort=True).size().to_numpy()
    model.fit(train[FEATS], train["grade"], group=groups, verbose=False)
    test = test.copy()
    test["pred"] = model.predict(test[FEATS])
    ics = (test.groupby("date")
             .apply(lambda g: g["pred"].corr(g["ret"], method="spearman"), include_groups=False)
             .dropna())
    return float(ics.mean())


def _closed_form_backtest() -> None:
    dates = pd.date_range("2021-01-01", periods=5, freq="B")
    wide = pd.DataFrame({"A": [100.0, 110.0, 121.0, 133.1, 146.41],
                         "B": [100.0, 100.0, 100.0, 100.0, 100.0]}, index=dates)
    universe = pd.DataFrame({"date": np.repeat(dates, 2), "ticker": ["A", "B"] * 5,
                             "in_universe": True})
    preds = pd.DataFrame({
        "date": [dates[0], dates[1], dates[2]],
        "ticker": ["A", "A", "B"],
        "pred": [1.0, 1.0, 1.0],
    })
    bt = run_backtest(preds, top_n=1, cost_bps_side=6, wide=wide, universe_df=universe)
    # date0: pick A, return 121/110-1 (dates 1->2); first buy cost 12bp
    r0 = 121.0 / 110.0 - 1 - 12 / 1e4
    assert abs(bt.iloc[0]["net"] - r0) < 1e-12, (bt.iloc[0]["net"], r0)
    # date1: pick A unchanged -> no cost; return 133.1/121-1
    r1 = 133.1 / 121.0 - 1
    assert abs(bt.iloc[1]["net"] - r1) < 1e-12
    # date2: switch A->B -> cost 12bp
    r2 = 100.0 / 100.0 - 1 - 12 / 1e4
    assert abs(bt.iloc[2]["net"] - r2) < 1e-12


def main() -> None:
    signal_ic = _run(signal=0.15)
    null_ic = _run(signal=0.0)
    _closed_form_backtest()
    print(f"signal mean rank IC: {signal_ic:.4f} (assert >0.10)")
    print(f"null   mean rank IC: {null_ic:.4f} (assert |.|<0.02)")
    assert signal_ic > 0.10, "pipeline failed to recover known signal"
    assert abs(null_ic) < 0.02, "pipeline produced spurious signal on noise"
    save_json(config.DERIVED / "sim_validation.json",
              {"signal_ic": signal_ic, "null_ic": null_ic, "closed_form_backtest": "pass"})


if __name__ == "__main__":
    main()
