"""Last closed session (tasks T047; features/calendar.feature TC-079)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from strikelens.marketdata.api import CalendarReader
from tests.fakes import FakeCalendar, FakeClock


@pytest.mark.tc("TC-079")
@pytest.mark.parametrize(
    ("now", "session"),
    [
        ("2025-11-28T17:59:59+00:00", date(2025, 11, 26)),
        ("2025-11-28T18:00:00+00:00", date(2025, 11, 28)),
        ("2025-11-29T12:00:00+00:00", date(2025, 11, 28)),
    ],
)
def test_last_closed_session_is_inclusive_at_the_close(now: str, session: date) -> None:
    cal = FakeCalendar(
        {
            date(2025, 11, 26): (
                datetime(2025, 11, 26, 14, 30, tzinfo=UTC),
                datetime(2025, 11, 26, 21, 0, tzinfo=UTC),
            ),
            date(2025, 11, 28): (
                datetime(2025, 11, 28, 14, 30, tzinfo=UTC),
                datetime(2025, 11, 28, 18, 0, tzinfo=UTC),
            ),
        },
        early=frozenset({date(2025, 11, 28)}),
    )
    moment = datetime.fromisoformat(now)
    reader = CalendarReader(cal, FakeClock(moment))
    assert reader.last_closed_session(moment) == session
    assert reader.last_closed_session() == session  # None means the clock time
