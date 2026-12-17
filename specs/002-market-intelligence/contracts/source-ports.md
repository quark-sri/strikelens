# Contract: Source Ports and Adapters

**Module**: `strikelens.marketintel.ports` · **Covers**: FR-025, FR-025a, FR-030, FR-030a,
FR-036, FR-037, FR-051, constitution VII

Each external source has one port. Adapters live in `marketintel/adapters/`. Vendor types stay
in the adapter. Tests use fakes typed against the ports, or the real adapter with `respx` and
recorded files.

```python
@dataclass(frozen=True)
class MacroPoint:
    series_id: str
    period_date: date
    value: Decimal | None
    realtime_start: date
    realtime_end: date | None

class MacroSource(Protocol):
    def observations(self, series_id: str, *, since: date | None) -> Sequence[MacroPoint]: ...
    def vintages(self, series_id: str) -> Sequence[MacroPoint]: ...            # ALFRED, all releases
    def release_dates(self, series_id: str, start: date, end: date) -> Sequence[date]: ...

@dataclass(frozen=True)
class IndexClose:
    index_code: str            # VIX9D, VIX, VIX3M, VIX6M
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
```

## Adapter rules

| Adapter | Rules |
|---------|-------|
| `fred.py` | Key from `FRED_API_KEY`. Uses the spec 001 rate limiter. `"."` becomes `None`. Both `observations` and `vintages` ask for `realtime_start=1776-07-04` and `realtime_end=9999-12-31` (`observations` adds `observation_start` = `since`), so each row has its real release date (research R7, SA-6). A plain request with no real-time arguments is not allowed. `release_dates` uses the release of the series with `include_release_dates_with_no_data=true`, so future dates come back. HTTP errors and time-outs raise `SourceError` with the series ID. |
| `cboe_vix.py` | One CSV for each index (`<CODE>_History.csv`). Dates `MM/DD/YYYY`. Uses the `CLOSE` column. A row with a bad value is left out and logged. HTTP errors and time-outs raise SourceError with the index code. |
| `putcall_file.py` | CSV with the header `date,equity_pc_ratio`. ISO dates. A bad row stops the import with the line number (data rows count from 1; the header is not counted, TC-056); nothing is stored. |
| `fed_calendar_file.py` | Reads `config/fed_calendar.yaml` through the configuration loader. |

The jobs record `source` and `retrieved_at` for each stored value (constitution V).
