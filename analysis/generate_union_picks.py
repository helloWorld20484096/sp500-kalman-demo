"""Generate the Cantonese picks site for the S&P 500 + Nasdaq-100 union model.

S&P side is PIT; Nasdaq-100 side is current-membership only (look-ahead upper bound).
Renders site/template_union.html to site/index.html.
"""
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

from analysis import config
from analysis.sp500_price_features import MODEL_FEATURES
from analysis.adaptive_kalman import replay

SITE = config.REPO / "site"
TEMPLATE = SITE / "template_union.html"
OUT = SITE / "index.html"
PICKS_JSON = SITE / "picks.json"
PERF = SITE / "kalman_union_perf.json"
PRICES = config.DERIVED / "sp500_ndx_union_prices.parquet"
FEATURES = config.DERIVED / "sp500_price_features_ndx_union.parquet"
UNIVERSE = config.DERIVED / "sp500_ndx_union_universe.parquet"
HOLDINGS = config.RAW / "ndx100_holdings.csv"


def weekly_panel():
    p = pd.read_parquet(PRICES, columns=["date", "ticker", "open", "close", "adj_close"])
    p = p[(p["open"] > 0) & (p["close"] > 0) & p["adj_close"].notna()]
    p["adj_open"] = p["open"] * p["adj_close"] / p["close"]
    adj = p.pivot(index="date", columns="ticker", values="adj_open").sort_index()
    dates = pd.DatetimeIndex(adj.index)
    dser = pd.Series(dates, index=dates)
    iso = dser.index.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    signal = pd.DatetimeIndex(dser.groupby(key).max().sort_values().values)
    pos = {d: i for i, d in enumerate(dates)}
    valid = [d for d in signal if pos[d] + 6 < len(dates)]
    i1 = [pos[d] + 1 for d in valid]
    i6 = [pos[d] + 6 for d in valid]
    fut = adj.iloc[i6].to_numpy() / adj.iloc[i1].to_numpy() - 1
    lab = pd.DataFrame(fut, index=pd.DatetimeIndex(valid), columns=adj.columns)
    lab = lab.stack(dropna=True).rename("fwd_ret").reset_index()
    lab.columns = ["date", "ticker", "fwd_ret"]
    uni = pd.read_parquet(UNIVERSE)
    uni = uni[uni["in_universe"]][["date", "ticker"]]
    lab = lab.merge(uni, on=["date", "ticker"], how="inner")
    return lab, adj, dates


def _week_end_dates(dates: pd.DatetimeIndex) -> pd.Series:
    dser = pd.Series(dates, index=dates)
    iso = dser.index.isocalendar()
    key = iso["year"].astype(str) + "-" + iso["week"].astype(str)
    return dser.groupby(key).max().sort_values()


def _complete_week_ends(dates, today=None) -> list[pd.Timestamp]:
    """Week-ending trading dates whose ISO week has finished, newest first.

    A week counts as complete once its Friday has passed, or when the last
    available date in that week is itself a Friday. This keeps the weekly
    signal stable when the pipeline runs mid-week: a Tuesday run still
    scores the previous completed week instead of Tuesday's partial one.
    """
    week_ends = _week_end_dates(pd.DatetimeIndex(dates))
    if today is None:
        today = pd.Timestamp.now(tz="UTC").tz_localize(None)
    today = pd.Timestamp(today)
    if today.tzinfo is not None:
        today = today.tz_convert("UTC").tz_localize(None)
    today = today.normalize()

    complete = []
    for value in reversed(week_ends.tolist()):
        day = pd.Timestamp(value)
        friday = day + pd.Timedelta((4 - day.weekday()) % 7, unit="D")
        if day.weekday() == 4 or today > friday:
            complete.append(day)
    return complete


def _score_day(day: pd.DataFrame, state, n: int) -> pd.DataFrame:
    day = day.copy()
    for c in MODEL_FEATURES:
        day[c] = day[c].fillna(0.5)
    X = np.column_stack([np.ones(len(day)), day[MODEL_FEATURES].to_numpy(float)])
    mu = X @ state.beta
    Pt = state.P + state.q * np.eye(state.P.shape[0])
    var = np.maximum(np.einsum("ij,jk,ik->i", X, Pt, X) + state.r, 1e-8)
    day["score"] = mu / var
    day["score_pct"] = day["score"].rank(pct=True) * 100
    return day.sort_values("score", ascending=False).head(n)


def latest_snapshot(n: int = 5):
    """Return (latest data date, locked weekly date, latest picks, locked picks).

    The page ranking is recomputed on the latest daily features, so it can
    change every trading day. The execution bridge trades the portfolio
    locked at the last completed week's close.
    """
    lab, adj, dates = weekly_panel()
    feats = pd.read_parquet(FEATURES)
    f = feats[feats["date"].isin(set(lab["date"].unique()))]
    f = f.merge(lab, on=["date", "ticker"], how="inner").sort_values(["date", "ticker"])
    state, _, _ = replay(f, MODEL_FEATURES)

    feat_dates = set(pd.DatetimeIndex(feats["date"]).normalize())
    as_of = pd.Timestamp(pd.DatetimeIndex(feats["date"]).max())
    try:
        locked = next(s for s in _complete_week_ends(dates) if s in feat_dates)
    except StopIteration as exc:
        raise RuntimeError("no completed week has a feature row") from exc

    latest_day = _score_day(feats[feats["date"] == as_of], state, n)
    locked_day = _score_day(feats[feats["date"] == locked], state, n)

    sp = pd.read_csv(config.SP500_CSV, usecols=["Symbol", "Security", "GICS Sector"])
    sp["ticker"] = sp["Symbol"].str.replace(".", "-", regex=False)
    ndx = pd.read_csv(HOLDINGS) if HOLDINGS.exists() else pd.DataFrame(
        columns=["ticker", "company", "sector"])
    nmap = dict(zip(sp["ticker"], sp["Security"]))
    smap = dict(zip(sp["ticker"], sp["GICS Sector"]))
    nmap.update({t: n for t, n in zip(ndx["ticker"], ndx["company"])
                 if isinstance(n, str) and n.strip()})
    smap.update({t: s for t, s in zip(ndx["ticker"], ndx["sector"])
                 if isinstance(s, str) and s.strip()})

    uni = pd.read_parquet(UNIVERSE)
    latest_sector = (uni.dropna(subset=["sector"]).sort_values("date")
                     .groupby("ticker")["sector"].last().to_dict())
    prices = pd.read_parquet(PRICES, columns=["date", "ticker", "close"])
    prices = prices[prices["date"] <= as_of].sort_values("date").groupby("ticker")["close"].last()

    def enrich(day):
        out = []
        for i, (_, row) in enumerate(day.iterrows(), start=1):
            t = row["ticker"]
            out.append({
                "rank": i, "ticker": t,
                "name": nmap.get(t, t),
                "sector": smap.get(t) or latest_sector.get(t) or "—",
                "score_pct": round(float(row["score_pct"]), 1),
                "close": round(float(prices.get(t, np.nan)), 2)
                if pd.notna(prices.get(t, np.nan)) else None,
            })
        return out

    return (
        str(as_of.date()),
        str(locked.date()),
        enrich(latest_day),
        enrich(locked_day),
    )


def latest_picks(n: int = 5):
    """Back-compat trading wrapper: (locked weekly date, locked picks)."""

    _, locked, _, locked_picks = latest_snapshot(n)
    return locked, locked_picks


def _next_weekday(d):
    d = d + timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def render(
    as_of_str: str,
    locked_str: str,
    picks: list[dict],
    locked_picks: list[dict],
) -> str:
    signal = datetime.strptime(locked_str, "%Y-%m-%d").date()
    valid_from = _next_weekday(signal)
    valid_until = valid_from + timedelta(days=6)
    perf_raw = json.loads(PERF.read_text()) if PERF.exists() else {}
    perf = perf_raw.get("futu_fees_only", perf_raw)
    rows = "\n".join(
        f"""<tr class="{'top' if p['rank']==1 else ''}">
          <td class="rank">{p['rank']}</td>
          <td class="ticker">{p['ticker']}</td>
          <td class="name">{p['name']}</td>
          <td class="sector">{p['sector']}</td>
          <td class="score"><span class="bar" style="--w:{p['score_pct']}%"></span>{p['score_pct']:.1f}<small>百分位</small></td>
          <td class="price">{('US$%.2f' % p['close']) if p['close'] is not None else '—'}</td>
        </tr>""" for p in picks)
    locked_rows = "\n".join(
        f"""<span class="badge{' hot' if p['rank']==1 else ''}">#{p['rank']} {p['ticker']} · {p['name']}</span>"""
        for p in locked_picks)
    top = picks[0] if picks else {"ticker": "—", "name": "—", "score_pct": 0, "close": None, "sector": "—"}
    perf_html = ""
    if perf:
        perf_html = (f"<div class='perf'><div><b>{perf['cagr']*100:.1f}%</b><span>CAGR（探索性回測）</span></div>"
                     f"<div><b>{perf['sharpe']:.2f}</b><span>Sharpe</span></div>"
                     f"<div><b>{perf['max_dd']*100:.1f}%</b><span>最大回撤</span></div>"
                     f"<div><b>HK${perf['final_hkd']:,.0f}</b><span>HK$100 萬回測期末</span></div></div>")
    locked_payload = json.dumps(
        {
            "signal_date": locked_str,
            "valid_from": valid_from.isoformat(),
            "valid_until": valid_until.isoformat(),
            "picks": locked_picks,
        },
        ensure_ascii=False,
    ).replace("</", "<\\/")
    template = TEMPLATE.read_text()
    repl = {
        "__DATE__": as_of_str,
        "__LOCKED_DATE__": locked_str,
        "__LOCKED_JSON__": locked_payload,
        "__VALID_FROM__": valid_from.strftime("%Y-%m-%d"),
        "__VALID_UNTIL__": valid_until.strftime("%Y-%m-%d"),
        "__GENERATED__": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "__ROWS__": rows,
        "__LOCKED_ROWS__": locked_rows,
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


def picks_payload(
    as_of_str: str,
    locked_str: str,
    picks: list[dict],
    locked_picks: list[dict],
) -> dict:
    """Machine-readable signal for the execution bridge and other tools.

    ``picks`` is the locked weekly portfolio the bridge trades; the daily
    page ranking is exported separately as ``latest_ranking``.
    """

    signal = datetime.strptime(locked_str, "%Y-%m-%d").date()
    valid_from = _next_weekday(signal)
    valid_until = valid_from + timedelta(days=6)
    return {
        "signal_date": locked_str,
        "valid_from": valid_from.isoformat(),
        "valid_until": valid_until.isoformat(),
        "data_as_of": as_of_str,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "picks": locked_picks,
        "latest_ranking": picks,
        "latest_ranking_as_of": as_of_str,
    }


def main():
    as_of, locked, picks, locked_picks = latest_snapshot(5)
    SITE.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(as_of, locked, picks, locked_picks), encoding="utf-8")
    PICKS_JSON.write_text(
        json.dumps(picks_payload(as_of, locked, picks, locked_picks), indent=2),
        encoding="utf-8",
    )
    print(f"wrote {OUT} | data {as_of} | locked {locked} | "
          f"top: {picks[0]['ticker']} (locked: {locked_picks[0]['ticker']})")
    print(f"wrote {PICKS_JSON}")


if __name__ == "__main__":
    main()
