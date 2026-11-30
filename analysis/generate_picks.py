"""Generate the static Cantonese picks site from the pooled adaptive Kalman model.

Runs the KF state through all labelled weekly observations, then predicts the latest
feature cross-section (e.g. Friday 2026-11-27) and writes site/index.html.
Research demo only; not investment advice.
"""
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from analysis import config
from analysis.sp500_price_features import MODEL_FEATURES
from analysis.futu_weekly_kalman_backtest import ALPHA, Q0, R0, R_FLOOR, Q_FLOOR, P0, panel

SITE = config.REPO / "site"
TEMPLATE = SITE / "template.html"
OUT = SITE / "index.html"
PERF = SITE / "kalman_perf.json"


def replay_state(f: pd.DataFrame):
    d = len(MODEL_FEATURES) + 1
    beta, P, r, q = np.zeros(d), np.eye(d) * P0, R0, Q0
    for s in sorted(f["date"].unique()):
        day = f[f["date"] == s]
        if len(day) < 50:
            continue
        X = np.column_stack([np.ones(len(day)), day[MODEL_FEATURES].to_numpy(float)])
        y = day["fwd_ret"].to_numpy(float)
        lo, hi = np.quantile(y, [0.01, 0.99])
        yw = np.clip(y, lo, hi)
        pred = X @ beta
        e = yw - pred
        r = float(np.clip((1 - ALPHA) * r + ALPHA * np.mean(e ** 2), R_FLOOR, 1.0))
        Pt = P + q * np.eye(d)
        A = np.linalg.inv(Pt + 1e-9 * np.eye(d))
        A_post = A + (X.T @ X) / r
        b = A @ beta + (X.T @ yw) / r
        P_post = np.linalg.inv(A_post + 1e-9 * np.eye(d))
        beta_post = P_post @ b
        dbeta = beta_post - beta
        q = float(np.clip((1 - ALPHA) * q + ALPHA * np.mean(dbeta ** 2), Q_FLOOR, 1e-2))
        beta, P = beta_post, P_post
    return beta


def latest_picks(n: int = 5) -> tuple[str, list[dict]]:
    f, _, _, _, _ = panel()
    beta = replay_state(f)
    feats = pd.read_parquet(config.DERIVED / "sp500_price_features_combined.parquet")
    latest = feats["date"].max()
    day = feats[feats["date"] == latest].copy()
    for c in MODEL_FEATURES:
        day[c] = day[c].fillna(0.5)
    X = np.column_stack([np.ones(len(day)), day[MODEL_FEATURES].to_numpy(float)])
    day["score"] = X @ beta
    day["score_pct"] = day["score"].rank(pct=True) * 100
    day = day.sort_values("score", ascending=False).head(n)

    names = pd.read_csv(config.SP500_CSV, usecols=["Symbol", "Security", "GICS Sector"])
    names["ticker"] = names["Symbol"].str.replace(".", "-", regex=False)
    nmap = dict(zip(names["ticker"], names["Security"]))
    smap = dict(zip(names["ticker"], names["GICS Sector"]))

    uni = pd.read_parquet(config.DERIVED / "sp500_universe_all_pit.parquet")
    latest_sector = (uni.dropna(subset=["sector"]).sort_values("date")
                     .groupby("ticker")["sector"].last().to_dict())

    prices = pd.read_parquet(config.DERIVED / "sp500_combined_prices.parquet",
                             columns=["date", "ticker", "close"])
    prices = prices[prices["date"] <= latest].sort_values("date").groupby("ticker")["close"].last()

    out = []
    for i, (_, row) in enumerate(day.iterrows(), start=1):
        t = row["ticker"]
        out.append({
            "rank": i,
            "ticker": t,
            "name": nmap.get(t, t),
            "sector": smap.get(t) or latest_sector.get(t) or "—",
            "score_pct": round(float(row["score_pct"]), 1),
            "close": round(float(prices.get(t, np.nan)), 2) if pd.notna(prices.get(t, np.nan)) else None,
        })
    return str(pd.Timestamp(latest).date()), out


def _next_weekday(d):
    d = d + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def render(date_str: str, picks: list[dict]) -> str:
    signal = datetime.strptime(date_str, "%Y-%m-%d").date()
    valid_from = _next_weekday(signal)
    valid_until = valid_from + timedelta(days=6)
    perf = json.loads(PERF.read_text())["futu_fees_only"] if PERF.exists() else {}
    rows = "\n".join(
        f"""<tr class="{'top' if p['rank']==1 else ''}">
          <td class="rank">{p['rank']}</td>
          <td class="ticker">{p['ticker']}</td>
          <td class="name">{p['name']}</td>
          <td class="sector">{p['sector']}</td>
          <td class="score"><span class="bar" style="--w:{p['score_pct']}%"></span>{p['score_pct']:.1f}<small>百分位</small></td>
          <td class="price">{('US$%.2f' % p['close']) if p['close'] is not None else '—'}</td>
        </tr>""" for p in picks)
    top = picks[0] if picks else {"ticker": "—", "name": "—", "score_pct": 0, "close": None, "sector": "—"}
    perf_html = ""
    if perf:
        perf_html = (f"<div class='perf'><div><b>{perf['cagr']*100:.1f}%</b><span>CAGR（探索性回測）</span></div>"
                     f"<div><b>{perf['sharpe']:.2f}</b><span>Sharpe</span></div>"
                     f"<div><b>{perf['max_dd']*100:.1f}%</b><span>最大回撤</span></div>"
                     f"<div><b>HK${perf['final_hkd']:,.0f}</b><span>HK$100 萬回測期末</span></div></div>")
    template = TEMPLATE.read_text()
    repl = {
        "__DATE__": date_str,
        "__VALID_FROM__": valid_from.strftime("%Y-%m-%d"),
        "__VALID_UNTIL__": valid_until.strftime("%Y-%m-%d"),
        "__GENERATED__": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "__ROWS__": rows,
        "__TOP_TICKER__": top["ticker"],
        "__TOP_NAME__": top["name"],
        "__TOP_SCORE__": f"{top['score_pct']:.1f}",
        "__TOP_PRICE__": f"US${top['close']:.2f}" if top.get("close") is not None else "—",
        "__TOP_SECTOR__": top.get("sector", "—"),
        "__PERF__": perf_html,
    }
    for k, v in repl.items():
        template = template.replace(k, str(v))
    return template


def main():
    date_str, picks = latest_picks(5)
    SITE.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(date_str, picks), encoding="utf-8")
    print(f"wrote {OUT} | as of {date_str} | top: {picks[0]['ticker']} | {len(picks)} picks")


if __name__ == "__main__":
    main()
