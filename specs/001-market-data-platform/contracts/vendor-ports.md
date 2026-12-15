# Contract: Vendor Ports (internal)

**Covers**: FR-021, FR-022, FR-034 · constitution VII

Each external source is behind one port (a `typing.Protocol`). Adapters implement the ports.
Vendor types and vendor field names stay inside the adapter. Tests use fakes or recorded
responses (`respx`). No test calls a real vendor (constitution IV).

```python
@dataclass(frozen=True)
class RawBar:                 # what an adapter returns; prices are Decimal, time is UTC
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

class DailyBarSource(Protocol):
    name: str
    def daily_bars(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawBar]: ...

class IntradayBarSource(Protocol):
    name: str
    def intraday_bars(
        self, tickers: Sequence[str], start_utc: datetime, end_utc: datetime, interval: str
    ) -> Iterator[RawBar]: ...

class CorporateActionSource(Protocol):
    name: str
    def actions(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawAction]: ...

class AssetSource(Protocol):
    name: str
    def assets(self) -> Iterator[RawAsset]: ...   # ticker, name, type, exchange, external ID, status

class MembershipSource(Protocol):
    index_code: str
    def load(self) -> MembershipData: ...         # change list or snapshot

class TradingCalendar(Protocol):
    def is_session(self, day: date) -> bool: ...
    def sessions(self, start: date, end: date) -> Sequence[Session]: ...
    def open_close_utc(self, day: date) -> tuple[datetime, datetime]: ...
```

## Adapters in this feature

| Port | Adapter | Notes |
|------|---------|-------|
| DailyBarSource, IntradayBarSource, CorporateActionSource, AssetSource | `AlpacaAdapter` | Raw bars (`adjustment=raw`), `feed=sip`, end ≥ 15 minutes ago. |
| DailyBarSource | `TiingoAdapter` | Raw OHLCV; `divCash` and `splitFactor` mapped to `RawAction` for the cross-check. |
| MembershipSource | `ChangeListMembership`, `EtfHoldingsMembership` | Parser name from configuration. |
| TradingCalendar | `XnysCalendar` | Wraps `exchange_calendars` plus `extra_closures`. |

## Adapter rules

1. Each adapter obeys its rate limit from configuration (token bucket) (FR-021).
2. Each `RawBar` and `RawAction` has `source` and `retrieved_at` (FR-022).
3. A time stamp from a vendor without a time zone is rejected. The adapter reports it as a
   quality finding (`missing_timezone`). It is never guessed.
4. An adapter never returns a bar for a session that is not complete (FR-019). It uses the
   calendar close time of that session.
5. HTTP 429 and 5xx: retry with back-off up to `max_retries`, then raise `SourceUnavailable`.
   The ingest service then uses the fallback source (FR-021b).
