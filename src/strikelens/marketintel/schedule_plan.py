"""Schedule plan (research R11; FR-052 to FR-055; plan.md Key Design Point 7).

Pure: from the calendar, the time and the job records, it gives the jobs that are due or missed.
No store, no clock, no I/O. All times are aware UTC datetimes; session times come from the
calendar (DST and early closes, TC-130). No fixed session time (lint TC-151).

Jobs:
- ``after_close`` of session s: at the close of s + ``after_close_delay`` (the spec 001 vendor
  delay). It runs the chain: spec 001 refresh → source refresh → daily analysis of s.
- ``brief`` of session day b: at the open of b − ``minutes_before_open``.
A day with no session has no jobs.

Due and missed jobs (FR-055, TC-131, TC-138), in this order:
1. The after-close job of the LATEST session s whose after-close time is at or before ``now``,
   when s is later than ``records.last_after_close`` (or that is None). Only one: the analysis
   catch-up fills older dates (FR-050a).
2. The brief job of the session day b that is the Eastern calendar date of ``now``, when ``now``
   is at or after its brief time and b is later than ``records.last_brief`` (or that is None).
   A missed brief of an earlier day is not written.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Literal, Protocol
from zoneinfo import ZoneInfo

__all__ = [
    "CalendarFactory",
    "JobRecords",
    "JobTimes",
    "PlannedJob",
    "SessionCalendar",
    "SessionInfo",
    "due_jobs",
    "job_times",
    "latest_due_session",
    "next_job",
]

JobKind = Literal["after_close", "brief"]

_EASTERN = ZoneInfo("America/New_York")
_LOOK_DAYS = 10


class SessionInfo(Protocol):
    """One session of the calendar. The spec 001 ``Session`` fits it."""

    @property
    def day(self) -> date: ...

    @property
    def close_utc(self) -> datetime: ...

    @property
    def early_close(self) -> bool: ...


class SessionCalendar(Protocol):
    """The calendar part of the spec 001 read API. It needs no store. ``CalendarReader`` and
    ``MarketReader`` fit it."""

    def is_session(self, day: date) -> bool: ...

    def sessions(self, start: date, end: date) -> Sequence[SessionInfo]: ...

    def session_open_close(self, day: date) -> tuple[datetime, datetime]: ...


# Opens a calendar for one block of work. It needs no spec 001 store file.
CalendarFactory = Callable[[], AbstractContextManager[SessionCalendar]]


@dataclass(frozen=True)
class JobTimes:
    day: date
    after_close: datetime
    brief: datetime


@dataclass(frozen=True)
class PlannedJob:
    kind: JobKind
    day: date  # the session of the after-close job, or the brief day
    at: datetime  # the planned time (UTC)


@dataclass(frozen=True)
class JobRecords:
    # The latest session (up to the latest due session) whose after-close job ended.
    last_after_close: date | None
    # The latest brief day (up to the Eastern date of now) whose brief job is done.
    last_brief: date | None


def job_times(
    day: date,
    calendar: SessionCalendar,
    *,
    after_close_delay: timedelta,
    minutes_before_open: int,
) -> JobTimes | None:
    """The job times of ``day``, or None when ``day`` has no session."""
    if not calendar.is_session(day):
        return None
    opened, closed = calendar.session_open_close(day)
    return JobTimes(
        day=day,
        after_close=closed + after_close_delay,
        brief=opened - timedelta(minutes=minutes_before_open),
    )


def latest_due_session(
    now: datetime,
    calendar: SessionCalendar,
    *,
    after_close_delay: timedelta,
    minutes_before_open: int,
) -> date | None:
    """The latest session whose after-close time is at or before ``now``, or None."""
    today = now.astimezone(_EASTERN).date()
    for back in range(_LOOK_DAYS + 1):
        day = today - timedelta(days=back)
        times = job_times(
            day,
            calendar,
            after_close_delay=after_close_delay,
            minutes_before_open=minutes_before_open,
        )
        if times is not None and times.after_close <= now:
            return day
    return None


def due_jobs(
    now: datetime,
    calendar: SessionCalendar,
    records: JobRecords,
    *,
    after_close_delay: timedelta,
    minutes_before_open: int,
) -> list[PlannedJob]:
    """The jobs to run now, in order. See the module docstring."""
    today = now.astimezone(_EASTERN).date()
    jobs: list[PlannedJob] = []
    # 1. The latest session whose after-close time is at or before now.
    for back in range(_LOOK_DAYS + 1):
        day = today - timedelta(days=back)
        times = job_times(
            day,
            calendar,
            after_close_delay=after_close_delay,
            minutes_before_open=minutes_before_open,
        )
        if times is None or times.after_close > now:
            continue
        if records.last_after_close is None or day > records.last_after_close:
            jobs.append(PlannedJob("after_close", day, times.after_close))
        break
    # 2. The brief of today (Eastern date), when its time has come.
    today_times = job_times(
        today,
        calendar,
        after_close_delay=after_close_delay,
        minutes_before_open=minutes_before_open,
    )
    if (
        today_times is not None
        and now >= today_times.brief
        and (records.last_brief is None or today > records.last_brief)
    ):
        jobs.append(PlannedJob("brief", today, today_times.brief))
    return jobs


def next_job(
    now: datetime,
    calendar: SessionCalendar,
    records: JobRecords,
    *,
    after_close_delay: timedelta,
    minutes_before_open: int,
) -> PlannedJob | None:
    """The first job planned AFTER ``now`` that is not done (looks ahead up to 10 calendar days).
    The loop prints it (``Next job: brief 2026-03-10 08:00 ET``, TC-139) and sleeps toward it."""
    today = now.astimezone(_EASTERN).date()
    best: PlannedJob | None = None
    for offset in range(-1, _LOOK_DAYS + 1):
        day = today + timedelta(days=offset)
        times = job_times(
            day,
            calendar,
            after_close_delay=after_close_delay,
            minutes_before_open=minutes_before_open,
        )
        if times is None:
            continue
        candidates: list[PlannedJob] = []
        if records.last_after_close is None or day > records.last_after_close:
            candidates.append(PlannedJob("after_close", day, times.after_close))
        if records.last_brief is None or day > records.last_brief:
            candidates.append(PlannedJob("brief", day, times.brief))
        for job in candidates:
            if job.at > now and (best is None or job.at < best.at):
                best = job
    return best
