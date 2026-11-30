"""Task 4: forward-return labels and within-date decile grades (v2)."""
import numpy as np
import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256


def build_labels() -> pd.DataFrame:
    prices = pd.read_parquet(config.PRICES, columns=["date", "ticker", "adj_close"])
    wide = prices.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    fwd = wide.shift(-2) / wide.shift(-1) - 1
    long = fwd.stack().rename("fwd_ret").reset_index()
    long = long.dropna(subset=["fwd_ret"])

    universe = pd.read_parquet(config.UNIVERSE_PARQUET)
    universe = universe[universe["in_universe"]][["date", "ticker"]]
    labels = long.merge(universe, on=["date", "ticker"], how="inner")
    labels = labels.drop_duplicates(["date", "ticker"])

    counts = labels.groupby("date")["fwd_ret"].transform("size")
    labels = labels[counts >= config.UNIVERSE_MIN].copy()
    pct = labels.groupby("date")["fwd_ret"].rank(pct=True, method="average")
    labels["label_grade"] = np.clip(np.floor(pct * 10), 0, 9).astype(int)

    # Validation: AAPL fwd return on 2024-06-28 equals ratio of stored adjusted closes
    aapl = labels[(labels["ticker"] == "AAPL") & (labels["date"] == "2024-06-28")]
    assert len(aapl) == 1, "AAPL label missing"
    t1 = pd.Timestamp("2024-07-01")
    t2 = pd.Timestamp("2024-07-02")
    a1 = wide.loc[t1, "AAPL"]
    a2 = wide.loc[t2, "AAPL"]
    assert abs(float(aapl["fwd_ret"].iloc[0]) - (a2 / a1 - 1)) < 1e-12
    assert labels.duplicated(["date", "ticker"]).sum() == 0
    print(f"labels: {labels.shape}, dates {labels.date.min().date()}->{labels.date.max().date()}, "
          f"grades {sorted(labels.label_grade.unique())}")
    return labels


def main() -> None:
    labels = build_labels()
    save_parquet(config.LABELS, labels)
    print("sha256:", sha256(config.LABELS))


if __name__ == "__main__":
    main()
