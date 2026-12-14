"""Fakes at the system boundary (tasks T005; test-cases.md Conventions).

The fakes are typed against the ports of contracts/vendor-ports.md. ``mypy --strict`` checks
this file, so a fake that does not match a port fails in CI. TC-155 and TC-156 prove that the
fakes act like the real adapters.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, date, datetime, time, timedelta

from strikelens.core.clock import Clock
from strikelens.core.errors import InvalidRequestError
from strikelens.core.timeutil import EASTERN, require_aware
from strikelens.marketdata.domain import Session
from strikelens.marketdata.ports import TradingCalendar


class FakeClock:
    """A frozen UTC clock. Tests move it on purpose with ``set`` or ``advance``."""

    def __init__(self, now: datetime) -> None:
        self._now = require_aware(now)

    def now(self) -> datetime:
        return self._now

    def set(self, now: datetime) -> None:
        self._now = require_aware(now)

    def advance(self, delta: timedelta) -> None:
        self._now += delta


class FakeCalendar:
    """A small hand-typed XNYS calendar for unit tests (typed as ``TradingCalendar``).

    ``days`` maps a session date to its (open, close) in UTC. A date that is not in the map is
    not a session. ``early`` lists the early-close sessions.
    """

    def __init__(
        self,
        days: dict[date, tuple[datetime, datetime]],
        early: frozenset[date] = frozenset(),
    ) -> None:
        self._days = {d: (require_aware(o), require_aware(c)) for d, (o, c) in days.items()}
        self._early = early

    @classmethod
    def regular(
        cls, start: date, end: date, *, closed: tuple[date, ...] = (), early: tuple[date, ...] = ()
    ) -> FakeCalendar:
        """Weekdays from ``start`` to ``end``, minus ``closed``. Times follow US Eastern time."""
        days: dict[date, tuple[datetime, datetime]] = {}
        day = start
        while day <= end:
            if day.weekday() < 5 and day not in closed:
                close_et = time(13) if day in early else time(16)
                days[day] = (
                    datetime.combine(day, time(9, 30), EASTERN).astimezone(UTC),
                    datetime.combine(day, close_et, EASTERN).astimezone(UTC),
                )
            day += timedelta(days=1)
        return cls(days, frozenset(early))

    def is_session(self, day: date) -> bool:
        return day in self._days

    def open_close_utc(self, day: date) -> tuple[datetime, datetime]:
        if day not in self._days:
            raise InvalidRequestError(f"{day} is not an XNYS session")
        return self._days[day]

    def sessions(self, start: date, end: date) -> Sequence[Session]:
        return tuple(
            Session(d, o, c, early_close=d in self._early)
            for d, (o, c) in sorted(self._days.items())
            if start <= d <= end
        )

    def last_closed_session(self, now: datetime) -> date:
        now = require_aware(now)
        closed = [d for d, (_, c) in self._days.items() if c <= now]
        if not closed:
            raise InvalidRequestError(f"no session closed before {now}")
        return max(closed)


def _check_ports() -> None:
    """mypy checks that the fakes match the ports."""
    _cal: TradingCalendar = FakeCalendar({})
    _clock: Clock = FakeClock(datetime(2026, 3, 10, tzinfo=UTC))
