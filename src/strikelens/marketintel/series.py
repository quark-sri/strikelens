"""Close series from the spec 001 read API (plan.md Key Design Points 1 and 5b, research R2, R3).

All price reads of spec 002 go through ``load_closes``. It reads inside ONE reader block,
asks for split-adjusted bars (FR-007a), and keeps the spec 001 notices (FR-006).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime

import numpy as np
from numpy.typing import NDArray

from strikelens.marketdata.api import Adjustment
from strikelens.marketintel.domain import Notice
from strikelens.marketintel.ports import MarketReaderFactory

__all__ = ["CloseSeries", "load_closes"]


@dataclass(frozen=True)
class CloseSeries:
    """Closes aligned to ``sessions``. A session with no bar has NaN."""

    sessions: tuple[date, ...]
    closes: dict[str, NDArray[np.float64]]  # symbol (upper case) -> one value for each session
    notices: tuple[Notice, ...]
    as_of: datetime
    last_complete_session: date | None
    members: tuple[str, ...] = ()  # point-in-time members, when ``members_of`` was asked


def load_closes(
    symbols: Sequence[str],
    sessions: Sequence[date],
    *,
    factory: MarketReaderFactory,
    as_of: datetime | None = None,
    members_of: tuple[str, date] | None = None,
) -> CloseSeries:
    """Read split-adjusted daily closes of ``symbols`` for ``sessions`` in one reader block.

    ``members_of`` is (index code, date). The members on that date come from the same block.
    Their symbols are not read here: the caller asks for them in a next call.
    """
    days = tuple(sessions)
    if not days:
        raise ValueError("sessions must not be empty")
    wanted = [s.upper() for s in symbols]
    with factory() as reader:
        result = reader.get_daily_bars(
            wanted, min(days), max(days), adjustment=Adjustment.SPLITS, as_of=as_of
        )
        member_result = reader.get_index_members(*members_of) if members_of is not None else None
    index = {day: i for i, day in enumerate(days)}
    closes = {symbol: np.full(len(days), np.nan, dtype=np.float64) for symbol in wanted}
    for bar in result.bars:
        position = index.get(bar.session_date)
        if position is not None and bar.symbol in closes:
            closes[bar.symbol][position] = float(bar.close)
    notices = [Notice.from_marketdata(n) for n in result.notices]
    members: tuple[str, ...] = ()
    if member_result is not None:
        members = tuple(member_result.symbols)
        notices.extend(Notice.from_marketdata(n) for n in member_result.notices)
    return CloseSeries(
        sessions=days,
        closes=closes,
        notices=tuple(notices),
        as_of=result.as_of,
        last_complete_session=result.last_complete_session,
        members=members,
    )
