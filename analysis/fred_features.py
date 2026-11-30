"""FRED macro regime features aligned to weekly signal dates.

Free FRED CSV downloads (no API key). Publication lags approximate availability:
daily 1 day, weekly 7 days, monthly 45 days. FRED values are final-vintage (revisions
not modelled); use ALFRED vintages for a fully point-in-time study.
"""
from pathlib import Path

import numpy as np
import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256

FRED_DIR = config.RAW / "fred"
OUT = config.DERIVED / "fred_weekly.parquet"

# id: (frequency, transform, lag_days, feature_name)
SERIES = {
    "T10Y2Y": ("D", "level", 1, "term_spread"),
    "T10Y3M": ("D", "level", 1, "term_3m"),
    "BAA10Y": ("D", "level", 1, "credit_baa"),
    "VIXCLS": ("D", "log", 1, "vix_log"),
    "NFCI": ("W", "level", 7, "nfci"),
    "DFF": ("D", "chg91", 1, "dff_chg"),
    "DGS10": ("D", "chg91", 1, "dgs10_chg"),
    "DTWEXBGS": ("D", "ret91", 1, "dollar_ret"),
    "DCOILWTICO": ("D", "ret91", 1, "oil_ret"),
    "CPIAUCSL": ("M", "yoy", 45, "cpi_yoy"),
    "UNRATE": ("M", "level", 45, "unrate"),
    "INDPRO": ("M", "yoy", 45, "indpro_yoy"),
    "UMCSENT": ("M", "level", 45, "umich"),
    "ICSA": ("W", "logchg4", 7, "claims_chg"),
    "WALCL": ("W", "logchg52", 7, "walcl_yoy"),
    "PAYEMS": ("M", "yoy", 45, "payrolls_yoy"),
}


def _load(series_id: str) -> pd.Series:
    df = pd.read_csv(FRED_DIR / f"{series_id}.csv")
    date_col, value_col = df.columns[0], df.columns[1]
    s = pd.Series(pd.to_numeric(df[value_col], errors="coerce").to_numpy(),
                  index=pd.to_datetime(df[date_col]), name=series_id)
    return s.dropna().sort_index()


def _transform(s: pd.Series, how: str) -> pd.Series:
    if how == "level":
        return s
    if how == "log":
        return np.log(s.where(s > 0))
    if how == "chg91":
        return s.diff(91)
    if how == "ret91":
        return np.log(s.where(s > 0)).diff(91)
    if how == "yoy":
        return np.log(s.where(s > 0)).diff(12)
    if how == "logchg4":
        return np.log(s.where(s > 0)).diff(4)
    if how == "logchg52":
        return np.log(s.where(s > 0)).diff(52)
    raise ValueError(how)


def weekly_dates() -> pd.DatetimeIndex:
    prices = pd.read_parquet(config.DERIVED / "sp500_combined_prices.parquet",
                             columns=["date"])
    d = pd.Series(pd.DatetimeIndex(sorted(prices["date"].unique())))
    iso = d.dt.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    return pd.DatetimeIndex(d.groupby(key).max().sort_values().values)


def build() -> pd.DataFrame:
    wd = weekly_dates()
    out = pd.DataFrame(index=wd)
    for sid, (freq, how, lag, name) in SERIES.items():
        s = _load(sid)
        t = _transform(s, how)
        t.index = t.index + pd.Timedelta(days=lag)
        aligned = t.reindex(wd, method="ffill")
        # expanding z-score, strictly past+current (no future)
        mean = aligned.expanding(min_periods=52).mean()
        std = aligned.expanding(min_periods=52).std()
        z = (aligned - mean) / std.replace(0, np.nan)
        out[name] = z.clip(-3, 3)
    out = out.fillna(0.0).reset_index().rename(columns={"index": "date"})
    print(f"FRED weekly: {out.shape}, dates {out.date.min().date()}->{out.date.max().date()}, "
          f"features: {[c for c in out.columns if c != 'date']}")
    return out


def main():
    df = build()
    save_parquet(OUT, df)
    print("sha256:", sha256(OUT))


if __name__ == "__main__":
    main()
