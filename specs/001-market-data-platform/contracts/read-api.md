# Contract: Market Data Read API (for other features)

**Module**: `strikelens.marketdata.api` · **Covers**: FR-011, FR-014, FR-015, FR-028, FR-032,
FR-032a, FR-032b, FR-033

Other features (specs 002 to 012) use only this interface. They do not read the database
directly. The signatures below are the contract. The bodies are not part of the contract.

## Types

```python
class Adjustment(StrEnum):
    RAW = "raw"
    SPLITS = "splits"
    SPLITS_AND_DIVIDENDS = "splits_and_dividends"

class NoticeCode(StrEnum):
    SURVIVORSHIP_BIAS = "SURVIVORSHIP_BIAS"        # FR-015
    STALE_DATA = "STALE_DATA"                      # FR-032b
    QUARANTINED_GAP = "QUARANTINED_GAP"            # FR-028
    HISTORY_NOT_AVAILABLE = "HISTORY_NOT_AVAILABLE"  # FR-008
    UNKNOWN_SYMBOL = "UNKNOWN_SYMBOL"

@dataclass(frozen=True)
class Notice:
    code: NoticeCode
    text: str
    symbols: tuple[str, ...] = ()
    dates: tuple[date, ...] = ()

@dataclass(frozen=True)
class Bar:
    symbol: str
    sid: int
    session_date: date          # daily bars
    start_utc: datetime | None  # intraday bars; None for daily
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: int
    source: str
    retrieved_at: datetime      # UTC

@dataclass(frozen=True)
class BarsResult:
    bars: tuple[Bar, ...]
    adjustment: Adjustment                 # always the adjustment that was asked for
    as_of: datetime                        # UTC
    last_complete_session: date | None
    notices: tuple[Notice, ...]
```

## Functions

```python
def get_daily_bars(
    symbols: Sequence[str],
    start: date,
    end: date,
    *,
    adjustment: Adjustment,          # REQUIRED. No default (FR-032a).
    as_of: datetime | None = None,   # None = now. Point-in-time rule (FR-033).
) -> BarsResult: ...

def get_intraday_bars(
    symbols: Sequence[str],
    start_utc: datetime,
    end_utc: datetime,
    *,
    interval: Literal["5m", "1h"],
    adjustment: Adjustment,
    as_of: datetime | None = None,
) -> BarsResult: ...

def get_corporate_actions(
    symbols: Sequence[str], start: date, end: date, *, as_of: datetime | None = None
) -> ActionsResult: ...

def get_index_members(index_code: Literal["SP500", "NDX", "R1000"], on: date) -> MembersResult: ...

def get_universe(name: str, on: date) -> MembersResult: ...

# Calendar (FR-010, FR-011). All times are UTC datetimes.
def is_session(day: date) -> bool: ...
def sessions(start: date, end: date) -> tuple[Session, ...]: ...
def session_open_close(day: date) -> tuple[datetime, datetime]: ...
def last_closed_session(now: datetime | None = None) -> date: ...
```

## Rules

1. `adjustment` is a keyword-only argument with no default. A call that does not give it fails
   with `TypeError` at call time. A call with a value that is not an `Adjustment` fails with
   `InvalidRequestError`. The message lists the three allowed values (FR-032a).
2. The result never contains a bar with `quality_status = quarantined`. When a quarantined bar
   is inside the range, the result has a `QUARANTINED_GAP` notice with the dates (FR-028).
3. When the last readable session is earlier than `last_closed_session()`, the result has a
   `STALE_DATA` notice. The call does not fail (FR-032b).
4. `as_of` filters bars by `retrieved_at ≤ as_of`, bar revisions by `changed_at ≤ as_of`, and
   corporate actions by `known_at ≤ as_of`. Adjustments use only those actions (FR-033).
5. `get_index_members` adds a `SURVIVORSHIP_BIAS` notice when `on` is before
   `index_history_coverage.full_history_from` (FR-015).
6. An unknown symbol gives an `UNKNOWN_SYMBOL` notice, not an exception.
7. All `datetime` values in and out are time-zone aware. A naive `datetime` argument fails with
   `InvalidRequestError` (FR-012).
8. The functions only read. They never call a vendor.

## Errors

| Error | When |
|-------|------|
| `InvalidRequestError` | Bad argument: no time zone, `start > end`, bad adjustment, unknown index. |
| `StoreUnavailableError` | The database file is missing or locked for read. |
