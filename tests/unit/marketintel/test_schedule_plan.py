"""Schedule plan (tasks T037; features/schedule.feature, TC-130, TC-131; TC-139 basis).

FakeCalendar has no ``session_open_close``, so a small adapter fits it to ``SessionCalendar``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from strikelens.marketintel.schedule_plan import (
    JobRecords,
    PlannedJob,
    SessionCalendar,
    due_jobs,
    job_times,
    next_job,
)
from tests.fakes import FakeCalendar

DELAY = timedelta(minutes=20)  # the spec 001 vendor delay in these cases
BEFORE_OPEN = 90


class _CalendarAdapter:
    """Gives a FakeCalendar the ``session_open_close`` name of ``SessionCalendar``."""

    def __init__(self, calendar: FakeCalendar) -> None:
        self._calendar = calendar

    def is_session(self, day: date) -> bool:
        return self._calendar.is_session(day)

    def sessions(self, start: date, end: date) -> tuple[object, ...]:
        return tuple(self._calendar.sessions(start, end))

    def session_open_close(self, day: date) -> tuple[datetime, datetime]:
        return self._calendar.open_close_utc(day)


def _calendar() -> SessionCalendar:
    fake = FakeCalendar.regular(
        date(2026, 3, 1),
        date(2026, 12, 31),
        closed=(date(2026, 11, 26), date(2026, 12, 25)),
        early=(date(2026, 11, 27),),
    )
    return _CalendarAdapter(fake)


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@pytest.mark.tc("TC-130")
@pytest.mark.parametrize(
    ("day", "after_close", "brief"),
    [
        ("2026-03-10", "2026-03-10T20:20:00Z", "2026-03-10T12:00:00Z"),
        ("2026-11-27", "2026-11-27T18:20:00Z", "2026-11-27T13:00:00Z"),
        ("2026-03-09", "2026-03-09T20:20:00Z", "2026-03-09T12:00:00Z"),
        ("2026-11-02", "2026-11-02T21:20:00Z", "2026-11-02T13:00:00Z"),
        ("2026-12-25", None, None),
    ],
)
def test_job_times_come_from_the_calendar(
    day: str, after_close: str | None, brief: str | None
) -> None:
    times = job_times(
        date.fromisoformat(day),
        _calendar(),
        after_close_delay=DELAY,
        minutes_before_open=BEFORE_OPEN,
    )
    if after_close is None or brief is None:
        assert times is None
    else:
        assert times is not None
        assert times.after_close == _utc(after_close)
        assert times.brief == _utc(brief)


@pytest.mark.tc("TC-131")
@pytest.mark.parametrize(
    ("records", "now", "expected"),
    [
        (
            JobRecords(last_after_close=date(2026, 3, 9), last_brief=None),
            "2026-03-10T12:00:30Z",
            [("brief", date(2026, 3, 10))],
        ),
        (
            JobRecords(last_after_close=None, last_brief=None),
            "2026-03-10T12:00:30Z",
            [("after_close", date(2026, 3, 9)), ("brief", date(2026, 3, 10))],
        ),
        (
            JobRecords(last_after_close=date(2026, 3, 9), last_brief=date(2026, 3, 10)),
            "2026-03-10T12:30:00Z",
            [],
        ),
    ],
)
def test_due_and_missed_jobs_run_in_order(
    records: JobRecords, now: str, expected: list[tuple[str, date]]
) -> None:
    jobs = due_jobs(
        _utc(now),
        _calendar(),
        records,
        after_close_delay=DELAY,
        minutes_before_open=BEFORE_OPEN,
    )
    assert [(job.kind, job.day) for job in jobs] == expected


@pytest.mark.tc("support")
def test_next_job_is_the_brief_of_the_day() -> None:
    job = next_job(
        datetime(2026, 3, 10, 10, 0, tzinfo=UTC),
        _calendar(),
        JobRecords(last_after_close=date(2026, 3, 9), last_brief=None),
        after_close_delay=DELAY,
        minutes_before_open=BEFORE_OPEN,
    )
    assert job == PlannedJob("brief", date(2026, 3, 10), datetime(2026, 3, 10, 12, 0, tzinfo=UTC))
