"""Ports: one Protocol for each external source (contracts/vendor-ports.md).

Vendor types and field names stay inside the adapters (constitution VII).
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from datetime import date, datetime
from typing import Protocol

from strikelens.marketdata.domain import (
    MembershipData,
    RawAction,
    RawAsset,
    RawBar,
    Session,
    SourceFinding,
)


class DailyBarSource(Protocol):
    name: str

    def daily_bars(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawBar]: ...

    def take_findings(self) -> list[SourceFinding]:
        """Return and clear the records that the adapter rejected (adapter rule 3)."""
        ...


class IntradayBarSource(Protocol):
    name: str

    def intraday_bars(
        self, tickers: Sequence[str], start_utc: datetime, end_utc: datetime, interval: str
    ) -> Iterator[RawBar]: ...

    def take_findings(self) -> list[SourceFinding]: ...


class CorporateActionSource(Protocol):
    name: str

    def actions(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawAction]: ...


class AssetSource(Protocol):
    name: str

    def assets(self) -> Iterator[RawAsset]: ...


class MembershipSource(Protocol):
    index_code: str

    def load(self) -> MembershipData: ...


class TradingCalendar(Protocol):
    def is_session(self, day: date) -> bool: ...

    def sessions(self, start: date, end: date) -> Sequence[Session]: ...

    def open_close_utc(self, day: date) -> tuple[datetime, datetime]: ...
