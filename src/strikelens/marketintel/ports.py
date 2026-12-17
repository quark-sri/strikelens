"""Ports of spec 002 (contracts/source-ports.md, decisions Q18).

Each external source has one port. Vendor types stay in the adapters. The step runner and the
Sleeper make time testable: tests use fakes that move the ``FakeClock``.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Literal, Protocol, TypeVar

from strikelens.marketdata.api import Adjustment, BarsResult, MembersResult, Session

__all__ = [
    "CancelToken",
    "FedCalendarSource",
    "FedMeeting",
    "IndexClose",
    "MacroPoint",
    "MacroSource",
    "MarketReader",
    "MarketReaderFactory",
    "PutCallPoint",
    "PutCallSource",
    "Sleeper",
    "SourceError",
    "StepCancelled",
    "StepOutcome",
    "StepResult",
    "StepRunner",
    "VixSource",
]


class SourceError(Exception):
    """An external source failed (HTTP error, time-out, bad file). The message names the item."""

    def __init__(self, item: str, reason: str) -> None:
        super().__init__(f"{item}: {reason}")
        self.item = item
        self.reason = reason


@dataclass(frozen=True)
class MacroPoint:
    series_id: str
    period_date: date
    value: Decimal | None
    realtime_start: date
    realtime_end: date | None


class MacroSource(Protocol):
    def observations(self, series_id: str, *, since: date | None) -> Sequence[MacroPoint]: ...

    def vintages(self, series_id: str) -> Sequence[MacroPoint]: ...

    def release_dates(self, series_id: str, start: date, end: date) -> Sequence[date]: ...


@dataclass(frozen=True)
class IndexClose:
    index_code: str  # VIX9D, VIX, VIX3M, VIX6M
    session_date: date
    close: Decimal


class VixSource(Protocol):
    def history(self, index_code: str) -> Sequence[IndexClose]: ...


@dataclass(frozen=True)
class PutCallPoint:
    session_date: date
    equity_pc_ratio: Decimal


class PutCallSource(Protocol):
    def read(self, path: Path) -> Sequence[PutCallPoint]: ...


@dataclass(frozen=True)
class FedMeeting:
    start: date
    end: date
    statement_time_et: time | None
    scheduled: bool


class FedCalendarSource(Protocol):
    def meetings(self) -> Sequence[FedMeeting]: ...


# --- Spec 001 read API (FR-001) ---------------------------------------------------------------


class MarketReader(Protocol):
    """The part of the spec 001 read API that spec 002 uses. ``MarketDataReader`` fits it."""

    def get_daily_bars(
        self,
        symbols: Sequence[str],
        start: date,
        end: date,
        *,
        adjustment: Adjustment = ...,
        as_of: datetime | None = None,
    ) -> BarsResult: ...

    def get_index_members(self, index_code: str, on: date) -> MembersResult: ...

    def get_universe(self, name: str, on: date) -> MembersResult: ...

    def is_session(self, day: date) -> bool: ...

    def sessions(self, start: date, end: date) -> tuple[Session, ...]: ...

    def session_open_close(self, day: date) -> tuple[datetime, datetime]: ...

    def last_closed_session(self, now: datetime | None = None) -> date: ...


# Opens a reader for one block of work and closes it at the end. Real: ``api.open_reader``.
MarketReaderFactory = Callable[[], AbstractContextManager[MarketReader]]


# --- Time ports (decisions Q18) -------------------------------------------------------------


class StepCancelled(Exception):
    """The step passed its time-out. A store-open helper raises it when the token is set."""


class CancelToken:
    """Set by the step runner at the time-out of a step. Safe to share with a worker thread."""

    def __init__(self) -> None:
        self._event = threading.Event()

    def cancel(self) -> None:
        self._event.set()

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def check(self) -> None:
        """Raise ``StepCancelled`` when the token is set."""
        if self._event.is_set():
            raise StepCancelled("the step passed its time-out")


T = TypeVar("T")

StepOutcome = Literal["ok", "failed", "timed_out"]


@dataclass(frozen=True)
class StepResult[T]:
    """The result of one step: ``value`` is set only when ``outcome`` is ``ok``."""

    name: str
    outcome: StepOutcome
    value: T | None = None
    error: str | None = None


class StepRunner(Protocol):
    """Runs one step with a time-out and a cancel token (decisions Q18)."""

    def run(
        self,
        name: str,
        step: Callable[[CancelToken], T],
        *,
        timeout_seconds: float,
    ) -> StepResult[T]: ...

    def start_background(
        self,
        name: str,
        step: Callable[[CancelToken], T],
        *,
        timeout_seconds: float,
    ) -> None:
        """Start a step that runs while the caller waits (decisions Q19)."""
        ...


class Sleeper(Protocol):
    def sleep(self, seconds: float) -> None: ...
