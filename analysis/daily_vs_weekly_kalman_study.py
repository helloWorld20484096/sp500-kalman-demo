"""Causal daily vs weekly top-1 Kalman study.

Pre-registered at docs/science-superpowers/preregistrations/
2026-12-07-daily-vs-weekly-kalman.md (freeze f9c1cf7).

Stages:
  primary  daily/weekly causal replays, returns, cost curve, bootstrap
  full     primary + diagnostics + close-to-close + weekly aggregation

No existing result file is overwritten.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd

from analysis import config
from analysis.adaptive_kalman import KFState, update_week
from analysis.sp500_price_features import MODEL_FEATURES

RESULTS = config.REPO / "data" / "results" / "2026-12-07-daily-vs-weekly-kalman"
SEED = 20261207
COSTS = np.array([0.0, 5.4, 10.0, 20.0])
PRIMARY = 1  # index of 5.4 bps
RECORD_START = pd.Timestamp("2015-01-01")
B = 10_000
MEAN_BLOCK = 10


# ---------------------------------------------------------------------------
# loading and cross-sections
# ---------------------------------------------------------------------------
def load_inputs():
    daily = pd.read_parquet(RESULTS / "daily_panel.parquet")
    weekly = pd.read_parquet(RESULTS / "weekly_panel.parquet")
    adj_open = pd.read_parquet(RESULTS / "adj_open.parquet")
    adj_close = pd.read_parquet(RESULTS / "adj_close.parquet")
    dates = pd.DatetimeIndex(
        pd.read_parquet(RESULTS / "calendar.parquet")["date"]
    )
    signal_dates = pd.DatetimeIndex(
        pd.read_parquet(RESULTS / "weekly_signal_dates.parquet")["signal_date"]
    )
    return daily, weekly, adj_open, adj_close, dates, signal_dates


def build_cross_sections(panel: pd.DataFrame, label_col: str) -> dict:
    """date -> (tickers, X with intercept, y), only finite labels and >=50 names."""

    out = {}
    for date, group in panel.groupby("date", sort=True):
        group = group[np.isfinite(group[label_col])]
        if len(group) < 50:
            continue
        values = group[MODEL_FEATURES].fillna(0.5).to_numpy(dtype=np.float64)
        X = np.column_stack([np.ones(len(group)), values])
        y = group[label_col].to_numpy(dtype=np.float64)
        out[pd.Timestamp(date)] = (group["ticker"].to_numpy(), X, y)
    return out


def score_state(state: KFState, X: np.ndarray):
    mu = X @ state.beta
    Pt = state.P + state.q * np.eye(state.P.shape[0])
    var = np.maximum(
        np.einsum("ij,jk,ik->i", X, Pt, X) + state.r, 1e-8
    )
    return mu, var, mu / var


def _update(state, X, y):
    lo, hi = np.quantile(y, [0.01, 0.99])
    return update_week(state, X, np.clip(y, lo, hi))[0]


# ---------------------------------------------------------------------------
# causal replays
# ---------------------------------------------------------------------------
def replay_daily(by_date, dates, label_col="fwd1", return_state=False):
    state = KFState.initial(len(MODEL_FEATURES))
    records = []
    score_frames = []
    for i, d in enumerate(dates):
        # Open-time update: the label from signal i-1 exits at the entry open
        # of signal i (dates[i+1]), which is the same open at which signal i
        # is traded.  Apply it before scoring/trading.
        if i >= 1:
            item = by_date.get(dates[i - 1])
            if item is not None and len(item[2]) >= 50:
                state = _update(state, item[1], item[2])
        if d < RECORD_START or i + 2 >= len(dates):
            continue
        item = by_date.get(d)
        if item is None:
            continue
        tickers, X, y = item
        mu, var, score = score_state(state, X)
        valid = np.isfinite(score) & np.isfinite(y)
        if not valid.any():
            continue
        j = int(np.argmax(np.where(valid, score, -np.inf)))
        records.append(
            {
                "date": d,
                "ticker": tickers[j],
                "score": float(score[j]),
                "mu": float(mu[j]),
                "var": float(var[j]),
                "fwd": float(y[j]),
                "entry_date": dates[i + 1],
                "exit_date": dates[i + 2],
                # The score is computed at the entry open, using the prior
                # close's features and labels whose exit is at or before that
                # open.  `date` is the feature date, not the score timestamp.
                "score_time": dates[i + 1],
                "last_label_date": dates[i - 1],
                "last_label_exit_date": dates[i + 1],
            }
        )
        score_frames.append(
            pd.DataFrame(
                {"date": d, "ticker": tickers[valid], "score": score[valid]}
            )
        )
    frames = pd.concat(score_frames, ignore_index=True) if score_frames else pd.DataFrame()
    if return_state:
        return records, frames, state
    return records, frames


def replay_weekly(weekly_by_date, signal_dates, dates, pos, label_col="fwd5", return_state=False):
    state = KFState.initial(len(MODEL_FEATURES))
    records = []
    score_frames = []
    next_label = 0
    applied_signal = pd.NaT
    applied_exit = pd.NaT
    for k, d in enumerate(signal_dates):
        entry_date = dates[pos[d] + 1]
        # Open-time update: apply every prior weekly label whose exit is at or
        # before this entry open.  Usually this is k-1; on holiday-shortened
        # weeks the prior exit can be one trading day after the next entry,
        # so the most recent usable label is k-2.
        while next_label < k:
            s = signal_dates[next_label]
            exit_i = pos[s] + 6
            if exit_i >= len(dates):
                break
            exit_date = dates[exit_i]
            if exit_date > entry_date:
                break
            item = weekly_by_date.get(s)
            if item is not None and len(item[2]) >= 50:
                state = _update(state, item[1], item[2])
            applied_signal = s
            applied_exit = exit_date
            next_label += 1
        if d < RECORD_START:
            continue
        item = weekly_by_date.get(d)
        if item is None:
            continue
        tickers, X, y = item
        mu, var, score = score_state(state, X)
        valid = np.isfinite(score) & np.isfinite(y)
        if not valid.any():
            continue
        j = int(np.argmax(np.where(valid, score, -np.inf)))
        records.append(
            {
                "signal_date": d,
                "ticker": tickers[j],
                "score": float(score[j]),
                "mu": float(mu[j]),
                "var": float(var[j]),
                "fwd": float(y[j]),
                "entry_date": entry_date,
                "exit_date": dates[pos[d] + 6],
                # Score timestamp is the entry open, not the Friday feature
                # date.  See the open-time execution note in the report.
                "score_time": entry_date,
                "last_label_date": applied_signal,
                "last_label_exit_date": applied_exit,
            }
        )
        score_frames.append(
            pd.DataFrame(
                {"date": d, "ticker": tickers[valid], "score": score[valid]}
            )
        )
    frames = pd.concat(score_frames, ignore_index=True) if score_frames else pd.DataFrame()
    if return_state:
        return records, frames, state
    return records, frames


# ---------------------------------------------------------------------------
# returns and costs
# ---------------------------------------------------------------------------
def daily_returns(records, costs=COSTS):
    rows = []
    prev = None
    for r in records:
        turnover = 0.0 if r["ticker"] == prev else (
            1.0 if prev is None else 2.0
        )
        gross = float(r["fwd"])
        for ci, bps in enumerate(costs):
            net = gross - turnover * bps / 1e4
            rows.append(
                {
                    "date": pd.Timestamp(r["exit_date"]),
                    "arm": "daily",
                    "cost_index": ci,
                    "cost_bps": bps,
                    "gross_ret": gross,
                    "turnover": turnover,
                    "net_ret": net,
                    "net_log_ret": float(np.log1p(net)),
                }
            )
        prev = r["ticker"]
    return pd.DataFrame(rows).sort_values(["date", "cost_index"])


def weekly_daily_returns(records, price_matrix, dates, pos, costs=COSTS):
    """Daily-marked weekly arm, holding from each entry to the next entry.

    This is the live weekly behavior.  On holiday-shortened weeks the next
    entry can be four trading days after the prior entry; holding to the *next
    rebalance* avoids the one-day overlap that a fixed five-day exit would
    create.  The last holding keeps the fixed five-day exit.
    """

    rows = []
    weekly_holds = []
    prev = None
    adjusted = 0
    for k, r in enumerate(records):
        pick = r["ticker"]
        i0 = pos[pd.Timestamp(r["entry_date"])]
        if k + 1 < len(records):
            i_end = pos[pd.Timestamp(records[k + 1]["entry_date"])]
        else:
            i_end = pos[pd.Timestamp(r["exit_date"])]
        if i_end <= i0:
            continue
        opens = price_matrix.iloc[i0:i_end + 1][pick].to_numpy(dtype=float)
        if not np.all(np.isfinite(opens)):
            opens = pd.Series(opens).ffill().bfill().to_numpy()
            adjusted += 1
        if not np.all(np.isfinite(opens)):
            continue
        daily = opens[1:] / opens[:-1] - 1.0
        gross_hold = float(opens[-1] / opens[0] - 1.0)
        turnover = 0.0 if pick == prev else (
            1.0 if prev is None else 2.0
        )
        weekly_holds.append(
            {"turnover": turnover, "gross_ret": gross_hold, "weeks": i_end - i0}
        )
        for j in range(len(daily)):
            for ci, bps in enumerate(costs):
                cost_turn = turnover if j == 0 else 0.0
                net = daily[j] - cost_turn * bps / 1e4
                rows.append(
                    {
                        "date": dates[i0 + j + 1],
                        "arm": "weekly",
                        "cost_index": ci,
                        "cost_bps": bps,
                        "gross_ret": float(daily[j]),
                        "turnover": cost_turn,
                        "net_ret": float(net),
                        "net_log_ret": float(np.log1p(net)),
                    }
                )
        prev = pick
    if adjusted:
        print(f"weekly daily-marked: {adjusted} weeks had a missing intraweek open")
    return (
        pd.DataFrame(rows).sort_values(["date", "cost_index"]),
        weekly_holds,
    )


def align(daily_df, weekly_df):
    d = daily_df.pivot(
        index="date", columns="cost_index", values="net_log_ret"
    ).sort_index()
    w = weekly_df.pivot(
        index="date", columns="cost_index", values="net_log_ret"
    ).sort_index()
    common = d.index.intersection(w.index).sort_values()
    D = d.loc[common].to_numpy(dtype=float)
    W = w.loc[common].to_numpy(dtype=float)
    return common, D, W


# ---------------------------------------------------------------------------
# metrics
# ---------------------------------------------------------------------------
def arm_metrics(df, common, costs=COSTS):
    out = {}
    sub = df[df["date"].isin(common)]
    for ci, bps in enumerate(costs):
        s = sub[sub["cost_index"] == ci].sort_values("date")
        logr = s["net_log_ret"].to_numpy()
        ret = np.expm1(logr)
        eq = np.cumprod(1.0 + ret)
        n = len(ret)
        out[str(bps)] = {
            "n": int(n),
            "cagr": float(eq[-1] ** (252.0 / n) - 1.0),
            "sharpe": float(np.mean(ret) / np.std(ret, ddof=1) * math.sqrt(252)),
            "max_dd": float((eq / np.maximum.accumulate(eq) - 1.0).min()),
            "avg_turnover": float(s["turnover"].mean()),
            "annual_turnover": float(s["turnover"].sum() / (n / 252.0)),
            "switch_rate": float((s["turnover"] > 0).mean()),
            "final_equity": float(eq[-1]),
        }
    return out


def weekly_compounded(weekly_holds, costs=COSTS):
    out = {}
    n = len(weekly_holds)
    for ci, bps in enumerate(costs):
        eq = 1.0
        for h in weekly_holds:
            eq *= 1.0 + h["gross_ret"] - h["turnover"] * bps / 1e4
        out[str(bps)] = {
            "n": int(n),
            "cagr": float(eq ** (52.0 / n) - 1.0),
            "final_equity": float(eq),
        }
    return out


# ---------------------------------------------------------------------------
# inference
# ---------------------------------------------------------------------------
def stationary_indices(T, mean_block, rng):
    p = 1.0 / mean_block
    idx = np.empty(T, dtype=int)
    idx[0] = rng.integers(T)
    for t in range(1, T):
        if rng.random() < p:
            idx[t] = rng.integers(T)
        else:
            idx[t] = (idx[t - 1] + 1) % T
    return idx


def hac_se(x, L):
    x = np.asarray(x, dtype=float)
    n = len(x)
    xc = x - x.mean()
    s = float(np.dot(xc, xc) / n)
    for k in range(1, L + 1):
        s += 2.0 * (1.0 - k / (L + 1)) * float(
            np.dot(xc[k:], xc[:-k]) / n
        )
    return float(np.sqrt(max(s, 1e-12) / n))


def bootstrap(D, W, costs=COSTS, B=B, mean_block=MEAN_BLOCK, seed=SEED):
    T = len(D)
    log_ret = np.hstack([D, W])
    rng = np.random.default_rng(seed)
    delta = np.empty((B, len(costs)))
    sr_delta = np.empty((B, len(costs)))
    for b in range(B):
        idx = stationary_indices(T, mean_block, rng)
        sample = log_ret[idx]
        mu_d = sample[:, : len(costs)].mean(axis=0)
        mu_w = sample[:, len(costs):].mean(axis=0)
        cagr_d = np.exp(mu_d * 252.0) - 1.0
        cagr_w = np.exp(mu_w * 252.0) - 1.0
        delta[b] = cagr_d - cagr_w
        sd = sample[:, : len(costs)]
        sw = sample[:, len(costs):]
        sr_delta[b] = (
            sd.mean(0) / sd.std(0, ddof=1) * math.sqrt(252)
            - sw.mean(0) / sw.std(0, ddof=1) * math.sqrt(252)
        )

    mu_d = D.mean(axis=0)
    mu_w = W.mean(axis=0)
    cagr_d = np.exp(mu_d * 252.0) - 1.0
    cagr_w = np.exp(mu_w * 252.0) - 1.0
    point = cagr_d - cagr_w
    ci = np.percentile(delta, [2.5, 97.5], axis=0)

    # break-even cost per replicate
    c_star = np.full(B, np.nan)
    for b in range(B):
        y = delta[b]
        for j in range(len(costs) - 1):
            if (y[j] >= 0) != (y[j + 1] >= 0):
                # Manual interpolation; xp may be decreasing.
                c_star[b] = costs[j] + (
                    (costs[j + 1] - costs[j])
                    * (0.0 - y[j])
                    / (y[j + 1] - y[j])
                )
                break

    d_primary = D[:, PRIMARY] - W[:, PRIMARY]
    se = hac_se(d_primary, 10)
    mde_log = 2.802 * 252.0 * se
    mde_cagr = (1.0 + cagr_w[PRIMARY]) * mde_log

    return {
        "B": B,
        "mean_block": mean_block,
        "seed": seed,
        "point_delta_cagr": [float(x) for x in point],
        "ci_lower": [float(x) for x in ci[0]],
        "ci_upper": [float(x) for x in ci[1]],
        "prob_delta_positive": [
            float(np.mean(delta[:, j] > 0)) for j in range(len(costs))
        ],
        "sr_delta_point": [
            float(
                D[:, j].mean() / D[:, j].std(ddof=1) * math.sqrt(252)
                - W[:, j].mean() / W[:, j].std(ddof=1) * math.sqrt(252)
            )
            for j in range(len(costs))
        ],
        "sr_delta_ci": [
            [float(x) for x in np.percentile(sr_delta[:, j], [2.5, 97.5])]
            for j in range(len(costs))
        ],
        "break_even_cost_point": _break_even_point(point, costs),
        "break_even_cost_ci": (
            [float(x) for x in np.nanpercentile(c_star, [2.5, 97.5])]
            if np.isfinite(c_star).mean() >= 0.5
            else None
        ),
        "break_even_outside_grid_fraction": float(np.mean(~np.isfinite(c_star))),
        "hac_se_5p4": se,
        "hac_t_5p4": float(d_primary.mean() / se),
        "mde_log_ann_80": float(mde_log),
        "mde_cagr_pp_80": float(mde_cagr * 100.0),
    }


def _break_even_point(delta, costs):
    for j in range(len(costs) - 1):
        if (delta[j] >= 0) != (delta[j + 1] >= 0):
            return float(
                costs[j]
                + (costs[j + 1] - costs[j])
                * (0.0 - delta[j])
                / (delta[j + 1] - delta[j])
            )
    return None


# ---------------------------------------------------------------------------
# diagnostics and robustness
# ---------------------------------------------------------------------------
def persistence(records, key="ticker"):
    picks = [r[key] for r in records]
    prev = None
    same = 0
    switches = 0
    runs = []
    run = 0
    for p in picks:
        if prev is None:
            run = 1
        elif p == prev:
            same += 1
            run += 1
        else:
            switches += 1
            runs.append(run)
            run = 1
        prev = p
    runs.append(run)
    return {
        "n": len(picks),
        "same_fraction": float(same / max(1, len(picks) - 1)),
        "switch_rate": float(switches / max(1, len(picks) - 1)),
        "mean_run": float(np.mean(runs)),
        "max_run": int(np.max(runs)),
    }


def ic_diagnostics(scores, adj_open, dates, pos):
    out = {}
    for h in [1, 5, 10, 21]:
        fwd = adj_open.shift(-(h + 1)) / adj_open.shift(-1) - 1.0
        fwd = fwd.replace([np.inf, -np.inf], np.nan)
        long = fwd.stack(dropna=True).rename("fwd").reset_index()
        long.columns = ["date", "ticker", "fwd"]
        merged = scores.merge(long, on=["date", "ticker"], how="inner")
        if merged.empty:
            out[str(h)] = {"mean_ic": None, "hac_t": None, "n": 0}
            continue
        ic = (
            merged.groupby("date")
            .apply(lambda g: g["score"].corr(g["fwd"], method="spearman"))
            .dropna()
        )
        se = hac_se(ic.to_numpy(), max(1, h))
        out[str(h)] = {
            "mean_ic": float(ic.mean()),
            "hac_t": float(ic.mean() / se) if se > 0 else None,
            "n": int(len(ic)),
        }
    return out


def run_arm_pair(daily, weekly, adj_open, dates, signal_dates, pos,
                 daily_label="fwd1", weekly_label="fwd5", price_matrix=None):
    by_daily = build_cross_sections(daily, daily_label)
    by_weekly = build_cross_sections(weekly, weekly_label)
    dr, scores = replay_daily(by_daily, dates, daily_label)
    wr, weekly_scores = replay_weekly(
        by_weekly, signal_dates, dates, pos, weekly_label
    )
    ddf = daily_returns(dr)
    wdf, weekly_holds = weekly_daily_returns(
        wr, price_matrix if price_matrix is not None else adj_open, dates, pos
    )
    common, D, W = align(ddf, wdf)
    return {
        "daily_records": dr,
        "weekly_records": wr,
        "scores": scores,
        "weekly_scores": weekly_scores,
        "daily_returns": ddf,
        "weekly_returns": wdf,
        "weekly_holds": weekly_holds,
        "common": common,
        "D": D,
        "W": W,
    }


def weekly_aggregation(D, W, common):
    iso = common.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    df_d = pd.DataFrame(D, index=common).groupby(key).sum()
    df_w = pd.DataFrame(W, index=common).groupby(key).sum()
    n = min(len(df_d), len(df_w))
    D2 = df_d.to_numpy()[:n]
    W2 = df_w.to_numpy()[:n]
    rng = np.random.default_rng(SEED)
    delta = np.empty((B, len(COSTS)))
    for b in range(B):
        idx = stationary_indices(n, 4, rng)
        sd = D2[idx].mean(0)
        sw = W2[idx].mean(0)
        delta[b] = np.exp(sd * 52) - 1 - (np.exp(sw * 52) - 1)
    mu_d = D2.mean(0)
    mu_w = W2.mean(0)
    point = (np.exp(mu_d * 52) - 1) - (np.exp(mu_w * 52) - 1)
    ci = np.percentile(delta, [2.5, 97.5], axis=0)
    return {
        "weeks": int(n),
        "point_delta_cagr": [float(x) for x in point],
        "ci_lower": [float(x) for x in ci[0]],
        "ci_upper": [float(x) for x in ci[1]],
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", choices=["primary", "full"], default="full")
    args = parser.parse_args()

    daily, weekly, adj_open, adj_close, dates, signal_dates = load_inputs()
    pos = {d: i for i, d in enumerate(dates)}
    print(
        f"loaded daily={daily.shape} weekly={weekly.shape} "
        f"dates={len(dates)} weeks={len(signal_dates)}"
    )

    # Validate the lookahead invariant before anything else.
    primary = run_arm_pair(daily, weekly, adj_open, dates, signal_dates, pos)
    dr, wr = primary["daily_records"], primary["weekly_records"]
    bad_daily = [
        r for r in dr
        if not (
            r["date"] < r["score_time"]
            and r["last_label_exit_date"] <= r["score_time"]
        )
    ]
    bad_weekly = [
        r for r in wr
        if not (
            r["signal_date"] < r["score_time"]
            and (
                pd.isna(r["last_label_exit_date"])
                or r["last_label_exit_date"] <= r["score_time"]
            )
        )
    ]
    assert not bad_daily, bad_daily[:3]
    assert not bad_weekly, bad_weekly[:3]
    print(
        f"lookahead invariant passed: daily={len(dr)} weekly={len(wr)}"
    )

    common, D, W = primary["common"], primary["D"], primary["W"]
    print(
        f"aligned common days={len(common)} "
        f"first={common.min().date()} last={common.max().date()}"
    )

    daily_metrics = arm_metrics(primary["daily_returns"], common)
    weekly_metrics = arm_metrics(primary["weekly_returns"], common)
    weekly_comp = weekly_compounded(primary["weekly_holds"])
    boot = bootstrap(D, W)

    result = {
        "prereg": "docs/science-superpowers/preregistrations/2026-12-07-daily-vs-weekly-kalman.md",
        "seed": SEED,
        "costs_bps": [float(x) for x in COSTS],
        "primary_cost_bps": 5.4,
        "n_common_days": int(len(common)),
        "common_start": str(common.min().date()),
        "common_end": str(common.max().date()),
        "daily_metrics": daily_metrics,
        "weekly_daily_marked_metrics": weekly_metrics,
        "weekly_compounded_metrics": weekly_comp,
        "bootstrap": boot,
        "daily_persistence": persistence(dr),
        "weekly_persistence": persistence(wr),
    }

    decision = "weekly_default"
    if (
        boot["point_delta_cagr"][PRIMARY] > 0
        and boot["ci_lower"][PRIMARY] > 0
        and boot["point_delta_cagr"][2] > 0
    ):
        decision = "daily_better"
    elif boot["ci_lower"][PRIMARY] <= 0 <= boot["ci_upper"][PRIMARY]:
        decision = "inconclusive"
    result["decision"] = decision

    if args.stage == "full":
        result["ic"] = ic_diagnostics(
            primary["scores"], adj_open, dates, pos
        )
        result["exploratory_weekly_ic"] = ic_diagnostics(
            primary["weekly_scores"], adj_open, dates, pos
        )
        # close-to-close execution robustness
        cc = run_arm_pair(
            daily, weekly, adj_open, dates, signal_dates, pos,
            daily_label="fwd1_cc", weekly_label="fwd5_cc",
            price_matrix=adj_close,
        )
        cc_common, ccD, ccW = cc["common"], cc["D"], cc["W"]
        cc_boot = bootstrap(ccD, ccW, B=2_000, seed=SEED + 1)
        result["close_to_close"] = {
            "n_common_days": int(len(cc_common)),
            "point_delta_cagr_5p4": float(
                cc_boot["point_delta_cagr"][PRIMARY]
            ),
            "ci_5p4": [
                float(cc_boot["ci_lower"][PRIMARY]),
                float(cc_boot["ci_upper"][PRIMARY]),
            ],
        }
        result["weekly_aggregation"] = weekly_aggregation(D, W, common)
        # winsorized primary
        d = D[:, PRIMARY] - W[:, PRIMARY]
        lo, hi = np.quantile(d, [0.01, 0.99])
        d_w = np.clip(d, lo, hi)
        result["winsorized"] = {
            "mean_log_diff": float(d_w.mean()),
            "largest_abs_dates": [
                str(common[i].date())
                for i in np.argsort(-np.abs(d))[:5]
            ],
            "largest_abs_values": [
                float(d[i]) for i in np.argsort(-np.abs(d))[:5]
            ],
        }

    RESULTS.mkdir(parents=True, exist_ok=True)
    (RESULTS / "results.json").write_text(
        json.dumps(result, indent=2, default=str)
    )
    pd.DataFrame(dr).to_parquet(RESULTS / "daily_predictions.parquet", index=False)
    pd.DataFrame(wr).to_parquet(RESULTS / "weekly_predictions.parquet", index=False)
    primary["daily_returns"].to_parquet(
        RESULTS / "daily_returns.parquet", index=False
    )
    primary["weekly_returns"].to_parquet(
        RESULTS / "weekly_returns.parquet", index=False
    )
    print(json.dumps(
        {
            "decision": decision,
            "delta_5.4": boot["point_delta_cagr"][PRIMARY],
            "ci_5.4": [boot["ci_lower"][PRIMARY], boot["ci_upper"][PRIMARY]],
            "delta_10": boot["point_delta_cagr"][2],
            "break_even": boot["break_even_cost_point"],
            "daily_cagr_5.4": daily_metrics["5.4"]["cagr"],
            "weekly_cagr_5.4": weekly_metrics["5.4"]["cagr"],
            "weekly_compounded_cagr_5.4": weekly_comp["5.4"]["cagr"],
            "n_days": len(common),
        },
        indent=2,
    ))


if __name__ == "__main__":
    main()
