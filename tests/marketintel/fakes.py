"""Fakes of spec 002 at the system boundary (tasks T005; test-cases.md Conventions).

The fakes are typed against the ports in ``strikelens.marketintel.ports``. ``mypy --strict``
checks this file, so a fake that does not match a port fails in CI. TC-152 and TC-154 prove that
the fakes act like the real adapters and the real read API.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, Protocol, TypeVar

from strikelens.marketdata.adjustment import to_adjustment
from strikelens.marketdata.api import (
    Adjustment,
    Bar,
    BarsResult,
    InvalidRequestError,
    MembersResult,
    Notice,
    NoticeCode,
    Session,
    is_stale,
)
from strikelens.marketdata.membership import INDEX_CODES, survivorship_notice
from strikelens.marketintel.ports import (
    CancelToken,
    FedCalendarSource,
    FedMeeting,
    IndexClose,
    MacroPoint,
    MacroSource,
    MarketReader,
    MarketReaderFactory,
    PutCallPoint,
    PutCallSource,
    Sleeper,
    SourceError,
    StepOutcome,
    StepResult,
    StepRunner,
    VixSource,
)
from tests.fakes import FakeClock

T = TypeVar("T")

# --- Fake sources -----------------------------------------------------------------------------


class _Failing:
    """Shared failure switch. ``fail(item)`` makes each call for that item raise SourceError."""

    def __init__(self) -> None:
        self._failing: dict[str, str] = {}
        self.calls: list[tuple[str, str]] = []  # (method, item)

    def fail(self, item: str, reason: str = "fake failure") -> None:
        self._failing[item] = reason

    def heal(self, item: str) -> None:
        self._failing.pop(item, None)

    def _enter(self, method: str, item: str) -> None:
        self.calls.append((method, item))
        if item in self._failing:
            raise SourceError(item, self._failing[item])


class FakeMacroSource(_Failing):
    """Macro points by series ID. ``add`` takes points, ``add_release_dates`` takes dates."""

    def __init__(
        self,
        observations: Sequence[MacroPoint] = (),
        vintages: Sequence[MacroPoint] = (),
        release_dates: dict[str, Sequence[date]] | None = None,
    ) -> None:
        super().__init__()
        self._observations: list[MacroPoint] = list(observations)
        self._vintages: list[MacroPoint] = list(vintages)
        self._release_dates: dict[str, list[date]] = {
            k: list(v) for k, v in (release_dates or {}).items()
        }

    def add(self, *points: MacroPoint, vintage: bool = False) -> None:
        (self._vintages if vintage else self._observations).extend(points)

    def add_release_dates(self, series_id: str, *days: date) -> None:
        self._release_dates.setdefault(series_id, []).extend(days)

    def observations(self, series_id: str, *, since: date | None) -> Sequence[MacroPoint]:
        self._enter("observations", series_id)
        return [
            p
            for p in self._observations
            if p.series_id == series_id and (since is None or p.period_date >= since)
        ]

    def vintages(self, series_id: str) -> Sequence[MacroPoint]:
        self._enter("vintages", series_id)
        return [p for p in self._vintages if p.series_id == series_id]

    def release_dates(self, series_id: str, start: date, end: date) -> Sequence[date]:
        self._enter("release_dates", series_id)
        days = self._release_dates.get(series_id, [])
        return sorted(d for d in days if start <= d <= end)


class FakeVixSource(_Failing):
    """Index closes by index code (VIX9D, VIX, VIX3M, VIX6M)."""

    def __init__(self, closes: Sequence[IndexClose] = ()) -> None:
        super().__init__()
        self._closes: list[IndexClose] = list(closes)

    def add(self, *closes: IndexClose) -> None:
        self._closes.extend(closes)

    def history(self, index_code: str) -> Sequence[IndexClose]:
        self._enter("history", index_code)
        return sorted(
            (c for c in self._closes if c.index_code == index_code),
            key=lambda c: c.session_date,
        )


class FakePutCallSource(_Failing):
    """Put/call points. The file path is only a key: the fake never reads a file.

    Use ``fail(str(path))`` to make one path fail, as a bad file does.
    """

    def __init__(self, points: Sequence[PutCallPoint] = ()) -> None:
        super().__init__()
        self._points: list[PutCallPoint] = list(points)
        self.paths: list[Path] = []

    def add(self, *points: PutCallPoint) -> None:
        self._points.extend(points)

    def read(self, path: Path) -> Sequence[PutCallPoint]:
        self.paths.append(path)
        self._enter("read", str(path))
        return list(self._points)


class FakeFedCalendarSource(_Failing):
    """Fed meetings. ``fail("meetings")`` makes ``meetings`` raise SourceError."""

    def __init__(self, meetings: Sequence[FedMeeting] = ()) -> None:
        super().__init__()
        self._meetings: list[FedMeeting] = list(meetings)

    def add(self, *meetings: FedMeeting) -> None:
        self._meetings.extend(meetings)

    def meetings(self) -> Sequence[FedMeeting]:
        self._enter("meetings", "meetings")
        return list(self._meetings)


# --- Fake spec 001 reader ---------------------------------------------------------------------


class _Calendar(Protocol):
    """What the fake reader needs from a calendar (``FakeCalendar`` of spec 001 fits it)."""

    def is_session(self, day: date) -> bool: ...

    def sessions(self, start: date, end: date) -> Sequence[Session]: ...

    def open_close_utc(self, day: date) -> tuple[datetime, datetime]: ...

    def last_closed_session(self, now: datetime) -> date: ...


@dataclass(frozen=True)
class _StoredBar:
    session_date: date
    ohlc: tuple[Decimal, Decimal, Decimal, Decimal]
    volume: int
    retrieved_at: datetime
    quarantined: bool = False


@dataclass(frozen=True)
class _Interval:
    symbol: str
    start: date  # inclusive
    end: date | None  # exclusive; None = still a member


_MISSING: Any = object()


class FakeMarketReader:
    """A fake spec 001 reader that fits ``MarketReader``.

    It holds daily bars by symbol, index members as point-in-time intervals, universes and the
    notices to return. ``get_daily_bars`` acts like the real one for the parts that spec 002
    uses: bars in [start, end] in order of the asked symbols and session dates, the ``as_of``
    filter on ``retrieved_at`` (the latest version of a bar that was known at ``as_of`` wins),
    the asked adjustment, ``last_complete_session``, the quarantine gap and stale notices and the
    configured notices. A symbol alias (``add_alias``) acts like a renamed ticker.
    The fake does not adjust prices: the bars that a test adds are the bars that it gets back.
    """

    def __init__(self, calendar: _Calendar, clock: FakeClock) -> None:
        self.calendar = calendar
        self.clock = clock
        self._bars: dict[str, list[_StoredBar]] = {}
        self._intervals: dict[str, list[_Interval]] = {}
        self._universes: dict[str, list[_Interval]] = {}
        self._aliases: dict[str, str] = {}
        self._coverage: dict[str, date] | None = None
        self.notices: list[Notice] = []
        self.member_notices: list[Notice] = []
        self.bar_requests: list[
            tuple[tuple[str, ...], date, date, Adjustment, datetime | None]
        ] = []

    # --- fill ---------------------------------------------------------------------------------

    def add_bar(
        self,
        symbol: str,
        day: date,
        close: Decimal | str,
        *,
        open: Decimal | str | None = None,
        high: Decimal | str | None = None,
        low: Decimal | str | None = None,
        volume: int = 1000,
        retrieved_at: datetime | None = None,
        quarantined: bool = False,
    ) -> None:
        """Add one bar version. Without ``retrieved_at``, use the close of the session.

        A quarantined bar is left out of the result and named in a QUARANTINED_GAP notice.
        """
        c = Decimal(close)
        ohlc = (
            Decimal(open) if open is not None else c,
            Decimal(high) if high is not None else c,
            Decimal(low) if low is not None else c,
            c,
        )
        if retrieved_at is None:
            retrieved_at = self.calendar.open_close_utc(day)[1]
        self._bars.setdefault(symbol.upper(), []).append(
            _StoredBar(day, ohlc, volume, retrieved_at, quarantined)
        )

    def add_alias(self, alias: str, symbol: str) -> None:
        """``alias`` is an old ticker of ``symbol``: a read by ``alias`` gives the same bars."""
        self._aliases[alias.upper()] = symbol.upper()

    def set_coverage(self, index_code: str, full_history_from: date) -> None:
        """Set the start of the full membership history. Then the fake adds the notice
        SURVIVORSHIP_BIAS like the real reader does. Without it, the fake adds none."""
        if self._coverage is None:
            self._coverage = {}
        self._coverage[index_code] = full_history_from

    def add_member(
        self, index_code: str, symbol: str, start: date, end: date | None = None
    ) -> None:
        """``symbol`` is in the index from ``start`` (inclusive) to ``end`` (exclusive)."""
        self._intervals.setdefault(index_code, []).append(_Interval(symbol.upper(), start, end))

    def add_universe(self, name: str, symbol: str, start: date, end: date | None = None) -> None:
        self._universes.setdefault(name, []).append(_Interval(symbol.upper(), start, end))

    # --- MarketReader -------------------------------------------------------------------------

    def get_daily_bars(
        self,
        symbols: Sequence[str],
        start: date,
        end: date,
        *,
        adjustment: Adjustment = _MISSING,
        as_of: datetime | None = None,
    ) -> BarsResult:
        adj = to_adjustment(adjustment)  # like the real reader: no default adjustment
        if start > end:
            raise InvalidRequestError(f"start {start} is after end {end}")
        moment = as_of if as_of is not None else self.clock.now()
        self.bar_requests.append((tuple(symbols), start, end, adj, as_of))
        bars: list[Bar] = []
        unknown: list[str] = []
        notices: list[Notice] = []
        last_dates: list[date] = []
        wanted: set[str] = set()
        try:
            last_closed: date | None = self.calendar.last_closed_session(moment)
        except InvalidRequestError:
            last_closed = None
        stale: list[str] = []
        for symbol in symbols:
            ticker = symbol.upper()
            wanted.add(ticker)
            key = self._aliases.get(ticker, ticker)
            if key not in self._bars:
                unknown.append(ticker)
                continue
            latest: dict[date, _StoredBar] = {}
            for stored in self._bars[key]:
                if stored.retrieved_at > moment:
                    continue
                known = latest.get(stored.session_date)
                if known is None or stored.retrieved_at >= known.retrieved_at:
                    latest[stored.session_date] = stored
            readable_days = [d for d, v in latest.items() if not v.quarantined]
            held = [d for d in sorted(latest) if latest[d].quarantined and start <= d <= end]
            if held:
                notices.append(
                    Notice(
                        NoticeCode.QUARANTINED_GAP,
                        f"{ticker}: {len(held)} quarantined bar(s) left out",
                        symbols=(ticker,),
                        dates=tuple(held),
                    )
                )
            last = max(readable_days) if readable_days else None
            if last is not None:
                last_dates.append(last)
            if is_stale(last, last_closed, end, None):
                stale.append(ticker)
            for day in sorted(readable_days):
                if not start <= day <= end:
                    continue
                s = latest[day]
                bars.append(
                    Bar(
                        symbol=ticker,
                        sid=_sid(key),
                        session_date=day,
                        start_utc=None,
                        open=s.ohlc[0],
                        high=s.ohlc[1],
                        low=s.ohlc[2],
                        close=s.ohlc[3],
                        volume=s.volume,
                        source="fake",
                        retrieved_at=s.retrieved_at,
                    )
                )
        if unknown:
            notices.append(
                Notice(
                    NoticeCode.UNKNOWN_SYMBOL,
                    f"unknown symbol(s): {', '.join(unknown)}",
                    symbols=tuple(unknown),
                )
            )
        if stale:
            notices.append(
                Notice(
                    NoticeCode.STALE_DATA,
                    f"no bar for the last closed session {last_closed}: {', '.join(stale)}",
                    symbols=tuple(stale),
                )
            )
        notices.extend(n for n in self.notices if not n.symbols or wanted & set(n.symbols))
        return BarsResult(
            bars=tuple(bars),
            adjustment=adj,
            as_of=moment,
            last_complete_session=min(last_dates) if last_dates else None,
            notices=tuple(notices),
        )

    def get_index_members(self, index_code: str, on: date) -> MembersResult:
        if index_code not in INDEX_CODES:
            raise InvalidRequestError(
                f"unknown index {index_code!r}; allowed: {', '.join(INDEX_CODES)}"
            )
        return self._members(index_code, on, self._intervals, self._session_on_or_before(on))

    def get_universe(self, name: str, on: date) -> MembersResult:
        if name != "default" and name not in self._universes:
            raise InvalidRequestError(f"unknown universe {name!r}")
        return self._members(name, on, self._universes, self._session_on_or_before(on))

    def _session_on_or_before(self, day: date) -> date:
        """``day`` when it is a session, else the last session before it (FR-014)."""
        found = self.calendar.sessions(day - timedelta(days=14), day)
        return found[-1].day if found else day

    def _members(
        self, name: str, on: date, table: dict[str, list[_Interval]], day: date
    ) -> MembersResult:
        symbols = sorted(
            {
                i.symbol
                for i in table.get(name, [])
                if i.start <= day and (i.end is None or day < i.end)
            }
        )
        notices = list(self.member_notices)
        if self._coverage is not None and name in self._coverage:
            bias = survivorship_notice(self._coverage, [name], on)
            if bias is not None:
                notices.insert(0, bias)
        return MembersResult(name, on, tuple(symbols), tuple(notices))

    def is_session(self, day: date) -> bool:
        return self.calendar.is_session(day)

    def sessions(self, start: date, end: date) -> tuple[Session, ...]:
        return tuple(self.calendar.sessions(start, end))

    def session_open_close(self, day: date) -> tuple[datetime, datetime]:
        return self.calendar.open_close_utc(day)

    def last_closed_session(self, now: datetime | None = None) -> date:
        return self.calendar.last_closed_session(now if now is not None else self.clock.now())


def _sid(ticker: str) -> int:
    """A stable fake security ID for a ticker."""
    total = 0
    for i, ch in enumerate(ticker):
        total += ord(ch) * (31**i)
    return int(total % 1_000_000)


class OpenCounter:
    """Counts the opens and the closes of the reader that ``fake_reader_factory`` returns."""

    def __init__(self) -> None:
        self.opens = 0
        self.closes = 0


def fake_reader_factory(reader: MarketReader) -> MarketReaderFactory:
    """A ``MarketReaderFactory`` that yields ``reader``. The factory has a ``counter`` field."""
    counter = OpenCounter()

    @contextmanager
    def open_reader() -> Iterator[MarketReader]:
        counter.opens += 1
        try:
            yield reader
        finally:
            counter.closes += 1

    def factory() -> AbstractContextManager[MarketReader]:
        return open_reader()

    factory.counter = counter  # type: ignore[attr-defined]
    return factory


def reader_counter(factory: MarketReaderFactory) -> OpenCounter:
    """The open and close counts of a factory from ``fake_reader_factory``."""
    counter: OpenCounter = factory.counter  # type: ignore[attr-defined]
    return counter


# --- Time fakes (decisions Q18, Q19) ----------------------------------------------------------


@dataclass(frozen=True)
class StepScript:
    """A scripted step: it takes ``duration_seconds`` of fake time, then applies ``effect``."""

    duration_seconds: float
    effect: Callable[[], None] | None = None
    result: Literal["ok", "failed"] = "ok"
    value: object = None
    error: str | None = None  # the error text for result "failed"


@dataclass(frozen=True)
class StepLogEntry:
    name: str
    outcome: StepOutcome
    start: datetime
    end: datetime


@dataclass
class _Background:
    name: str
    due: datetime
    start: datetime
    script: StepScript
    timed_out: bool = False  # True: log timed_out at ``due`` and never run the effect


@dataclass
class FakeTimeline:
    """The background steps that wait for their due time. Runner and sleeper share it."""

    pending: list[_Background] = field(default_factory=list)
    log: list[StepLogEntry] = field(default_factory=list)

    def apply_due(self, now: datetime) -> None:
        """Apply each background item that is due at ``now``, oldest first, and log it."""
        due = sorted((b for b in self.pending if b.due <= now), key=lambda b: b.due)
        for item in due:
            self.pending.remove(item)
            if item.timed_out:
                self.log.append(StepLogEntry(item.name, "timed_out", item.start, item.due))
                continue
            if item.script.effect is not None:
                item.script.effect()
            self.log.append(StepLogEntry(item.name, item.script.result, item.start, item.due))

    advance_to = apply_due


class FakeSleeper:
    """``sleep`` moves the fake clock, then applies each due background effect."""

    def __init__(self, clock: FakeClock, timeline: FakeTimeline | None = None) -> None:
        self.clock = clock
        self.timeline = timeline if timeline is not None else FakeTimeline()
        self.sleeps: list[float] = []

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.clock.advance(timedelta(seconds=seconds))
        self.timeline.advance_to(self.clock.now())


class FakeStepRunner:
    """Runs scripted steps with the rule of decisions Q18.

    - Duration over the time-out: the clock moves by the time-out, the outcome is ``timed_out``
      and the effect does not run.
    - Duration up to the time-out: the clock moves by the duration, the effect runs, and the
      result is the scripted one.
    - A step with no script runs in pass-through mode: the real step runs with a fresh
      ``CancelToken``, the clock does not move, and ``after_step(name)`` runs after it. An
      exception gives outcome ``failed`` with the error text.
    """

    def __init__(
        self,
        clock: FakeClock,
        scripts: dict[str, StepScript] | None = None,
        *,
        timeline: FakeTimeline | None = None,
        after_step: Callable[[str], None] | None = None,
    ) -> None:
        self.clock = clock
        self.scripts: dict[str, StepScript] = scripts if scripts is not None else {}
        self.timeline = timeline if timeline is not None else FakeTimeline()
        self.after_step = after_step

    @property
    def log(self) -> list[StepLogEntry]:
        """One entry for each finished step: name, outcome, start, end."""
        return self.timeline.log

    def run(
        self, name: str, step: Callable[[CancelToken], T], *, timeout_seconds: float
    ) -> StepResult[T]:
        start = self.clock.now()
        script = self.scripts.get(name)
        if script is None:
            return self._pass_through(name, step, start)
        if script.duration_seconds > timeout_seconds:
            self.clock.advance(timedelta(seconds=timeout_seconds))
            self.timeline.advance_to(self.clock.now())
            self._record(name, "timed_out", start)
            return StepResult(name, "timed_out", error=f"{name}: timed out")
        self.clock.advance(timedelta(seconds=script.duration_seconds))
        self.timeline.advance_to(self.clock.now())
        if script.effect is not None:
            script.effect()
        self._record(name, script.result, start)
        if script.result == "failed":
            return StepResult(name, "failed", error=script.error or f"{name}: scripted failure")
        value: T | None = script.value  # type: ignore[assignment]
        return StepResult(name, "ok", value=value)

    def start_background(
        self, name: str, step: Callable[[CancelToken], T], *, timeout_seconds: float
    ) -> None:
        start = self.clock.now()
        script = self.scripts.get(name)
        if script is None:
            self._pass_through(name, step, start)
            return
        if script.duration_seconds > timeout_seconds:
            end = start + timedelta(seconds=timeout_seconds)
            self.timeline.pending.append(_Background(name, end, start, script, timed_out=True))
            return
        due = start + timedelta(seconds=script.duration_seconds)
        self.timeline.pending.append(_Background(name, due, start, script))

    def _pass_through(
        self, name: str, step: Callable[[CancelToken], T], start: datetime
    ) -> StepResult[T]:
        result: StepResult[T]
        try:
            result = StepResult(name, "ok", value=step(CancelToken()))
        except Exception as exc:  # the runner reports each step error as a failed step
            result = StepResult(name, "failed", error=str(exc))
        if self.after_step is not None:
            self.after_step(name)
        self._record(name, result.outcome, start)
        return result

    def _record(self, name: str, outcome: StepOutcome, start: datetime) -> None:
        self.timeline.log.append(StepLogEntry(name, outcome, start, self.clock.now()))


# --- Fake store lock holder (decisions Q18) ---------------------------------------------------


class BusyError(Exception):
    """The default error of the lock holder. Task T017 passes ``StoreBusyError`` instead."""


class FakeStoreLockHolder:
    """Simulates another process that holds the intel store.

    ``hold(start, seconds)`` adds the window [start, start + seconds): the start is inside and
    the end is outside. ``check()`` raises the error when ``clock.now()`` is inside a window.

    Plug-in for the store (task T017): give the real error class as ``error``, for example
    ``FakeStoreLockHolder(clock, error=StoreBusyError)``, and give ``holder.check`` to the
    store-open helper as its injectable hook. The helper calls the hook before each open, read
    or write. ``error`` is a class or a factory that takes the message text.
    """

    def __init__(self, clock: FakeClock, error: Callable[[str], Exception] = BusyError) -> None:
        self.clock = clock
        self._error = error
        self._windows: list[tuple[datetime, datetime]] = []
        self.refused = 0  # the number of refused checks

    def hold(self, start: datetime, seconds: float) -> None:
        self._windows.append((start, start + timedelta(seconds=seconds)))

    def is_held(self) -> bool:
        now = self.clock.now()
        return any(a <= now < b for a, b in self._windows)

    def check(self) -> None:
        if self.is_held():
            self.refused += 1
            raise self._error(f"the intel store is busy at {self.clock.now().isoformat()}")


def _check_ports() -> None:
    """mypy checks that the fakes match the ports."""
    import datetime as _dt

    from tests.fakes import FakeCalendar

    clock = FakeClock(_dt.datetime(2026, 3, 10, tzinfo=_dt.UTC))
    _macro: MacroSource = FakeMacroSource()
    _vix: VixSource = FakeVixSource()
    _pc: PutCallSource = FakePutCallSource()
    _fed: FedCalendarSource = FakeFedCalendarSource()
    _reader: MarketReader = FakeMarketReader(FakeCalendar({}), clock)
    _runner: StepRunner = FakeStepRunner(clock)
    _sleeper: Sleeper = FakeSleeper(clock)
