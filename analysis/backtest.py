"""Task 8: backtest engine (top-1 and top-20), pre-registered conventions."""
import numpy as np
import pandas as pd

from analysis import config


def _next_dates(dates: pd.DatetimeIndex):
    pos = {d: i for i, d in enumerate(dates)}
    return pos


def run_backtest(preds: pd.DataFrame, top_n: int = 1, cost_bps_side: int = config.COST_BPS_SIDE,
                 start: str | None = None, end: str | None = None,
                 wide: pd.DataFrame | None = None,
                 universe_df: pd.DataFrame | None = None) -> pd.DataFrame:
    """preds: columns date,ticker,pred. Uses close-to-close adj returns over (t+1, t+2]."""
    if wide is None:
        prices = pd.read_parquet(config.PRICES, columns=["date", "ticker", "adj_close"])
        wide = prices.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    dates = pd.DatetimeIndex(wide.index)
    pos = _next_dates(dates)

    if universe_df is None:
        universe = pd.read_parquet(config.UNIVERSE_PARQUET)
        universe = universe[universe["in_universe"]]
    else:
        universe = universe_df

    preds = preds.dropna(subset=["pred"]).copy()
    preds = preds.sort_values(["date", "pred"], ascending=[True, False])
    pred_dates = sorted(preds["date"].unique())

    rows = []
    prev_set: set[str] = set()
    for d in pred_dates:
        ts = pd.Timestamp(d)
        if start and ts < pd.Timestamp(start):
            continue
        if end and ts > pd.Timestamp(end):
            continue
        i = pos.get(ts)
        if i is None or i + 2 >= len(dates):
            continue
        t1, t2 = dates[i + 1], dates[i + 2]

        day_preds = preds[preds["date"] == d]
        picks = list(day_preds["ticker"].head(top_n))
        if not picks:
            continue

        tick_ret = {}
        for tkr in picks:
            if tkr in wide.columns and pd.notna(wide.loc[t1, tkr]) and pd.notna(wide.loc[t2, tkr]):
                tick_ret[tkr] = wide.loc[t2, tkr] / wide.loc[t1, tkr] - 1
        if not tick_ret:
            continue
        gross = float(np.mean(list(tick_ret.values())))

        uni = universe[universe["date"] == d]["ticker"]
        bench_rets = []
        for tkr in uni:
            if tkr in wide.columns and pd.notna(wide.loc[t1, tkr]) and pd.notna(wide.loc[t2, tkr]):
                bench_rets.append(wide.loc[t2, tkr] / wide.loc[t1, tkr] - 1)
        if not bench_rets:
            continue
        bench = float(np.mean(bench_rets))

        cur_set = set(tick_ret)
        n_changed = len(cur_set.symmetric_difference(prev_set))
        turnover = n_changed / (2 * top_n) if top_n > 1 else (1.0 if cur_set != prev_set else 0.0)
        if top_n == 1:
            turnover = 1.0 if (prev_set and cur_set != prev_set) else (0.0 if prev_set else 1.0)
        cost = turnover * 2 * cost_bps_side / 1e4
        net = gross - cost
        rows.append({
            "date": ts, "pick": ",".join(sorted(cur_set)), "gross": gross,
            "cost": cost, "net": net, "benchmark": bench, "excess": net - bench,
            "turnover": turnover,
        })
        prev_set = cur_set

    out = pd.DataFrame(rows)
    if out.empty:
        raise ValueError("backtest produced no rows")
    return out


def summarize(bt: pd.DataFrame) -> dict:
    daily = bt["net"].to_numpy()
    n = len(daily)
    cagr = float((1 + daily).prod() ** (252 / n) - 1) if n else np.nan
    sharpe = float(daily.mean() / daily.std(ddof=1) * np.sqrt(252)) if daily.std(ddof=1) > 0 else np.nan
    equity = (1 + daily).cumprod()
    mdd = float((equity / np.maximum.accumulate(equity) - 1).min())
    bench_daily = bt["benchmark"].to_numpy()
    bench_sharpe = (float(bench_daily.mean() / bench_daily.std(ddof=1) * np.sqrt(252))
                    if bench_daily.std(ddof=1) > 0 else np.nan)
    return {
        "days": int(n),
        "cagr": cagr,
        "sharpe": sharpe,
        "max_drawdown": mdd,
        "turnover_per_year": float(bt["turnover"].mean() * 252),
        "hit_rate": float((daily > 0).mean()),
        "mean_daily_net": float(daily.mean()),
        "mean_daily_excess": float(bt["excess"].mean()),
        "benchmark_sharpe": bench_sharpe,
        "benchmark_cagr": float((1 + bench_daily).prod() ** (252 / n) - 1),
    }
