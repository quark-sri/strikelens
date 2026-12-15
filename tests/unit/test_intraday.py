"""Intraday rules (tasks T091; features/intraday.feature)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from strikelens.marketdata.ingest.intraday import (
    FIVE,
    FiveMinute,
    build_hour_bars,
    in_session,
    intraday_start,
    is_complete,
)
from tests.fakes import FakeCalendar

N = Decimal


def at(day: str, hm: str) -> datetime:
    return datetime.fromisoformat(f"{day}T{hm}:00+00:00")


def session_bars(day: str, open_hm: str, close_hm: str) -> dict[datetime, FiveMinute]:
    out: dict[datetime, FiveMinute] = {}
    t, end, i = at(day, open_hm), at(day, close_hm), 0
    while t < end:
        out[t] = FiveMinute(t, N(10) + i, N(11) + i, N(9) + i, N("10.5") + i, 100 + i)
        t += FIVE
        i += 1
    return out


@pytest.mark.tc("TC-190")
@pytest.mark.parametrize(
    ("open_hm", "close_hm", "count"), [("14:30", "21:00", 7), ("14:30", "18:00", 4)]
)
def test_hour_bars_from_the_open(open_hm: str, close_hm: str, count: int) -> None:
    day = "2025-11-26"
    fives = session_bars(day, open_hm, close_hm)
    hours = build_hour_bars(fives, at(day, open_hm), at(day, close_hm))
    assert hours[0].start == at(day, open_hm)
    assert len(hours) == count
    last_end = min(hours[-1].start + timedelta(hours=1), at(day, close_hm))
    assert last_end == at(day, close_hm)
    for h in hours:
        parts = [b for t, b in sorted(fives.items()) if h.start <= t < h.start + timedelta(hours=1)]
        assert (h.open, h.high, h.low, h.close, h.volume) == (
            parts[0].open,
            max(b.high for b in parts),
            min(b.low for b in parts),
            parts[-1].close,
            sum(b.volume for b in parts),
        )


@pytest.mark.tc("TC-197")
@pytest.mark.parametrize(
    ("state", "built"), [("clean", True), ("missing", False), ("quarantined", False)]
)
def test_no_hour_bar_with_an_unreadable_five_minute_bar(state: str, built: bool) -> None:
    day = "2025-11-26"
    fives = session_bars(day, "14:30", "21:00")
    key = at(day, "15:45")
    if state == "missing":
        del fives[key]
    elif state == "quarantined":
        b = fives[key]
        fives[key] = FiveMinute(b.start, b.open, b.high, b.low, b.close, b.volume, "quarantined")
    starts = [h.start for h in build_hour_bars(fives, at(day, "14:30"), at(day, "21:00"))]
    assert (at(day, "15:30") in starts) is built
    assert len(starts) == (7 if built else 6)


@pytest.mark.tc("TC-131")
@pytest.mark.parametrize(
    ("start", "kept"), [("14:25", False), ("14:30", True), ("17:55", True), ("18:00", False)]
)
def test_session_filter_on_early_close(start: str, kept: bool) -> None:
    day = "2025-11-28"
    assert in_session(at(day, start), at(day, "14:30"), at(day, "18:00"), FIVE) is kept


@pytest.mark.tc("TC-176")
@pytest.mark.parametrize(("start", "kept"), [("19:50", True), ("19:55", False)])
def test_bar_in_progress_is_not_stored(start: str, kept: bool) -> None:
    now = datetime(2025, 11, 26, 19, 57, tzinfo=UTC)
    assert is_complete(at("2025-11-26", start), FIVE, now) is kept


@pytest.mark.tc("TC-134")
def test_intraday_depth_in_calendar_days() -> None:
    cal = FakeCalendar.regular(date(2026, 1, 1), date(2026, 3, 31))
    now = datetime(2026, 3, 10, 22, tzinfo=UTC)
    assert intraday_start(cal, now, 30) == date(2026, 2, 9)
