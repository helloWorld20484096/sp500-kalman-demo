"""Build the overnight/intraday component panel.

Component labels (per stock-day, feature date t):
- overnight: close t -> open t+1
- intraday:  open t+1 -> close t+1
- combined:  open t+1 -> open t+2

The overnight arm uses features through close t-1 (``lag1_*``); the intraday
and combined arms use close t features (``f_*``).
"""
from __future__ import annotations

import argparse
import json

import numpy as np
import pandas as pd

from analysis import config
from analysis.sp500_price_features import MODEL_FEATURES

OUT = config.DERIVED / "overnight_intraday"
PRICES = config.DERIVED / "sp500_ndx_union_prices.parquet"
FEATURES = config.DERIVED / "sp500_price_features_ndx_union.parquet"
UNIVERSE = config.DERIVED / "sp500_ndx_union_universe.parquet"


def build():
    p = pd.read_parquet(
        PRICES, columns=["date", "ticker", "open", "close", "adj_close"]
    )
    p = p[
        (p["open"] > 0)
        & (p["close"] > 0)
        & (p["adj_close"] > 0)
        & p["date"].between("1996-01-02", "2026-12-03")
    ].copy()
    p["adj_open"] = p["open"] * p["adj_close"] / p["close"]
    op = p.pivot(index="date", columns="ticker", values="adj_open").sort_index()
    cl = p.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    dates = pd.DatetimeIndex(op.index)

    overnight = op.shift(-1) / cl - 1.0
    intraday = cl.shift(-1) / op.shift(-1) - 1.0
    combined = op.shift(-2) / op.shift(-1) - 1.0
    ok_identity = (
        (1.0 + combined) - (1.0 + intraday) * (1.0 + overnight.shift(-1))
    ).abs()
    identity_max = float(np.nanmax(ok_identity.to_numpy()))

    def long(mat, name):
        s = mat.stack(dropna=True).rename(name).reset_index()
        s.columns = ["date", "ticker", name]
        return s

    labels = long(overnight, "overnight")
    labels = labels.merge(long(intraday, "intraday"), on=["date", "ticker"], how="outer")
    labels = labels.merge(long(combined, "combined"), on=["date", "ticker"], how="outer")

    feats = pd.read_parquet(FEATURES)
    feats = feats[["date", "ticker"] + MODEL_FEATURES].sort_values(["ticker", "date"])
    for c in MODEL_FEATURES:
        feats[f"lag1_{c}"] = feats.groupby("ticker")[c].shift(1)

    panel = labels.merge(feats, on=["date", "ticker"], how="inner")
    uni = pd.read_parquet(UNIVERSE, columns=["date", "ticker", "in_universe"])
    panel = panel.merge(uni, on=["date", "ticker"], how="inner")
    panel = panel[panel["in_universe"]].copy()

    pos = {d: i for i, d in enumerate(dates)}
    def shift_date(d, k):
        i = pos.get(d)
        return dates[i + k] if i is not None and i + k < len(dates) else pd.NaT
    panel["overnight_entry"] = panel["date"]
    panel["overnight_exit"] = panel["date"].map(
        lambda x: shift_date(pd.Timestamp(x), 1)
    )
    panel["intraday_entry"] = panel["date"].map(
        lambda x: shift_date(pd.Timestamp(x), 1)
    )
    panel["intraday_exit"] = panel["date"].map(
        lambda x: shift_date(pd.Timestamp(x), 1)
    )
    panel["combined_entry"] = panel["date"].map(
        lambda x: shift_date(pd.Timestamp(x), 1)
    )
    panel["combined_exit"] = panel["date"].map(
        lambda x: shift_date(pd.Timestamp(x), 2)
    )
    panel = panel.dropna(
        subset=[
            "overnight_entry", "overnight_exit",
            "intraday_entry", "intraday_exit",
            "combined_entry", "combined_exit",
        ]
    )
    panel = panel.sort_values(["date", "ticker"]).reset_index(drop=True)
    return panel, dates, identity_max


def check(panel: pd.DataFrame, dates: pd.DatetimeIndex, identity_max: float) -> None:
    print(f"panel rows: {len(panel)}")
    print(f"dates: {panel['date'].min()} -> {panel['date'].max()} ({len(dates)} days)")
    print(f"identity max abs error: {identity_max:.2e}")
    for name in ["overnight", "intraday", "combined"]:
        s = panel[name].dropna()
        q = s.quantile([0.001, 0.01, 0.5, 0.99, 0.999])
        print(
            f"{name}: n={len(s)} mean={s.mean():.6f} sd={s.std():.6f} "
            f"q001={q[0.001]:.4f} q01={q[0.01]:.4f} "
            f"q99={q[0.99]:.4f} q999={q[0.999]:.4f}"
        )
        assert np.isfinite(s).all(), name
        assert q[0.01] > -0.5 and q[0.99] < 0.5, name
    # feature lag check on a sample ticker
    tick = panel["ticker"].iloc[0]
    sub = panel[panel["ticker"] == tick].sort_values("date")
    if len(sub) >= 3:
        f = sub.iloc[1][MODEL_FEATURES].to_numpy(float)
        lag = sub.iloc[2][[f"lag1_{c}" for c in MODEL_FEATURES]].to_numpy(float)
        assert np.allclose(f, lag, equal_nan=True), "lag1 feature mismatch"
    sizes = panel.groupby("date")["ticker"].nunique()
    print(f"cross-section size: min={sizes.min()} median={int(sizes.median())}")
    assert sizes.median() >= 50
    assert identity_max < 1e-8
    print("structure checks: PASS")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    panel, dates, identity_max = build()
    if args.check:
        check(panel, dates, identity_max)
        return
    OUT.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(OUT / "panel.parquet", index=False)
    pd.DataFrame({"date": dates}).to_parquet(OUT / "calendar.parquet", index=False)
    (OUT / "coverage.json").write_text(
        json.dumps(
            {
                "rows": int(len(panel)),
                "dates": int(len(dates)),
                "identity_max_abs_error": identity_max,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"wrote {OUT / 'panel.parquet'} ({len(panel)} rows)")


if __name__ == "__main__":
    main()
