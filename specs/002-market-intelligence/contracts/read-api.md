# Contract: Market Intelligence Read API (for other features)

**Module**: `strikelens.marketintel.api` · **Covers**: FR-005, FR-006, FR-011, FR-027, FR-048,
FR-048a, FR-049, FR-060

Other features (specs 005, 007 to 012) use only this interface. They do not read the
`marketintel` database directly. The signatures are the contract. The bodies are not.

## Types

```python
class TrendState(StrEnum): UPTREND = "uptrend"; SIDEWAYS = "sideways"; DOWNTREND = "downtrend"
class VolState(StrEnum): LOW = "low"; NORMAL = "normal"; HIGH = "high"
class Quadrant(StrEnum): LEADING = "leading"; WEAKENING = "weakening"; LAGGING = "lagging"; IMPROVING = "improving"
class Posture(StrEnum): RISK_ON = "risk_on"; NEUTRAL = "neutral"; RISK_OFF = "risk_off"; NOT_AVAILABLE = "not_available"

@dataclass(frozen=True)
class Reason:
    rule: str                 # for example "close_above_sma200"
    value: float | str | None
    limit: float | str | None
    passed: bool

@dataclass(frozen=True)
class Regime:
    data_date: date
    trend: TrendState
    vol: VolState
    trend_pending: TrendState | None
    trend_pending_count: int
    vol_pending: VolState | None
    vol_pending_count: int
    start: date
    stale: bool
    reasons: tuple[Reason, ...]
    notices: tuple[Notice, ...]   # Notice: data-model.md "Notice"

@dataclass(frozen=True)
class BreadthResult: ...          # fields of data-model.md "breadth"
@dataclass(frozen=True)
class RotationRank: ...           # fields of data-model.md "rotation_rank"
@dataclass(frozen=True)
class PostureResult: ...          # fields of data-model.md "risk_posture"

@dataclass(frozen=True)
class RegimeChange:
    data_date: date
    old: tuple[TrendState, VolState]
    new: tuple[TrendState, VolState]
    reasons: tuple[Reason, ...]

@dataclass(frozen=True)
class CrossAssetSignal: ...       # fields of data-model.md "cross_asset_signal"
@dataclass(frozen=True)
class SentimentReading: ...       # fields of data-model.md "sentiment_reading"
@dataclass(frozen=True)
class MacroEvent: ...             # fields of data-model.md "macro_event"
class Brief: ...                  # fields of data-model.md "brief" (local view)
class BriefInfo: ...              # brief_day, version, data_date, written_at, late, stale
class RunInfo: ...                # fields of data-model.md "intel_run"

@dataclass(frozen=True)
class MarketSnapshot:
    data_date: date
    config_version: str
    revision: int
    run_id: str
    created_at: datetime          # UTC
    usable_from: datetime         # UTC: the open of the next session (FR-048a)
    source_as_of: datetime        # UTC: as_of of the spec 001 reads
    regime: Regime | None
    breadth: tuple[BreadthResult, ...]
    rotation: tuple[RotationRank, ...]
    cross_asset: tuple[CrossAssetSignal, ...]
    macro: tuple[MacroItem, ...]
    sentiment: SentimentReading | None
    posture: PostureResult | None
    sections: Mapping[str, SectionStatus]   # ok, stale, incomplete, not_available + reason
    notices: tuple[Notice, ...]

@dataclass(frozen=True)
class MacroValue:
    series_id: str
    period_date: date
    value: Decimal | None
    release_date: date
    first_release: bool
```

## Functions

Each function that reads results takes the keyword arguments `config_version: str | None =
None`, `known_at: datetime | None = None` and `busy_retry_seconds: Sequence[float] | None =
None` (shown as `**v`; `None` uses the configured retries, `()` turns them off). `known_at` gives the latest
revision made at or before that time; `None` gives the latest revision.

```python
def get_snapshot(data_date: date, **v) -> MarketSnapshot | None
def get_regime(data_date: date, **v) -> Regime | None
def get_regime_history(start: date, end: date, **v) -> tuple[Regime, ...]
def get_regime_changes(start: date, end: date, **v) -> tuple[RegimeChange, ...]
def get_breadth(start: date, end: date, index_code: str, **v) -> tuple[BreadthResult, ...]
def get_rotation(start: date, end: date, group_kind: Literal["sector", "industry"], **v) -> tuple[RotationRank, ...]
def get_cross_asset(start: date, end: date, **v) -> tuple[CrossAssetSignal, ...]
def get_sentiment(start: date, end: date, **v) -> tuple[SentimentReading, ...]
def get_posture(start: date, end: date, **v) -> tuple[PostureResult, ...]
def get_macro_value(series_id: str, *, as_of: datetime) -> MacroValue | None
def get_macro_events(start: date, end: date, *, as_of: datetime | None = None) -> tuple[MacroEvent, ...]
def list_config_versions() -> tuple[ConfigVersionInfo, ...]   # version, first and last data date, created_at
def latest_data_date(**v) -> date | None
# Local view (FR-061 to FR-066)
def get_brief(brief_day: date, *, version: int | None = None) -> Brief | None   # None = latest version
def list_briefs(start: date, end: date) -> tuple[BriefInfo, ...]   # brief_day, version, data_date, written_at, late, stale
def list_runs(*, limit: int = 50, kind: str | None = None) -> tuple[RunInfo, ...]   # newest first; intel_run fields
```

A one-date read uses `start == end`.

## Rules

1. `config_version=None` means the current configuration version. The version hashes only the
   fields that change results (contracts/config.md), so a new Fed meeting or a new path does not
   hide the history.
1a. The snapshot of data date D is usable from the open of the next session (`usable_from`). A
   backtest must not use it before that time (FR-048a).
2. A date with no snapshot gives `None` (or an empty tuple). It never raises.
3. `get_regime_history` gives one `Regime` for each session that has a snapshot, in date order.
4. `get_macro_value` gives the value that was public at `as_of` (data-model.md
   "macro_observation" as-of rule). A naive `datetime` raises `InvalidRequestError`.
5. Each result carries the notices of its inputs (FR-006).
6. The functions only read. They never call a source and never start an analysis.
7. Each call opens the `marketintel` store read-only and closes it before it returns (FR-060).
   When a writer holds the store too long, the call raises `StoreBusyError` after short retries
   (research R15). A caller can turn the retries off (`busy_retry_seconds=()`); the local view
   does this, so a busy store gives `StoreBusyError` at once (decisions Q24). A missing store file raises `StoreUnavailableError`.
8. `get_macro_events` with `as_of` gives the events as they were known at that time
   (`retrieved_at` ≤ `as_of`).
