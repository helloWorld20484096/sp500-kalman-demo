"""Build daily and weekly panels for the frozen daily-vs-weekly Kalman study.

Inputs are the immutable union panels. Outputs are new derived artifacts under
data/results/2026-12-07-daily-vs-weekly-kalman/. No existing result is edited.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from analysis import config
from analysis.sp500_price_features import MODEL_FEATURES

RESULTS = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
PRICES = config.DERIVED / "sp500_ndx_union_prices.parquet"
FEATURES = config.DERIVED / "sp500_price_features_ndx_union.parquet"
UNIVERSE = config.DERIVED / "sp500_ndx_union_universe.parquet"

PRICE_START = pd.Timestamp("1996-01-02")
PRICE_END = pd.Timestamp("2026-12-03")       # enough for realized labels
FEATURE_START = pd.Timestamp("1996-01-02")
FEATURE_END = pd.Timestamp("2026-11-30")
RECORD_START = pd.Timestamp("2015-01-01")
RECORD_SIGNAL_END = pd.Timestamp("2026-11-27")


def load_inputs():
    prices = pd.read_parquet(
        PRICES, columns=["date", "ticker", "open", "close", "adj_close"]
    )
    prices = prices[
        (prices["open"] > 0)
        & (prices["close"] > 0)
        & (prices["adj_close"] > 0)
        & prices["date"].between(PRICE_START, PRICE_END)
    ].copy()
    prices["adj_open"] = prices["open"] * prices["adj_close"] / prices["close"]
    prices["adj_close_only"] = prices["adj_close"]

    features = pd.read_parquet(FEATURES)
    features = features[
        features["date"].between(FEATURE_START, FEATURE_END)
    ][["date", "ticker", *MODEL_FEATURES]].copy()

    universe = pd.read_parquet(UNIVERSE)
    universe = universe[
        universe["date"].between(FEATURE_START, FEATURE_END)
    ][["date", "ticker", "in_universe"]].copy()

    return prices, features, universe


def build_panels(prices, features, universe):
    adj_open = (
        prices.pivot(index="date", columns="ticker", values="adj_open")
        .sort_index()
    )
    adj_close = (
        prices.pivot(index="date", columns="ticker", values="adj_close_only")
        .sort_index()
    )
    dates = pd.DatetimeIndex(adj_open.index)
    pos = {d: i for i, d in enumerate(dates)}

    # Daily labels: signal at close t -> open t+1 -> open t+2.
    fwd1 = (
        adj_open.shift(-2) / adj_open.shift(-1) - 1.0
    ).replace([np.inf, -np.inf], np.nan)
    fwd1_cc = (
        adj_close.shift(-2) / adj_close.shift(-1) - 1.0
    ).replace([np.inf, -np.inf], np.nan)

    daily = features.merge(
        universe, on=["date", "ticker"], how="inner"
    )
    daily = daily[daily["in_universe"]].copy()

    def attach(matrix, column):
        stacked = (
            matrix.stack(dropna=True)
            .rename(column)
            .reset_index()
        )
        stacked.columns = ["date", "ticker", column]
        return daily.merge(stacked, on=["date", "ticker"], how="left")

    daily = attach(fwd1, "fwd1")
    daily = attach(fwd1_cc, "fwd1_cc")
    daily = daily[daily["date"] <= RECORD_SIGNAL_END].copy()

    # Weekly signal dates: last trading day of each ISO week.
    dser = pd.Series(dates, index=dates)
    iso = dser.index.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    signal_dates = pd.DatetimeIndex(
        dser.groupby(key).max().sort_values().values
    )
    signal_dates = [
        d for d in signal_dates
        if pos[d] + 6 < len(dates) and d <= RECORD_SIGNAL_END
    ]

    i = np.array([pos[d] for d in signal_dates])
    fwd5 = (
        adj_open.iloc[i + 6].to_numpy()
        / adj_open.iloc[i + 1].to_numpy()
        - 1.0
    )
    fwd5 = np.where(np.isfinite(fwd5), fwd5, np.nan)
    fwd5_cc = (
        adj_close.iloc[i + 6].to_numpy()
        / adj_close.iloc[i + 1].to_numpy()
        - 1.0
    )
    fwd5_cc = np.where(np.isfinite(fwd5_cc), fwd5_cc, np.nan)
    fwd5_long = (
        pd.DataFrame(fwd5, index=signal_dates, columns=adj_open.columns)
        .stack(dropna=True)
        .rename("fwd5")
        .reset_index()
    )
    fwd5_long.columns = ["date", "ticker", "fwd5"]
    fwd5_cc_long = (
        pd.DataFrame(fwd5_cc, index=signal_dates, columns=adj_open.columns)
        .stack(dropna=True)
        .rename("fwd5_cc")
        .reset_index()
    )
    fwd5_cc_long.columns = ["date", "ticker", "fwd5_cc"]

    weekly = features.merge(
        universe, on=["date", "ticker"], how="inner"
    )
    weekly = weekly[
        weekly["in_universe"]
        & weekly["date"].isin(signal_dates)
    ].copy()
    weekly = weekly.merge(fwd5_long, on=["date", "ticker"], how="inner")
    weekly = weekly.merge(fwd5_cc_long, on=["date", "ticker"], how="left")

    return daily, weekly, adj_open, adj_close, dates, signal_dates


def validate(daily, weekly, adj_open, adj_close, dates, signal_dates):
    assert not daily.duplicated(["date", "ticker"]).any()
    assert not weekly.duplicated(["date", "ticker"]).any()
    assert daily["date"].max() <= RECORD_SIGNAL_END
    assert weekly["date"].max() <= RECORD_SIGNAL_END
    assert len(signal_dates) > 500

    # Recompute a handful of labels from the matrices.
    rng = np.random.default_rng(20261207)
    daily_sample = daily.dropna(subset=["fwd1"]).sample(20, random_state=20261207)
    for _, row in daily_sample.iterrows():
        i = dates.get_loc(row["date"])
        expected = adj_open.iloc[i + 2][row["ticker"]] / adj_open.iloc[i + 1][row["ticker"]] - 1
        assert abs(expected - row["fwd1"]) < 1e-10, row

    weekly_sample = weekly.sample(min(20, len(weekly)), random_state=20261207)
    for _, row in weekly_sample.iterrows():
        i = dates.get_loc(row["date"])
        expected = adj_open.iloc[i + 6][row["ticker"]] / adj_open.iloc[i + 1][row["ticker"]] - 1
        assert abs(expected - row["fwd5"]) < 1e-10, row

    assert (daily["date"] >= FEATURE_START).all()
    print(
        f"daily rows={len(daily):,} dates={daily.date.nunique():,} "
        f"weekly rows={len(weekly):,} weeks={weekly.date.nunique():,} "
        f"calendar={len(dates):,} signal_dates={len(signal_dates):,}"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    RESULTS.mkdir(parents=True, exist_ok=True)
    prices, features, universe = load_inputs()
    daily, weekly, adj_open, adj_close, dates, signal_dates = build_panels(
        prices, features, universe
    )
    validate(daily, weekly, adj_open, adj_close, dates, signal_dates)

    if args.check:
        print("panel check passed")
        return

    daily.to_parquet(RESULTS / "daily_panel.parquet", index=False)
    weekly.to_parquet(RESULTS / "weekly_panel.parquet", index=False)
    adj_open.to_parquet(RESULTS / "adj_open.parquet")
    adj_close.to_parquet(RESULTS / "adj_close.parquet")
    pd.DataFrame({"date": dates}).to_parquet(
        RESULTS / "calendar.parquet", index=False
    )
    pd.DataFrame({"signal_date": signal_dates}).to_parquet(
        RESULTS / "weekly_signal_dates.parquet", index=False
    )
    meta = {
        "daily_rows": int(len(daily)),
        "daily_dates": int(daily["date"].nunique()),
        "weekly_rows": int(len(weekly)),
        "weekly_weeks": int(weekly["date"].nunique()),
        "calendar_days": int(len(dates)),
        "calendar_start": str(dates.min().date()),
        "calendar_end": str(dates.max().date()),
        "record_start": str(RECORD_START.date()),
        "record_signal_end": str(RECORD_SIGNAL_END.date()),
        "n_features": len(MODEL_FEATURES),
        "seed": 20261207,
    }
    (RESULTS / "panel_meta.json").write_text(json.dumps(meta, indent=2))
    print(json.dumps(meta, indent=2))


if __name__ == "__main__":
    main()
