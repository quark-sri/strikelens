"""Domain types of the market data platform (contracts/read-api.md, contracts/vendor-ports.md).

Prices are exact ``Decimal`` values. Each time is time-zone aware and in UTC.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from strikelens.core.errors import InvalidRequestError
from strikelens.core.timeutil import require_aware

__all__ = [
    "Action",
    "ActionsResult",
    "Adjustment",
    "Bar",
    "BarsResult",
    "InvalidRequestError",
    "MembersResult",
    "MembershipChange",
    "MembershipData",
    "Notice",
    "NoticeCode",
    "RawAction",
    "RawAsset",
    "RawBar",
    "Session",
    "SourceFinding",
    "SourceUnavailable",
    "StoreUnavailableError",
    "TickerPeriod",
    "TickerPeriods",
]

IndexCode = Literal["SP500", "NDX", "R1000"]
INDEX_CODES: tuple[IndexCode, ...] = ("SP500", "NDX", "R1000")


class StoreUnavailableError(RuntimeError):
    """The database file is missing or locked."""


class SourceUnavailable(RuntimeError):
    """A vendor failed after its retries (contracts/vendor-ports.md rule 5)."""

    def __init__(self, source: str, reason: str) -> None:
        self.source = source
        self.reason = reason
        super().__init__(f"{source}: {reason}")


class Adjustment(StrEnum):
    RAW = "raw"
    SPLITS = "splits"
    SPLITS_AND_DIVIDENDS = "splits_and_dividends"


class NoticeCode(StrEnum):
    SURVIVORSHIP_BIAS = "SURVIVORSHIP_BIAS"
    STALE_DATA = "STALE_DATA"
    QUARANTINED_GAP = "QUARANTINED_GAP"
    HISTORY_NOT_AVAILABLE = "HISTORY_NOT_AVAILABLE"
    UNKNOWN_SYMBOL = "UNKNOWN_SYMBOL"
    QUARANTINED_ACTION = "QUARANTINED_ACTION"


@dataclass(frozen=True)
class Notice:
    code: NoticeCode
    text: str
    symbols: tuple[str, ...] = ()
    dates: tuple[date, ...] = ()


@dataclass(frozen=True)
class Session:
    day: date
    open_utc: datetime
    close_utc: datetime
    early_close: bool = False


@dataclass(frozen=True)
class Bar:
    symbol: str
    sid: int
    session_date: date
    start_utc: datetime | None
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    source: str
    retrieved_at: datetime


@dataclass(frozen=True)
class BarsResult:
    bars: tuple[Bar, ...]
    adjustment: Adjustment
    as_of: datetime
    last_complete_session: date | None
    notices: tuple[Notice, ...]


@dataclass(frozen=True)
class Action:
    symbol: str
    sid: int
    action_type: str
    ex_date: date
    split_from: int | None
    split_to: int | None
    cash_amount: Decimal | None
    needs_review: bool
    known_at: datetime
    source: str


@dataclass(frozen=True)
class ActionsResult:
    actions: tuple[Action, ...]
    as_of: datetime
    notices: tuple[Notice, ...]


@dataclass(frozen=True)
class MembersResult:
    name: str
    on: date
    symbols: tuple[str, ...]
    notices: tuple[Notice, ...]


# --- What adapters return (contracts/vendor-ports.md) -----------------------------------


class _Provenance:
    """Each vendor record has an aware retrieval time (FR-022). A naive time is refused."""

    retrieved_at: datetime

    def __post_init__(self) -> None:
        require_aware(self.retrieved_at, "retrieved_at")


@dataclass(frozen=True)
class RawBar(_Provenance):
    ticker: str
    session_date: date | None
    start_utc: datetime | None
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    source: str
    retrieved_at: datetime
    note: str | None = None  # a vendor reason, for example "halted"


@dataclass(frozen=True)
class RawAction(_Provenance):
    ticker: str
    action_type: str  # data-model.md corporate_action.action_type
    ex_date: date
    source: str
    retrieved_at: datetime
    split_from: int | None = None
    split_to: int | None = None
    cash_amount: Decimal | None = None
    announced_on: date | None = None
    related_ticker: str | None = None


@dataclass(frozen=True)
class RawAsset(_Provenance):
    ticker: str
    name: str
    security_type: Literal["stock", "etf"]
    exchange: str
    external_id: str
    active: bool
    source: str
    retrieved_at: datetime
    delisted_on: date | None = None


@dataclass(frozen=True)
class SourceFinding(_Provenance):
    """A vendor record that an adapter rejected, for the quality items (adapter rule 3)."""

    ticker: str
    check_name: str
    reason: str
    values: dict[str, str]
    source: str
    retrieved_at: datetime


@dataclass(frozen=True)
class MembershipChange:
    effective: date
    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()


@dataclass(frozen=True)
class MembershipData(_Provenance):
    index_code: IndexCode
    kind: Literal["change_list", "snapshot"]
    source: str
    version: str
    retrieved_at: datetime
    current: tuple[str, ...] = ()
    changes: tuple[MembershipChange, ...] = ()
    snapshot_date: date | None = None
    covers_from: date | None = None  # the first date that the change list covers (FR-013c)


# --- Ticker periods (FR-003, data-model.md ticker_history) --------------------------------


@dataclass(frozen=True)
class TickerPeriod:
    ticker: str
    sid: int
    valid_from: date  # inclusive
    valid_to: date | None = None  # exclusive; None = current

    def covers(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or day < self.valid_to)

    def overlaps(self, other: TickerPeriod) -> bool:
        a_end = self.valid_to or date.max
        b_end = other.valid_to or date.max
        return self.valid_from < b_end and other.valid_from < a_end


@dataclass
class TickerPeriods:
    """The rule of data-model.md ticker_history: no overlap for one ticker or one sid."""

    _items: list[TickerPeriod] = field(default_factory=list)

    def add(self, period: TickerPeriod) -> None:
        if period.valid_to is not None and period.valid_to <= period.valid_from:
            raise InvalidRequestError(f"ticker period ends before it starts: {period}")
        for old in self._items:
            same_owner = old.ticker == period.ticker or old.sid == period.sid
            if same_owner and old.overlaps(period):
                raise InvalidRequestError(f"ticker periods overlap: {old} and {period}")
        self._items.append(period)

    def resolve(self, ticker: str, day: date) -> int | None:
        for p in self._items:
            if p.ticker == ticker.upper() and p.covers(day):
                return p.sid
        return None

    def ticker_of(self, sid: int, day: date) -> str | None:
        for p in self._items:
            if p.sid == sid and p.covers(day):
                return p.ticker
        return None

    def all(self) -> tuple[TickerPeriod, ...]:
        return tuple(self._items)
