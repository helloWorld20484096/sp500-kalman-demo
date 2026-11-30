"""Tasks 9-10: metrics, inference, diagnostics, decision rule, report."""
import json
import math

import numpy as np
import pandas as pd
from scipy import stats

from analysis import config
from analysis.backtest import run_backtest, summarize
from analysis.io import load_json, save_json, sha256


def stationary_bootstrap_mean(x: np.ndarray, block: int = config.BT_BLOCK,
                              n: int = config.BT_N, seed: int = config.SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    T = len(x)
    means = np.empty(n)
    p_new = 1.0 / block
    for i in range(n):
        idx = np.empty(T, dtype=np.int64)
        idx[0] = rng.integers(T)
        for t in range(1, T):
            if rng.random() < p_new:
                idx[t] = rng.integers(T)
            else:
                idx[t] = (idx[t - 1] + 1) % T
        means[i] = x[idx].mean()
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def deflated_sharpe(sr_daily: float, T: int, trial_srs_daily: np.ndarray,
                    skew: float, kurt: float, n_trials: int) -> float:
    if len(trial_srs_daily) < 2 or sr_daily != sr_daily:
        return float("nan")
    gamma = 0.5772156649
    var_sr = float(np.var(trial_srs_daily, ddof=1))
    if var_sr <= 0 or not np.isfinite(var_sr):
        return float("nan")
    sr0 = math.sqrt(var_sr) * ((1 - gamma) * stats.norm.ppf(1 - 1 / n_trials)
                               + gamma * stats.norm.ppf(1 - 1 / (n_trials * math.e)))
    denom = math.sqrt(max(1e-12, 1 - skew * sr_daily + (kurt - 1) / 4 * sr_daily ** 2))
    return float(stats.norm.cdf((sr_daily - sr0) * math.sqrt(max(1, T - 1)) / denom))


def max_drawdown(daily: np.ndarray) -> float:
    eq = (1 + daily).cumprod()
    return float((eq / np.maximum.accumulate(eq) - 1).min())


def rank_ic(preds: pd.DataFrame, labels: pd.DataFrame) -> tuple[float, float]:
    m = preds.merge(labels[["date", "ticker", "fwd_ret"]], on=["date", "ticker"])
    ics = (m.groupby("date")
             .apply(lambda g: g["pred"].corr(g["fwd_ret"], method="spearman"), include_groups=False)
             .dropna())
    mean = float(ics.mean())
    x = ics.to_numpy()
    n = len(x)
    lag = config.HAC_LAG
    var = np.var(x, ddof=1)
    for l in range(1, min(lag, n - 1) + 1):
        var += 2 * (1 - l / (lag + 1)) * np.cov(x[l:], x[:-l], ddof=1)[0, 1]
    se = math.sqrt(max(var, 1e-18) / n)
    return mean, float(mean / se) if se > 0 else float("nan")


def main() -> None:
    assert config.HOLDOUT_LOCK.exists(), "run final fit first"
    lock = load_json(config.HOLDOUT_LOCK)
    preds = pd.read_parquet(config.HOLDOUT_PREDICTIONS)
    assert sha256(config.HOLDOUT_PREDICTIONS) == lock["sha256"], "holdout predictions changed after lock"
    labels = pd.read_parquet(config.LABELS)
    dev_trials = load_json(config.DEV_TRIALS)

    primary = run_backtest(preds, top_n=1, cost_bps_side=config.COST_BPS_SIDE)
    top20 = run_backtest(preds, top_n=20, cost_bps_side=config.COST_BPS_SIDE)
    stress = run_backtest(preds, top_n=1, cost_bps_side=config.COST_STRESS_BPS_SIDE)

    s1, s20, sstress = summarize(primary), summarize(top20), summarize(stress)
    lo, hi = stationary_bootstrap_mean(primary["excess"].to_numpy())
    s1["excess_ci95"] = [lo, hi]
    ic_mean, ic_t = rank_ic(preds, labels)

    # Diagnostics
    daily = primary["net"].to_numpy()
    sr_daily = float(daily.mean() / daily.std(ddof=1))
    trial_srs = np.array([t["test_sharpe"] / math.sqrt(252) for t in dev_trials["trials"]])
    dsr = deflated_sharpe(sr_daily, len(daily), trial_srs,
                          float(stats.skew(daily)), float(stats.kurtosis(daily, fisher=False)),
                          n_trials=config.TRIALS)
    minbtl = (2 * math.log(config.TRIALS) / (s1["sharpe"] ** 2)) if s1["sharpe"] > 0 else float("inf")
    beta = float(np.cov(primary["gross"], primary["benchmark"], ddof=1)[0, 1]
                 / np.var(primary["benchmark"], ddof=1))

    sp = pd.read_csv(config.SP500_CSV, usecols=["Symbol", "GICS Sector"])
    sp["ticker"] = sp["Symbol"].str.replace(".", "-", regex=False)
    sector_map = dict(zip(sp["ticker"], sp["GICS Sector"]))
    picked = primary["pick"].str.split(",").explode()
    sector_counts = picked.map(sector_map).value_counts().to_dict()
    removed = json.loads((config.DERIVED / "removed_missing_prices.json").read_text())

    decision = bool(s1["mean_daily_excess"] > 0 and lo > 0
                    and s1["sharpe"] > s1["benchmark_sharpe"])

    results = {
        "frozen_prereg": "docs/science-superpowers/preregistrations/2026-11-30-fundamental-ltr-top1-backtest-v2-annual.md",
        "selected_config": lock["selected_config"],
        "n_trees_final": lock["n_estimators"],
        "holdout": [config.HOLDOUT_START, config.HOLDOUT_END],
        "primary_top1": s1,
        "secondary_top20": s20,
        "secondary_coststress_20bps": sstress,
        "rank_ic": {"mean": ic_mean, "hac_t": ic_t},
        "diagnostics": {
            "dsr": dsr, "minbtl_years": minbtl,
            "pbo": "not estimable with 5 trials",
            "beta_vs_benchmark": beta,
            "sector_distribution_of_picks": sector_counts,
            "removed_without_prices_count": len(removed),
            "removed_without_prices_sample": removed[:15],
            "n_trials": config.TRIALS,
        },
        "development_trials": dev_trials,
        "decision_rule": ("H1 supported iff mean daily net excess > 0 AND 95% CI excludes 0 "
                          "AND net Sharpe > benchmark Sharpe"),
        "decision_h1_supported": decision,
    }
    save_json(config.RESULTS / "results.json", results)

    report = f"""# Fundamental LTR top-1 daily long — results (holdout, single evaluation)

**Pre-registration:** `{results['frozen_prereg']}` (v2 annual, frozen & audited)
**Selected config:** {lock['selected_config']} ({lock['n_estimators']} trees, median dev best_iteration)
**Holdout:** {config.HOLDOUT_START} → {config.HOLDOUT_END}

## Primary result (top-1, 6 bp/side)
| metric | strategy | benchmark |
|---|---|---|
| days | {s1['days']} | {s1['days']} |
| CAGR | {s1['cagr']:.2%} | {s1['benchmark_cagr']:.2%} |
| Sharpe | {s1['sharpe']:.2f} | {s1['benchmark_sharpe']:.2f} |
| max drawdown | {s1['max_drawdown']:.2%} | — |
| turnover/yr | {s1['turnover_per_year']:.1f} | — |
| hit rate | {s1['hit_rate']:.2%} | — |
| mean daily net | {s1['mean_daily_net']:.4%} | — |
| mean daily excess | {s1['mean_daily_excess']:.4%} | 95% CI [{lo:.4%}, {hi:.4%}] |

**Decision rule:** {results['decision_rule']}
**H1 supported: {decision}**

## Secondary (pre-registered)
- Top-20 equal weight: CAGR {s20['cagr']:.2%}, Sharpe {s20['sharpe']:.2f}, MDD {s20['max_drawdown']:.2%}, mean excess {s20['mean_daily_excess']:.4%}
- Cost stress 20 bp/side: CAGR {sstress['cagr']:.2%}, Sharpe {sstress['sharpe']:.2f}, mean excess {sstress['mean_daily_excess']:.4%}

## Diagnostics
- Rank IC (vs continuous fwd return): mean {ic_mean:.4f}, HAC t {ic_t:.2f}
- Deflated Sharpe (N=5): {dsr:.3f}; MinBTL {minbtl:.2f} years; PBO not estimable
- Beta of pick returns vs benchmark: {beta:.2f}
- Removed-without-prices names (survivorship gap): {len(removed)}
- Sector distribution of picks: {sector_counts}

## Development trials (all reported)
| fold | config | val IC | test IC | test Sharpe | best_iter |
|---|---|---|---|---|---|
""" + "\n".join(
        f"| {t['fold']} | {t['config']} | {t['val_ic']:.4f} | {t['test_ic']:.4f} | "
        f"{t['test_sharpe']:.2f} | {t['best_iteration']} |" for t in dev_trials["trials"]
    ) + f"""

## Limitations (pre-registered)
- Survivorship: current-503 universe only; {len(removed)} index members in-window have no price history ⇒ long-only result is an **upper bound**.
- Annual statements are restated by Yahoo; PIT rule period_end+90d approximates availability (no true filing dates).
- Development ≈2.25y; features update ≈1×/year per stock; holdout is one regime; power is very low (80%-power MDE ≈0.35–0.45%/day).
- Costs: 6 bp/side central, 20 bp/side stress; single-stock overnight concentration risk not otherwise modeled.
"""
    (config.RESULTS / "report.md").write_text(report)
    print(json.dumps({k: results[k] for k in ["primary_top1", "decision_h1_supported"]}, indent=2, default=str))
    print("decision H1 supported:", decision)


if __name__ == "__main__":
    main()
