"""Regime confirmation replay (task T023; regime.feature TC-010 to TC-013, TC-017, TC-018)."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from strikelens.marketintel.domain import (
    Notice,
    NoticeCode,
    Reason,
    TrendState,
    VolState,
)
from strikelens.marketintel.measures.regime import RawSession, replay

CONFIRM = 3
UP, SIDE, DOWN = TrendState.UPTREND, TrendState.SIDEWAYS, TrendState.DOWNTREND
LOW, NORMAL, HIGH = VolState.LOW, VolState.NORMAL, VolState.HIGH


def _days(count: int, start: date = date(2026, 3, 2)) -> list[date]:
    """Return ``count`` consecutive business days from ``start``."""
    days: list[date] = []
    day = start
    while len(days) < count:
        if day.weekday() < 5:
            days.append(day)
        day += timedelta(days=1)
    return days


def _fresh(
    states: list[tuple[TrendState, VolState]],
    *,
    reasons: tuple[Reason, ...] = (),
    start: date = date(2026, 3, 2),
) -> list[RawSession]:
    """Return fresh raw sessions on consecutive business days, one for each state."""
    return [
        RawSession(session=day, trend=trend, vol=vol, reasons=reasons)
        for day, (trend, vol) in zip(_days(len(states), start), states, strict=True)
    ]


def _trend_states(raw: str) -> list[TrendState]:
    return [TrendState(item) for item in raw.split(",")]


@pytest.mark.tc("TC-010")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "confirmed", "pending", "count", "changes"),
    [
        ("sideways", "uptrend", "sideways", 1, 0),
        ("sideways,sideways", "uptrend", "sideways", 2, 0),
        ("sideways,sideways,sideways", "sideways", None, 0, 1),
        ("sideways,uptrend", "uptrend", None, 0, 0),
        ("sideways,downtrend", "uptrend", "downtrend", 1, 0),
    ],
)
def test_confirmation_rule_needs_three_sessions(
    raw: str, confirmed: str, pending: str | None, count: int, changes: int
) -> None:
    # Given the confirmed trend state is "uptrend"
    states = [(UP, NORMAL)] + [(trend, NORMAL) for trend in _trend_states(raw)]
    # When the raw trend states of the next sessions are applied
    result = replay(_fresh(states), confirm_sessions=CONFIRM)
    # Then the confirmed state, the pending state and count, and the change count are right
    assert result.regime is not None
    assert result.regime.trend == TrendState(confirmed)
    assert result.regime.trend_pending == (TrendState(pending) if pending else None)
    assert result.regime.trend_pending_count == count
    assert len(result.changes) == changes


@pytest.mark.tc("TC-011")
@pytest.mark.unit
def test_stale_session_does_not_change_pending_count() -> None:
    # Given the confirmed trend is "uptrend" and the pending state is "sideways" with count 2
    sessions = _fresh([(UP, NORMAL), (SIDE, NORMAL), (SIDE, NORMAL)])
    # When the next session is stale
    stale_day = _days(4)[-1]
    sessions.append(RawSession(session=stale_day, stale=True, trend=None, vol=None))
    result = replay(sessions, confirm_sessions=CONFIRM)
    # Then the pending state is "sideways" with count 2
    assert result.regime is not None
    assert result.regime.trend == UP
    assert result.regime.trend_pending == SIDE
    assert result.regime.trend_pending_count == 2
    assert result.regime.stale is True
    assert result.changes == ()


@pytest.mark.tc("TC-012")
@pytest.mark.unit
def test_regime_change_records_old_new_date_and_reasons() -> None:
    # Given the confirmed regime is "uptrend, low" and the raw trend is "sideways" for 3 sessions
    # ending "2026-03-12"
    reasons = (
        Reason(rule="close_above_sma200", value=105.0, limit=100.0, passed=False),
        Reason(rule="sma200_rising", value=0.0, limit=0.0, passed=False),
    )
    other = (Reason(rule="other_session", value=1.0, limit=2.0, passed=True),)
    sessions = _fresh([(UP, LOW)], start=date(2026, 3, 6))
    sessions += [
        RawSession(session=date(2026, 3, 10), trend=SIDE, vol=LOW, reasons=other),
        RawSession(session=date(2026, 3, 11), trend=SIDE, vol=LOW, reasons=other),
        RawSession(session=date(2026, 3, 12), trend=SIDE, vol=LOW, reasons=reasons),
    ]
    # When the regime runs for "2026-03-12"
    result = replay(sessions, confirm_sessions=CONFIRM)
    # Then one change is recorded with the old and new regime, the date and the reasons
    assert len(result.changes) == 1
    change = result.changes[0]
    assert change.old == (UP, LOW)
    assert change.new == (SIDE, LOW)
    assert change.data_date == date(2026, 3, 12)
    assert change.reasons == reasons
    # And the regime start date is "2026-03-12"
    assert result.regime is not None
    assert result.regime.start == date(2026, 3, 12)


@pytest.mark.tc("TC-013")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("code", "text"),
    [
        (NoticeCode.STALE_DATA, "The benchmark bar is stale."),
        (NoticeCode.QUARANTINED_GAP, "The benchmark bar is quarantined."),
        (NoticeCode.STALE_DATA, "The benchmark bar is missing."),
    ],
    ids=["stale", "quarantined", "missing"],
)
def test_bad_benchmark_bar_keeps_last_regime_and_marks_stale(code: NoticeCode, text: str) -> None:
    # Given the last regime is "uptrend, normal" with data date "2026-03-09"
    sessions = _fresh([(UP, NORMAL)] * 6)
    assert sessions[-1].session == date(2026, 3, 9)
    # And the benchmark bar of "2026-03-10" is stale, quarantined or missing
    notice = Notice(code=code, text=text, symbols=("SPY",), dates=(date(2026, 3, 10),))
    sessions.append(
        RawSession(session=date(2026, 3, 10), stale=True, trend=None, vol=None, notices=(notice,))
    )
    # When the regime runs for "2026-03-10"
    result = replay(sessions, confirm_sessions=CONFIRM)
    # Then the regime is "uptrend, normal", stale, with the last data date and the notice
    assert result.regime is not None
    assert (result.regime.trend, result.regime.vol) == (UP, NORMAL)
    assert result.regime.stale is True
    assert result.regime.data_date == date(2026, 3, 9)
    assert code in [n.code for n in result.regime.notices]


@pytest.mark.tc("TC-017")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "confirmed", "trend_count", "vol_count", "changes"),
    [
        ([(UP, HIGH)] * 2, (UP, NORMAL), 0, 2, 0),
        ([(UP, HIGH)] * 3, (UP, HIGH), 0, 0, 1),
        ([(SIDE, HIGH)] * 2, (UP, NORMAL), 2, 2, 0),
        ([(SIDE, HIGH)] * 3, (SIDE, HIGH), 0, 0, 1),
    ],
    ids=["vol-2", "vol-3", "both-2", "both-3"],
)
def test_vol_state_has_its_own_confirmation(
    raw: list[tuple[TrendState, VolState]],
    confirmed: tuple[TrendState, VolState],
    trend_count: int,
    vol_count: int,
    changes: int,
) -> None:
    # Given the confirmed regime is "uptrend, normal"
    # When the raw states of the next sessions are applied
    result = replay(_fresh([(UP, NORMAL), *raw]), confirm_sessions=CONFIRM)
    # Then the confirmed regime, both pending counts and the change count are as expected
    assert result.regime is not None
    assert (result.regime.trend, result.regime.vol) == confirmed
    assert result.regime.trend_pending_count == trend_count
    assert result.regime.vol_pending_count == vol_count
    assert len(result.changes) == changes


@pytest.mark.tc("TC-018")
@pytest.mark.unit
def test_first_state_after_warm_up_is_confirmed_at_once() -> None:
    # Given the warm-up ends and the first raw regime is "sideways, normal"
    sessions = _fresh([(SIDE, NORMAL)])
    # When the replay runs for the first session after the warm-up
    result = replay(sessions, confirm_sessions=CONFIRM)
    # Then the regime is confirmed with no pending state and no regime change
    assert result.regime is not None
    assert (result.regime.trend, result.regime.vol) == (SIDE, NORMAL)
    assert result.regime.trend_pending is None
    assert result.regime.trend_pending_count == 0
    assert result.regime.vol_pending is None
    assert result.regime.vol_pending_count == 0
    assert result.changes == ()
    assert result.regime.start == sessions[0].session
