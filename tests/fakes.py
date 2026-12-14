"""Fakes at the system boundary (tasks T005; test-cases.md Conventions).

The fakes are typed against the ports of contracts/vendor-ports.md. ``mypy --strict`` checks
this file, so a fake that does not match a port fails in CI. TC-155 and TC-156 prove that the
fakes act like the real adapters.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime, time, timedelta

from strikelens.core.clock import Clock
from strikelens.core.errors import InvalidRequestError
from strikelens.core.timeutil import EASTERN, require_aware
from strikelens.marketdata.domain import (
    RawAction,
    RawAsset,
    RawBar,
    Session,
    SourceFinding,
    SourceUnavailable,
)
from strikelens.marketdata.ports import (
    AssetSource,
    CorporateActionSource,
    DailyBarSource,
    IntradayBarSource,
    TradingCalendar,
)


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


class FakeDailyBarSource:
    """Daily bars from a list, with the adapter rules of contracts/vendor-ports.md.

    - Rule 4: no bar for a session whose close is after ``clock.now()``.
    - Rule 2: each bar gets the source name and the time of the request.
    - ``fail_tickers`` raise ``SourceUnavailable``, as an adapter does after its retries.
    """

    def __init__(
        self,
        name: str,
        bars: Sequence[RawBar],
        *,
        clock: FakeClock,
        calendar: TradingCalendar,
        fail: bool = False,
        fail_tickers: Sequence[str] = (),
        findings: Sequence[SourceFinding] = (),
    ) -> None:
        self.name = name
        self._bars = list(bars)
        self._pending = list(findings)  # vendor findings, given once on the first fetch
        self._clock = clock
        self._calendar = calendar
        self.fail = fail
        self.fail_tickers = set(fail_tickers)
        self.requests: list[tuple[tuple[str, ...], date, date]] = []
        self._findings: list[SourceFinding] = []

    def add(self, *bars: RawBar) -> None:
        self._bars.extend(bars)

    def daily_bars(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawBar]:
        self.requests.append((tuple(tickers), start, end))
        wanted = {t.upper() for t in tickers}
        self._findings.extend(f for f in self._pending if f.ticker in wanted)
        self._pending = [f for f in self._pending if f.ticker not in wanted]
        if self.fail or wanted & self.fail_tickers:
            raise SourceUnavailable(self.name, "fake failure")
        now = self._clock.now()
        for bar in self._bars:
            day = bar.session_date
            if bar.ticker not in wanted or day is None or not start <= day <= end:
                continue
            if self._calendar.is_session(day) and self._calendar.open_close_utc(day)[1] > now:
                continue  # the session is not complete
            yield replace(bar, source=self.name, retrieved_at=now)

    def take_findings(self) -> list[SourceFinding]:
        out, self._findings = self._findings, []
        return out


class FakeIntradayBarSource:
    def __init__(self, name: str, bars: Sequence[RawBar], *, clock: FakeClock) -> None:
        self.name = name
        self._bars = list(bars)
        self._clock = clock
        self.requests: list[tuple[tuple[str, ...], datetime, datetime, str]] = []

    def intraday_bars(
        self, tickers: Sequence[str], start_utc: datetime, end_utc: datetime, interval: str
    ) -> Iterator[RawBar]:
        self.requests.append((tuple(tickers), start_utc, end_utc, interval))
        now = self._clock.now()
        for bar in self._bars:
            if bar.ticker in tickers and bar.start_utc and start_utc <= bar.start_utc < end_utc:
                yield replace(bar, source=self.name, retrieved_at=now)

    def take_findings(self) -> list[SourceFinding]:
        return []


class FakeCorporateActionSource:
    def __init__(
        self, name: str, actions: Sequence[RawAction], *, clock: FakeClock, fail: bool = False
    ) -> None:
        self.name = name
        self._actions = list(actions)
        self._clock = clock
        self.fail = fail

    def add(self, *actions: RawAction) -> None:
        self._actions.extend(actions)

    def actions(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawAction]:
        if self.fail:
            raise SourceUnavailable(self.name, "fake failure")
        now = self._clock.now()
        for action in self._actions:
            if action.ticker in tickers and start <= action.ex_date <= end:
                yield replace(action, source=self.name, retrieved_at=now)


class FakeAssetSource:
    def __init__(self, name: str, assets: Sequence[RawAsset]) -> None:
        self.name = name
        self._assets = list(assets)

    def assets(self) -> Iterator[RawAsset]:
        yield from self._assets


def _check_ports() -> None:
    """mypy checks that the fakes match the ports."""
    clock = FakeClock(datetime(2026, 3, 10, tzinfo=UTC))
    cal: TradingCalendar = FakeCalendar({})
    _clock: Clock = clock
    _bars: DailyBarSource = FakeDailyBarSource("x", [], clock=clock, calendar=cal)
    _intraday: IntradayBarSource = FakeIntradayBarSource("x", [], clock=clock)
    _actions: CorporateActionSource = FakeCorporateActionSource("x", [], clock=clock)
    _assets: AssetSource = FakeAssetSource("x", [])
