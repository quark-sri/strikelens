"""XNYS trading calendar adapter (research R5, FR-010, FR-011).

It wraps ``exchange_calendars``. ``pandas`` stays inside this file (plan.md Complexity
Tracking). All times out are time-zone aware UTC datetimes.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from typing import Any

import exchange_calendars as xcals
import pandas as pd

from strikelens.core.errors import InvalidRequestError
from strikelens.core.timeutil import require_aware
from strikelens.marketdata.domain import Session

CALENDAR_START = "2000-01-03"
CALENDAR_END = "2035-12-31"


@lru_cache(maxsize=1)
def _base_calendar() -> Any:
    return xcals.get_calendar("XNYS", start=CALENDAR_START, end=CALENDAR_END)


def _utc(ts: Any) -> datetime:
    value: datetime = pd.Timestamp(ts).tz_convert("UTC").to_pydatetime()
    return value.astimezone(UTC)


class XnysCalendar:
    """The NYSE calendar plus the configured ``extra_closures``."""

    def __init__(self, extra_closures: Iterable[date] = ()) -> None:
        self._cal = _base_calendar()
        self._extra = frozenset(extra_closures)
        self._early = frozenset(pd.Timestamp(x).date() for x in self._cal.early_closes)
        self._first = date.fromisoformat(CALENDAR_START)
        self._last = date.fromisoformat(CALENDAR_END)

    def _check_range(self, day: date) -> None:
        if not self._first <= day <= self._last:
            raise InvalidRequestError(
                f"{day} is outside the calendar range {self._first} to {self._last}"
            )

    def is_session(self, day: date) -> bool:
        self._check_range(day)
        if day in self._extra:
            return False
        return bool(self._cal.is_session(pd.Timestamp(day)))

    def open_close_utc(self, day: date) -> tuple[datetime, datetime]:
        if not self.is_session(day):
            raise InvalidRequestError(f"{day} is not an XNYS session")
        ts = pd.Timestamp(day)
        return _utc(self._cal.session_open(ts)), _utc(self._cal.session_close(ts))

    def sessions(self, start: date, end: date) -> Sequence[Session]:
        if start > end:
            raise InvalidRequestError(f"start {start} is after end {end}")
        self._check_range(start)
        self._check_range(end)
        out: list[Session] = []
        for ts in self._cal.sessions_in_range(pd.Timestamp(start), pd.Timestamp(end)):
            day = pd.Timestamp(ts).date()
            if day in self._extra:
                continue
            opened, closed = _utc(self._cal.session_open(ts)), _utc(self._cal.session_close(ts))
            out.append(Session(day, opened, closed, early_close=day in self._early))
        return tuple(out)

    def last_closed_session(self, now: datetime) -> date:
        """The latest session whose close is at or before ``now`` (FR-010a: inclusive)."""
        now = require_aware(now, "now")
        day = now.date()
        while True:
            if self.is_session(day) and self.open_close_utc(day)[1] <= now:
                return day
            day -= timedelta(days=1)
