"""Build the eligible sector panel for the sector-varying Kalman study.

Reads the immutable union price/feature/universe files and writes:

- ``data/derived/sector_kalman/panel.parquet``: one row per eligible
  stock-week, with sector, ``fwd5``, the 30 price features, and the 10 sector
  dummies rebuilt from the assigned sector.
- ``data/derived/sector_kalman/calendar.parquet``: the daily trading calendar.
- ``data/derived/sector_kalman/coverage.json``: label coverage and sector
  counts (structure only).
"""
from __future__ import annotations

import argparse
import json

import pandas as pd

from analysis import config
from analysis.ndx_union_kalman_study import weekly_panel
from analysis.sp500_price_features import PRICE_FEATURES, SECTORS

OUT = config.DERIVED / "sector_kalman"
UNIVERSE = config.DERIVED / "sp500_ndx_union_universe.parquet"
FEATURES = config.DERIVED / "sp500_price_features_ndx_union.parquet"
MIN_SECTOR_NAMES = 15

DUMMIES = [f"sector_{s.replace(' ', '_')}" for s in SECTORS[:-1]]


def build():
    lab, adj, dates = weekly_panel()
    feats = pd.read_parquet(FEATURES)
    uni_raw = pd.read_parquet(
        UNIVERSE, columns=["date", "ticker", "in_universe", "sector"]
    )
    uni_raw["date"] = pd.to_datetime(uni_raw["date"])

    # Map every daily date to its ISO-week signal date.
    iso = dates.isocalendar()
    week_key = pd.Series(
        iso["year"].astype(str) + "-" + iso["week"].astype(str), index=dates
    )
    week_to_signal = pd.Series(dates, index=dates).groupby(week_key).max()

    uni = uni_raw[uni_raw["in_universe"] & uni_raw["sector"].notna()].copy()
    uni["signal_date"] = (
        uni["date"].map(week_key).map(week_to_signal)
    )
    uni = uni.dropna(subset=["signal_date"])
    counts = (
        uni.groupby(["signal_date", "sector"])["ticker"]
        .nunique()
        .rename("n_sector")
        .reset_index()
    )
    eligible = counts[counts["n_sector"] >= MIN_SECTOR_NAMES].copy()

    panel = lab.rename(columns={"fwd_ret": "fwd5"}).merge(
        feats, on=["date", "ticker"], how="inner"
    )
    panel = panel.merge(
        uni[["signal_date", "ticker", "sector"]].rename(
            columns={"signal_date": "date"}
        ),
        on=["date", "ticker"],
        how="left",
    )
    panel = panel.merge(
        eligible[["signal_date", "sector", "n_sector"]].rename(
            columns={"signal_date": "date"}
        ),
        on=["date", "sector"],
        how="inner",
    )
    for name in DUMMIES:
        sector_name = name.removeprefix("sector_").replace("_", " ")
        panel[name] = (panel["sector"] == sector_name).astype(float)
    panel["fwd5"] = pd.to_numeric(panel["fwd5"], errors="coerce")
    panel = panel.dropna(subset=["fwd5", "sector"])

    cols = (
        ["date", "ticker", "sector", "fwd5", "n_sector"]
        + PRICE_FEATURES
        + DUMMIES
    )
    panel = panel[cols].sort_values(["date", "ticker"]).reset_index(drop=True)
    return panel, adj, dates, uni_raw, counts


def coverage_summary(uni_raw: pd.DataFrame, counts: pd.DataFrame) -> dict:
    uni = uni_raw[uni_raw["in_universe"]].copy()
    uni["year"] = uni["date"].dt.year
    by_year = (
        uni.groupby("year")["sector"]
        .apply(lambda s: float(s.notna().mean()))
        .to_dict()
    )
    labelled = uni.dropna(subset=["sector"])
    sector_counts = (
        labelled.groupby(["year", "sector"])["ticker"]
        .nunique()
        .unstack(fill_value=0)
        .to_dict(orient="index")
    )
    return {
        "label_coverage_by_year": {int(k): v for k, v in by_year.items()},
        "sector_name_counts_by_year": {
            int(y): {s: int(n) for s, n in row.items()}
            for y, row in sector_counts.items()
        },
        "sector_weeks_total": int(len(counts)),
        "sector_weeks_below_15": int((counts["n_sector"] < 15).sum()),
        "sector_weeks_below_30": int((counts["n_sector"] < 30).sum()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    panel, adj, dates, uni_raw, counts = build()
    coverage = coverage_summary(uni_raw, counts)

    if args.check:
        print(f"panel rows: {len(panel)}")
        print(f"dates: {panel['date'].min()} -> {panel['date'].max()}")
        print(f"sectors: {panel['sector'].nunique()}")
        print(f"rows per sector:\n{panel['sector'].value_counts()}")
        print(f"min sector-week names: {panel['n_sector'].min()}")
        print(f"feature null share: {panel[PRICE_FEATURES].isna().mean().mean():.4f}")
        print(f"records 2015+: {panel[panel['date'] >= '2015-01-01'].shape[0]}")
        print(json.dumps(coverage["label_coverage_by_year"], indent=2))
        assert panel["sector"].notna().all()
        assert panel["fwd5"].notna().all()
        assert panel["n_sector"].min() >= MIN_SECTOR_NAMES
        assert panel["date"].min() >= pd.Timestamp("1996-01-01")
        assert panel["sector"].nunique() == len(SECTORS)
        return

    OUT.mkdir(parents=True, exist_ok=True)
    panel.to_parquet(OUT / "panel.parquet", index=False)
    pd.DataFrame({"date": dates}).to_parquet(OUT / "calendar.parquet", index=False)
    (OUT / "coverage.json").write_text(
        json.dumps(coverage, indent=2), encoding="utf-8"
    )
    print(f"wrote {OUT / 'panel.parquet'} ({len(panel)} rows)")
    print(f"wrote {OUT / 'calendar.parquet'} ({len(dates)} dates)")
    print(f"wrote {OUT / 'coverage.json'}")


if __name__ == "__main__":
    main()
