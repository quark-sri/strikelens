"""The one reader of the local view (contracts/view.md rules 3, 4, 11).

It reads only through the read APIs, with no busy retries (one try for each read). It maps the
store errors and the missing snapshot to messages. After an error it makes no other read.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Protocol

from strikelens.config.marketdata import load_config as _load_marketdata_config
from strikelens.config.marketintel import intel_config_path as _intel_config_path
from strikelens.config.marketintel import load_config as _load_intel_config
from strikelens.core.clock import Clock, SystemClock
from strikelens.core.timeutil import to_eastern
from strikelens.marketdata.api import Adjustment, BarsResult, InvalidRequestError, open_reader
from strikelens.marketdata.api import NoticeCode as MarketdataNoticeCode
from strikelens.marketdata.api import StoreUnavailableError as MarketdataUnavailableError
from strikelens.marketintel import api as _intel_api
from strikelens.marketintel.api import StoreBusyError, StoreUnavailableError
from strikelens.marketintel.domain import (
    BreadthResult,
    MacroEvent,
    MarketSnapshot,
    Regime,
    RegimeChange,
)
from strikelens.view.snapshot_data import CrossAssetData, MacroData, RotationData, SentimentData

__all__ = [
    "SESSION_LIMIT",
    "BreadthData",
    "BriefData",
    "BriefVersion",
    "CrossAssetData",
    "IntelApi",
    "MacroData",
    "MarketDataPage",
    "MarketReader",
    "Message",
    "PageData",
    "RegimeData",
    "RotationData",
    "RunRow",
    "RunsData",
    "SentimentData",
    "ViewSources",
    "clock_date",
    "default_date",
    "read_page",
]

SESSION_LIMIT = 252  # decisions Q30
_LOOKBACK_DAYS = 420  # more than 252 sessions in calendar days
_NO_RETRY: tuple[float, ...] = ()  # decisions Q24

BUSY = "store busy, try again"
NO_INTEL = 'no market intelligence store yet: run "strikelens intel analyze"'
MARKET_BUSY = "market data store busy or unreadable, try again"
NO_MARKET = 'no market data store yet: run "strikelens data backfill"'


class RunLike(Protocol):
    """The fields of a run that the view uses (data-model.md "intel_run")."""

    @property
    def run_id(self) -> str: ...
    @property
    def kind(self) -> str: ...
    @property
    def trigger(self) -> str: ...
    @property
    def config_version(self) -> str: ...
    @property
    def data_date(self) -> date | None: ...
    @property
    def started_at(self) -> datetime: ...
    @property
    def ended_at(self) -> datetime | None: ...
    @property
    def result(self) -> str | None: ...
    @property
    def counts(self) -> object: ...


class BriefInfoLike(Protocol):
    """The fields of a brief list entry that the view uses (data-model.md "brief")."""

    @property
    def brief_day(self) -> date: ...
    @property
    def version(self) -> int: ...
    @property
    def data_date(self) -> date: ...
    @property
    def written_at(self) -> datetime: ...
    @property
    def late(self) -> bool: ...
    @property
    def stale(self) -> bool: ...


class BriefLike(BriefInfoLike, Protocol):
    """A brief with its content."""

    @property
    def config_version(self) -> str: ...
    @property
    def run_id(self) -> str: ...
    @property
    def content(self) -> str: ...


class IntelApi(Protocol):
    """The functions of the spec 002 read API that the view uses."""

    def latest_data_date(
        self,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> date | None: ...

    def get_snapshot(
        self,
        data_date: date,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> MarketSnapshot | None: ...

    def get_macro_events(
        self,
        start: date,
        end: date,
        *,
        as_of: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> tuple[MacroEvent, ...]: ...

    def get_regime_history(
        self,
        start: date,
        end: date,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> tuple[Regime, ...]: ...

    def get_regime_changes(
        self,
        start: date,
        end: date,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> tuple[RegimeChange, ...]: ...

    def get_breadth(
        self,
        start: date,
        end: date,
        index_code: str,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> tuple[BreadthResult, ...]: ...

    def list_briefs(
        self, start: date, end: date, *, busy_retry_seconds: Sequence[float] | None = None
    ) -> Sequence[BriefInfoLike]: ...

    def get_brief(
        self,
        brief_day: date,
        *,
        version: int | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> BriefLike | None: ...

    def list_runs(
        self,
        *,
        limit: int = 50,
        kind: str | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> Sequence[RunLike]: ...


class MarketReader(Protocol):
    """The part of the spec 001 reader that the view uses."""

    def get_daily_bars(
        self,
        symbols: Sequence[str],
        start: date,
        end: date,
        *,
        adjustment: Adjustment,
        as_of: datetime | None = None,
    ) -> BarsResult: ...


@dataclass(frozen=True)
class ViewSources:
    intel: IntelApi
    intel_store_path: Path
    marketdata_reader: Callable[[], AbstractContextManager[MarketReader]]
    marketdata_store_path: Path
    clock: Clock
    benchmark: str = "SPY"
    breadth_indexes: tuple[str, ...] = ("SP500", "NDX")


@dataclass(frozen=True)
class Message:
    """A page that shows lines only: no tables and no header."""

    lines: tuple[str, ...]


@dataclass(frozen=True)
class MarketDataPage:
    symbol: str
    bars: BarsResult  # cut to the last 252 sessions


@dataclass(frozen=True)
class RegimeData:
    snapshot: MarketSnapshot
    history: tuple[Regime, ...]
    changes: tuple[RegimeChange, ...]
    bars: BarsResult | None  # None when the spec 001 store gave no closes
    bars_error: str | None


@dataclass(frozen=True)
class BreadthData:
    snapshot: MarketSnapshot
    series: tuple[tuple[str, tuple[BreadthResult, ...]], ...]  # cut to 252 results


@dataclass(frozen=True)
class RunRow:
    run_id: str
    kind: str
    trigger: str
    config_version: str
    data_date: date | None
    started_at: datetime
    ended_at: datetime | None
    result: str | None
    counts: object


@dataclass(frozen=True)
class RunsData:
    runs: tuple[RunRow, ...]


@dataclass(frozen=True)
class BriefVersion:
    brief_day: date
    version: int
    data_date: date
    written_at: datetime
    late: bool
    stale: bool


@dataclass(frozen=True)
class BriefData:
    versions: tuple[BriefVersion, ...]  # all versions of the brief day, in order
    shown: int  # the version that the page shows
    content: str  # as stored
    brief_day: date  # the fields of the shown version, for the header
    data_date: date
    config_version: str
    run_id: str
    late: bool
    stale: bool


PageData = (
    MarketDataPage
    | RegimeData
    | BreadthData
    | BriefData
    | RunsData
    | RotationData
    | MacroData
    | CrossAssetData
    | SentimentData
)


class _StopRead(Exception):
    """Carries a message out of a read."""

    def __init__(self, *lines: str) -> None:
        super().__init__(lines)
        self.lines = lines


def default_date(src: ViewSources) -> date | Message | None:
    """The latest data date of the current version, or None when there is no snapshot.

    A busy or missing store gives the message of rule 4 (rule 1, decisions Q22).
    """
    try:
        return src.intel.latest_data_date(busy_retry_seconds=_NO_RETRY)
    except StoreBusyError:
        return Message((BUSY,))
    except StoreUnavailableError:
        return Message((NO_INTEL,))


def clock_date(src: ViewSources) -> date:
    """Today in New York by the clock of the sources. The Market data page uses it when there is
    no intel date."""
    return to_eastern(src.clock.now()).date()


def read_page(
    src: ViewSources,
    page: str,
    day: date,
    *,
    symbol: str | None = None,
    version: int | None = None,
) -> PageData | Message:
    """Read the data of one page. A store error or a missing snapshot gives a ``Message``.

    The Market data page shows ``symbol``, by default the benchmark.
    """
    try:
        if page == "Market data":
            return _market_data(src, symbol or src.benchmark, day)
        if page == "Runs":
            return _runs(src)
        if page == "Brief":
            return _brief(src, day, version)
        snapshot = _snapshot(src, day)
        if page == "Regime":
            return _regime(src, snapshot, day)
        if page == "Breadth":
            return _breadth(src, snapshot, day)
        if page == "Rotation":
            return RotationData(snapshot)
        if page == "Macro":
            return _macro(src, snapshot)
        if page == "Cross-asset and posture":
            return CrossAssetData(snapshot)
        if page == "Sentiment":
            return SentimentData(snapshot)
    except _StopRead as stop:
        return Message(stop.lines)
    except StoreBusyError:
        return Message((BUSY,))
    except StoreUnavailableError:
        return Message((NO_INTEL,))
    raise ValueError(f"page not built: {page}")


def _snapshot(src: ViewSources, day: date) -> MarketSnapshot:
    snapshot = src.intel.get_snapshot(day, busy_retry_seconds=_NO_RETRY)
    if snapshot is not None:
        return snapshot
    latest = src.intel.latest_data_date(busy_retry_seconds=_NO_RETRY)
    if latest is None:
        raise _StopRead("no snapshot yet")
    raise _StopRead(f"no snapshot for {day.isoformat()}", f"latest: {latest.isoformat()}")


def _read_bars(src: ViewSources, symbol: str, day: date) -> BarsResult:
    """Read the bars up to ``day`` and keep the last 252 sessions (decisions Q30)."""
    try:
        with src.marketdata_reader() as reader:
            result = reader.get_daily_bars(
                [symbol],
                day - timedelta(days=_LOOKBACK_DAYS),
                day,
                adjustment=Adjustment.SPLITS,
            )
    except MarketdataUnavailableError as error:
        # The spec 001 API gives this error for a locked and for a missing file (decisions Q28).
        if src.marketdata_store_path.exists():
            raise _StopRead(MARKET_BUSY) from error
        raise _StopRead(NO_MARKET) from error
    bars = result.bars[-SESSION_LIMIT:]
    return BarsResult(
        bars, result.adjustment, result.as_of, result.last_complete_session, result.notices
    )


def _market_data(src: ViewSources, symbol: str, day: date) -> MarketDataPage:
    unknown = _StopRead(f"unknown symbol: {symbol}")
    try:
        bars = _read_bars(src, symbol, day)
    except InvalidRequestError as error:
        raise unknown from error
    if not bars.bars and any(n.code is MarketdataNoticeCode.UNKNOWN_SYMBOL for n in bars.notices):
        raise unknown
    return MarketDataPage(symbol, bars)


def _window_start(day: date, bars: BarsResult | None) -> date:
    if bars is not None and bars.bars:
        return bars.bars[0].session_date
    return day - timedelta(days=_LOOKBACK_DAYS)


def _regime(src: ViewSources, snapshot: MarketSnapshot, day: date) -> RegimeData:
    bars: BarsResult | None = None
    bars_error: str | None = None
    try:
        bars = _read_bars(src, src.benchmark, day)
    except _StopRead as stop:
        bars_error = f"closes of {src.benchmark} not shown: {stop.lines[0]}"
    start = _window_start(day, bars)
    history = src.intel.get_regime_history(start, day, busy_retry_seconds=_NO_RETRY)
    changes = src.intel.get_regime_changes(start, day, busy_retry_seconds=_NO_RETRY)
    return RegimeData(snapshot, history[-SESSION_LIMIT:], changes, bars, bars_error)


def _macro(src: ViewSources, snapshot: MarketSnapshot) -> MacroData:
    """The macro items and the events from the data date to 30 days later (rule 9)."""
    events = src.intel.get_macro_events(
        snapshot.data_date,
        snapshot.data_date + timedelta(days=30),
        as_of=snapshot.usable_from,
        busy_retry_seconds=_NO_RETRY,
    )
    return MacroData(snapshot, events)


def _breadth(src: ViewSources, snapshot: MarketSnapshot, day: date) -> BreadthData:
    start = day - timedelta(days=_LOOKBACK_DAYS)
    series = tuple(
        (
            code,
            src.intel.get_breadth(start, day, code, busy_retry_seconds=_NO_RETRY)[-SESSION_LIMIT:],
        )
        for code in src.breadth_indexes
    )
    return BreadthData(snapshot, series)


_BRIEF_WINDOW_DAYS = 10  # the brief of a data date is written within some days after it


def _brief(src: ViewSources, day: date, version: int | None) -> BriefData:
    """The brief for data date ``day`` (decisions Q29, contracts/view.md rule 10).

    Among the brief days with a version for ``day``, take the day where that version is not
    stale. If there is none, take the earliest day.
    """
    listed = src.intel.list_briefs(
        day, day + timedelta(days=_BRIEF_WINDOW_DAYS), busy_retry_seconds=_NO_RETRY
    )
    matching: dict[date, list[BriefInfoLike]] = {}
    for b in listed:
        if b.data_date == day:
            matching.setdefault(b.brief_day, []).append(b)
    if not matching:
        raise _StopRead(f"no brief for data date {day.isoformat()}")
    fresh = [d for d, vs in matching.items() if not max(vs, key=lambda v: v.version).stale]
    brief_day = max(fresh) if fresh else min(matching)
    wanted = version if version is not None else max(v.version for v in matching[brief_day])
    brief = src.intel.get_brief(brief_day, version=wanted, busy_retry_seconds=_NO_RETRY)
    if brief is None:
        raise _StopRead(f"no brief version {version} for {brief_day.isoformat()}")
    versions = tuple(
        BriefVersion(b.brief_day, b.version, b.data_date, b.written_at, b.late, b.stale)
        for b in listed
        if b.brief_day == brief_day
    )
    return BriefData(
        versions,
        brief.version,
        brief.content,
        brief.brief_day,
        brief.data_date,
        brief.config_version,
        brief.run_id,
        brief.late,
        brief.stale,
    )


def _runs(src: ViewSources) -> RunsData:
    runs = src.intel.list_runs(limit=50, busy_retry_seconds=_NO_RETRY)
    return RunsData(
        tuple(
            RunRow(
                str(r.run_id),
                str(r.kind),
                str(r.trigger),
                r.config_version,
                r.data_date,
                r.started_at,
                r.ended_at,
                None if r.result is None else str(r.result),
                r.counts,
            )
            for r in runs
        )
    )


def sources_from_config(env: Mapping[str, str]) -> ViewSources:
    """Build the sources from the configuration files. No store is opened here.

    Only this module imports the read APIs (contracts/view.md rule 11, TC-177).
    """
    intel_config = _load_intel_config(_intel_config_path(env))
    marketdata_config = Path(env.get("STRIKELENS_CONFIG", "config/marketdata.yaml"))
    marketdata_store = Path(_load_marketdata_config(marketdata_config).store.path)
    clock = SystemClock()
    return ViewSources(
        intel=_intel_api,
        intel_store_path=Path(intel_config.store.path),
        marketdata_reader=partial(open_reader, marketdata_store, clock=clock),
        marketdata_store_path=marketdata_store,
        clock=clock,
        benchmark=intel_config.benchmark,
        breadth_indexes=tuple(intel_config.breadth_indexes),
    )
