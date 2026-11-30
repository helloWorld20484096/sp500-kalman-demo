"""Task 2: pivot long statements to wide panels per period_end."""
import pandas as pd

from analysis import config
from analysis.io import save_parquet, sha256


def build_panel(frequency: str) -> pd.DataFrame:
    s = pd.read_parquet(config.STATEMENTS)
    s = s[s["frequency"] == frequency]
    wide = (s.pivot_table(index=["ticker", "period_end"], columns="line_item",
                          values="value", aggfunc="first")
             .reset_index())
    wide["period_end"] = pd.to_datetime(wide["period_end"])
    return wide


def validate(wide_q: pd.DataFrame, wide_a: pd.DataFrame) -> None:
    # v2 uses annual statements; validate against an actual AAPL fiscal year end.
    aapl = wide_a[(wide_a["ticker"] == "AAPL") & (wide_a["period_end"] == "2024-09-30")]
    assert len(aapl) == 1, "AAPL FY2024 annual row missing"
    long = pd.read_parquet(config.STATEMENTS)
    ref = long[(long["ticker"] == "AAPL") & (long["period_end"] == "2024-09-30")
               & (long["frequency"] == "annual") & (long["line_item"] == "Total Revenue")]
    assert len(ref) == 1
    assert abs(float(aapl["Total Revenue"].iloc[0]) - float(ref["value"].iloc[0])) < 1e-6

    periods = wide_a.groupby("ticker")["period_end"].nunique()
    assert periods.min() >= 3, f"min annual periods {periods.min()} < 3"
    assert periods.mean() >= 4, f"mean annual periods {periods.mean():.1f} < 4"
    print(f"annual panel: {wide_a.shape}, periods/ticker min={periods.min()}, "
          f"mean={periods.mean():.1f}, max={periods.max()}; quarterly (unused): {wide_q.shape}")


def main() -> None:
    wide_q = build_panel("quarterly")
    wide_a = build_panel("annual")
    validate(wide_q, wide_a)
    save_parquet(config.PANEL_Q, wide_q)
    save_parquet(config.PANEL_A, wide_a)
    print("sha256 q:", sha256(config.PANEL_Q))
    print("sha256 a:", sha256(config.PANEL_A))


if __name__ == "__main__":
    main()
