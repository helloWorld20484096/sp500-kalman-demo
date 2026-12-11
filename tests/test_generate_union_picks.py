import numpy as np
import pandas as pd
import pytest

from analysis.adaptive_kalman import KFState
from analysis.generate_union_picks import (
    _complete_week_ends,
    _score_day,
    picks_payload,
    render,
)
from analysis.ndx_union_kalman_study import CAPITAL_HKD, COST, backtest
from analysis.sp500_price_features import MODEL_FEATURES


def _dates(*days: str) -> pd.DatetimeIndex:
    return pd.DatetimeIndex([pd.Timestamp(d) for d in days])


def test_midweek_run_keeps_previous_completed_week():
    dates = _dates("2026-11-27", "2026-11-30", "2026-12-01", "2026-12-02")
    assert _complete_week_ends(dates, today="2026-12-02")[0] == pd.Timestamp("2026-11-27")


def test_friday_close_advances_signal():
    dates = _dates("2026-11-27", "2026-11-30", "2026-12-04")
    assert _complete_week_ends(dates, today="2026-12-04")[0] == pd.Timestamp("2026-12-04")


def test_pre_close_friday_stays_on_previous_week():
    dates = _dates("2026-11-27", "2026-11-30", "2026-12-03")
    assert _complete_week_ends(dates, today="2026-12-04")[0] == pd.Timestamp("2026-11-27")


def test_holiday_thursday_week_completes_on_saturday():
    dates = _dates("2026-11-27", "2026-11-30", "2026-12-03")
    assert _complete_week_ends(dates, today="2026-12-05")[0] == pd.Timestamp("2026-12-03")


def test_monday_after_friday_keeps_friday():
    dates = _dates("2026-11-27", "2026-12-04", "2026-12-07")
    assert _complete_week_ends(dates, today="2026-12-07")[0] == pd.Timestamp("2026-12-04")


def test_tz_aware_today_is_normalized():
    dates = _dates("2026-11-27", "2026-12-04")
    assert _complete_week_ends(
        dates, today="2026-12-04T23:00:00Z"
    )[0] == pd.Timestamp("2026-12-04")


def _feature_day(n: int = 3) -> pd.DataFrame:
    data = {c: [0.5] * n for c in MODEL_FEATURES}
    data["ticker"] = [f"T{i}" for i in range(n)]
    return pd.DataFrame(data)


def test_cash_signal_when_all_predicted_returns_nonpositive():
    state = KFState.initial(len(MODEL_FEATURES))
    state.beta[0] = -0.01
    top, cash = _score_day(_feature_day(), state, 2)
    assert cash is True
    assert len(top) == 2


def test_no_cash_signal_when_any_predicted_return_positive():
    state = KFState.initial(len(MODEL_FEATURES))
    state.beta[0] = 0.01
    _, cash = _score_day(_feature_day(), state, 2)
    assert cash is False


def test_cash_payload_has_no_stock_picks():
    pick = {"rank": 1, "ticker": "AAA", "name": "A", "sector": "Tech",
            "score_pct": 100.0, "pred_ret": 0.01, "close": 10.0}
    payload = picks_payload(
        "2026-12-07", "2026-12-04", [pick], [pick],
        latest_cash=True, locked_cash=True,
    )
    assert payload["cash"] is True
    assert payload["latest_cash"] is True
    assert payload["picks"] == []


def test_render_shows_cash_for_all_cash_signal():
    pick = {"rank": 1, "ticker": "AAA", "name": "A", "sector": "Tech",
            "score_pct": 100.0, "pred_ret": -0.01, "close": 10.0}
    html = render(
        "2026-12-07", "2026-12-04", [pick], [], latest_cash=True, locked_cash=True,
    )
    assert '<div class="ticker">CASH</div>' in html
    assert "本週交易訊號：全倉現金" in html


def test_render_table_uses_locked_weekly_picks_not_daily_ranking():
    locked = [
        {"rank": 1, "ticker": "AAA", "name": "Locked A", "sector": "Tech",
         "score_pct": 100.0, "pred_ret": 0.02, "close": 10.0},
        {"rank": 2, "ticker": "BBB", "name": "Locked B", "sector": "Tech",
         "score_pct": 99.0, "pred_ret": 0.01, "close": 20.0},
    ]
    daily = [
        {"rank": 1, "ticker": "ZZZ", "name": "Daily Z", "sector": "Tech",
         "score_pct": 100.0, "pred_ret": 0.03, "close": 30.0},
    ]
    html = render("2026-12-07", "2026-12-04", daily, locked)
    assert '<div class="ticker">AAA</div>' in html
    assert '<td class="ticker">AAA</td>' in html
    assert '<td class="ticker">BBB</td>' in html
    assert '<td class="ticker">ZZZ</td>' not in html
    assert "本週模型持倉頭五位" in html
    assert "最新排名頭五位" not in html


def _backtest_case(mu: float):
    dates = pd.bdate_range("2026-01-05", periods=7)
    adj = pd.DataFrame({"AAA": np.linspace(100.0, 106.0, len(dates))}, index=dates)
    preds = pd.DataFrame(
        {"date": [dates[0]], "ticker": ["AAA"], "mu": [mu], "score": [np.sign(mu)]}
    )
    return backtest(preds, adj, dates, k=1, cash_if_nonpositive=True)


def test_backtest_holds_cash_when_predicted_return_nonpositive():
    eq = _backtest_case(-0.01)
    assert bool(eq.iloc[0]["cash"]) is True
    assert eq.iloc[0]["ret"] == 0.0
    assert eq.iloc[0]["equity_hkd"] == pytest.approx(CAPITAL_HKD)


def test_backtest_invests_when_predicted_return_positive():
    eq = _backtest_case(0.01)
    assert bool(eq.iloc[0]["cash"]) is False
    assert eq.iloc[0]["n_held"] == 1
    assert eq.iloc[0]["ret"] == pytest.approx(106.0 / 101.0 - 1 - COST)
