import pandas as pd

from analysis.generate_union_picks import _complete_week_ends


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
