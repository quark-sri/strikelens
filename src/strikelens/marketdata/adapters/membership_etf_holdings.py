"""Russell 1000 snapshot from the daily holdings file of an ETF (FR-013b, research R6).

Parser ``etf_holdings_csv``: a sponsor CSV with some header lines, a line
``Fund Holdings as of,"Dec 15, 2026"`` and then a table with the columns ``Ticker`` and
``Asset Class``. Only rows with the asset class "Equity" are members.
"""

from __future__ import annotations

import csv
import io
from datetime import UTC, date, datetime  # UTC only to make a date-only parse aware

from strikelens.core.clock import Clock
from strikelens.marketdata.adapters.membership_change_list import read_source
from strikelens.marketdata.domain import MembershipData


class HoldingsFormatError(ValueError):
    """The holdings file does not have the expected lines."""


def parse_holdings(
    text: str, index_code: str, *, source: str, retrieved_at: datetime
) -> MembershipData:
    rows = list(csv.reader(io.StringIO(text)))
    as_of: date | None = None
    header_at: int | None = None
    for i, row in enumerate(rows):
        if row and row[0].strip() == "Fund Holdings as of" and len(row) > 1:
            as_of = datetime.strptime(row[1].strip(), "%b %d, %Y").replace(tzinfo=UTC).date()
        if row and row[0].strip() == "Ticker":
            header_at = i
            break
    if as_of is None or header_at is None:
        raise HoldingsFormatError(f"{source}: no 'Fund Holdings as of' line or no table header")
    header = [h.strip() for h in rows[header_at]]
    ticker_col, class_col = header.index("Ticker"), header.index("Asset Class")
    tickers = tuple(
        row[ticker_col].strip().upper()
        for row in rows[header_at + 1 :]
        if len(row) > class_col and row[class_col].strip() == "Equity" and row[ticker_col].strip()
    )
    return MembershipData(
        index_code=index_code,  # type: ignore[arg-type]
        kind="snapshot",
        source=source,
        version=as_of.isoformat(),
        retrieved_at=retrieved_at,
        current=tickers,
        snapshot_date=as_of,
    )


class EtfHoldingsMembership:
    """MembershipSource for ``etf_holdings_csv``."""

    def __init__(self, index_code: str, source: str, *, clock: Clock):
        self.index_code = index_code
        self.source = source
        self.clock = clock

    def load(self) -> MembershipData:
        return parse_holdings(
            read_source(self.source),
            self.index_code,
            source=self.source,
            retrieved_at=self.clock.now(),
        )
