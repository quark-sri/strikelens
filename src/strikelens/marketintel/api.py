"""Read API of market intelligence, first part (contracts/read-api.md, FR-060).

Each call opens the intel store read-only, reads, and closes it before it returns.
No snapshot gives ``None`` or an empty tuple. A missing store file raises
``StoreUnavailableError``. A busy store raises ``StoreBusyError``.
"""

from __future__ import annotations

import os
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal, cast

from strikelens.config.marketintel import (
    ScheduleConfig,
    intel_config_path,
    load_config,
)
from strikelens.config.marketintel import config_version as _config_version
from strikelens.core.clock import Clock, SystemClock
from strikelens.marketdata import api as _md
from strikelens.marketintel.domain import (
    BreadthResult,
    ConfigVersionInfo,
    CrossAssetSignal,
    MacroEvent,
    MacroItem,
    MarketSnapshot,
    Notice,
    PostureResult,
    PostureValue,
    Quadrant,
    Reason,
    Regime,
    RegimeChange,
    RotationRank,
    RunKind,
    RunResult,
    RunTrigger,
    SectionStatus,
    SentimentReading,
    TermState,
    TrendState,
    VolState,
    Vote,
)
from strikelens.marketintel.runtime import RealSleeper
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import (
    IntelStore,
    StoreBusyError,
    StoreUnavailableError,
    open_with_retries,
)
from strikelens.marketintel.store.repositories import SnapshotKey

__all__ = [
    "BreadthResult",
    "BriefInfo",
    "BriefRecord",
    "ConfigVersionInfo",
    "RunInfo",
    "StoreBusyError",
    "StoreUnavailableError",
    "get_breadth",
    "get_brief",
    "get_macro_events",
    "get_regime",
    "get_regime_changes",
    "get_regime_history",
    "get_snapshot",
    "latest_data_date",
    "list_briefs",
    "list_runs",
    "snapshot_from_row",
    "use_store",
]


@dataclass(frozen=True)
class RunInfo:
    """One row of data-model.md "intel_run"."""

    run_id: str
    kind: RunKind
    trigger: RunTrigger
    config_version: str
    data_date: date | None
    started_at: datetime
    ended_at: datetime | None
    result: RunResult | None
    counts: Mapping[str, Any]


@dataclass(frozen=True)
class BriefInfo:
    """One row of data-model.md "brief" without the content."""

    brief_day: date
    version: int
    data_date: date
    written_at: datetime
    late: bool
    stale: bool


@dataclass(frozen=True)
class BriefRecord(BriefInfo):
    """One row of data-model.md "brief" (the "Brief" of contracts/read-api.md)."""

    config_version: str = ""
    run_id: str = ""
    missing_data_date: date | None = None
    content: str = ""
    word_count: int = 0


# --- The target store -----------------------------------------------------------------------


@dataclass(frozen=True)
class _Target:
    path: Path
    config_version: str
    clock: Clock
    retries: tuple[float, ...]
    benchmark: str = "SPY"


_target: _Target | None = None


@contextmanager
def use_store(
    store_path: Path,
    *,
    config_version: str,
    clock: Clock | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
    benchmark: str = "SPY",
) -> Iterator[None]:
    """Set the store file, the configuration version and the benchmark for one block (tests, the
    view)."""
    global _target
    retries = (
        tuple(busy_retry_seconds)
        if busy_retry_seconds is not None
        else ScheduleConfig().busy_retry_seconds
    )
    previous = _target
    _target = _Target(
        Path(store_path),
        config_version,
        clock if clock is not None else SystemClock(),
        retries,
        benchmark,
    )
    try:
        yield
    finally:
        _target = previous


def _current_target() -> _Target:
    if _target is not None:
        return _target
    config = load_config(intel_config_path(os.environ))
    return _Target(
        Path(config.store.path),
        _config_version(config),
        SystemClock(),
        tuple(config.schedule.busy_retry_seconds),
        config.benchmark,
    )


@contextmanager
def _read(
    config_version: str | None, busy_retry_seconds: Sequence[float] | None
) -> Iterator[tuple[IntelStore, str]]:
    """Open the store read-only for one call and close it at the end (rule 7)."""
    target = _current_target()
    retries = tuple(busy_retry_seconds) if busy_retry_seconds is not None else target.retries
    store = open_with_retries(
        lambda: IntelStore.open(target.path, writer=False, clock=target.clock),
        retries,
        RealSleeper(),
        None,
    )
    try:
        yield store, config_version if config_version is not None else target.config_version
    finally:
        store.close()


# --- Row to domain type ---------------------------------------------------------------------


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


def _notices(items: Sequence[Mapping[str, Any]] | None) -> tuple[Notice, ...]:
    return tuple(Notice.from_json(n) for n in items or ())


def _reasons(items: Sequence[Mapping[str, Any]] | None) -> tuple[Reason, ...]:
    return tuple(
        Reason(
            rule=str(r["rule"]),
            value=r.get("value"),
            limit=r.get("limit"),
            passed=bool(r["passed"]),
        )
        for r in items or ()
    )


_VIX_SYMBOLS = ("VIX",)


def _regime_notices(notices: tuple[Notice, ...], benchmark: str) -> tuple[Notice, ...]:
    """Keep the notices of the regime inputs: those with no symbol and those that name the
    benchmark or the VIX (rule 5, decisions Q26). The job writes only regime notices and these
    series notices to the snapshot, so a notice with no symbol belongs to the regime."""
    inputs = {benchmark.upper(), *_VIX_SYMBOLS}
    return tuple(n for n in notices if not n.symbols or inputs & {s.upper() for s in n.symbols})


def _regime(row: Mapping[str, Any], notices: tuple[Notice, ...], benchmark: str) -> Regime:
    trend_pending = row["trend_pending"]
    vol_pending = row["vol_pending"]
    return Regime(
        data_date=row["data_date"],
        trend=TrendState(row["trend_state"]),
        vol=VolState(row["vol_state"]),
        trend_pending=TrendState(trend_pending) if trend_pending else None,
        trend_pending_count=int(row["trend_pending_count"]),
        vol_pending=VolState(vol_pending) if vol_pending else None,
        vol_pending_count=int(row["vol_pending_count"]),
        start=row["regime_start"],
        stale=bool(row["stale"]),
        reasons=_reasons(row["reasons"]),
        notices=_regime_notices(notices, benchmark),
        inputs=dict(row["inputs"] or {}),
    )


def _label(text: str) -> tuple[TrendState, VolState]:
    """Read the stored text ``"uptrend, low"``."""
    trend, vol = (part.strip() for part in text.split(","))
    return TrendState(trend), VolState(vol)


def _regime_change(row: Mapping[str, Any]) -> RegimeChange:
    return RegimeChange(
        data_date=row["data_date"],
        old=_label(row["old_regime"]),
        new=_label(row["new_regime"]),
        reasons=_reasons(row["reasons"]),
    )


def _breadth(row: Mapping[str, Any]) -> BreadthResult:
    ad_line = row["ad_line"]
    return BreadthResult(
        data_date=row["data_date"],
        index_code=cast(Literal["SP500", "NDX", "R1000"], row["index_code"]),
        members=int(row["members"]),
        covered=int(row["covered"]),
        coverage=float(row["coverage"]),
        advancing=int(row["advancing"]),
        declining=int(row["declining"]),
        unchanged=int(row["unchanged"]),
        left_out_no_prev=int(row["left_out_no_prev"]),
        net_advances=int(row["net_advances"]),
        ad_line=int(ad_line) if ad_line is not None else None,
        pct_above_20=row["pct_above_20"],
        pct_above_50=row["pct_above_50"],
        pct_above_200=row["pct_above_200"],
        left_out_20=int(row["left_out_20"]),
        left_out_50=int(row["left_out_50"]),
        left_out_200=int(row["left_out_200"]),
        new_highs=int(row["new_highs"]),
        new_lows=int(row["new_lows"]),
        left_out_52w=int(row["left_out_52w"]),
        incomplete=bool(row["incomplete"]),
        notices=_notices(row["notices"]),
    )


def _int_map(value: Mapping[str, Any] | None) -> dict[int, Any]:
    return {int(k): v for k, v in (value or {}).items()}


def _rotation(row: Mapping[str, Any]) -> RotationRank:
    quadrant = row["quadrant"]
    return RotationRank(
        data_date=row["data_date"],
        group_kind=cast(Literal["sector", "industry"], row["group_kind"]),
        symbol=row["symbol"],
        rs_by_period=_int_map(row["rs_by_period"]),
        weights_used=_int_map(row["weights_used"]),
        periods_left_out=tuple(int(p) for p in row["periods_left_out"] or ()),
        rs_score=row["rs_score"],
        rs_momentum=row["rs_momentum"],
        rank=row["rank"],
        rank_change=row["rank_change"],
        quadrant=Quadrant(quadrant) if quadrant else cast(Quadrant, None),
        notices=(),
    )


def _cross_asset(row: Mapping[str, Any]) -> CrossAssetSignal:
    trend = row["trend_state"]
    return CrossAssetSignal(
        data_date=row["data_date"],
        asset=cast(Literal["dollar", "bonds", "gold", "oil", "credit_stress"], row["asset"]),
        instrument=row["instrument"],
        value=row["value"],
        trend_state=TrendState(trend) if trend else None,
        change_by_period=_int_map(row["change_by_period"]),
        value_date=row["value_date"],
        notices=_notices(row["notices"]),
    )


def _macro_item(row: Mapping[str, Any]) -> MacroItem:
    return MacroItem(
        data_date=row["data_date"],
        item=row["item"],
        value=row["value"],
        value_date=row["value_date"],
        release_date=row["release_date"],
        change=row["change"],
        inverted=row["inverted"],
        inverted_sessions=int(row["inverted_sessions"] or 0),
        below_zero_count=int(row["below_zero_count"] or 0),
        notices=_notices(row["notices"]),
    )


def _sentiment(row: Mapping[str, Any]) -> SentimentReading:
    return SentimentReading(
        data_date=row["data_date"],
        vix_9d=row["vix_9d"],
        vix_30d=row["vix_30d"],
        vix_3m=row["vix_3m"],
        vix_6m=row["vix_6m"],
        term_state=TermState(row["term_state"]),
        vix_ratio_30d_3m=row["vix_ratio_30d_3m"],
        vix_pct=row["vix_pct"],
        pc_ratio=row["pc_ratio"],
        pc_ma10=row["pc_ma10"],
        pc_pct=row["pc_pct"],
        flags=tuple(str(f) for f in row["flags"] or ()),
        notices=_notices(row["notices"]),
    )


def _posture(row: Mapping[str, Any]) -> PostureResult:
    votes = tuple(
        Vote(
            input=str(v["input"]),
            value=v.get("value"),
            vote=v.get("vote"),
            reason=v.get("reason"),
        )
        for v in row["votes"] or ()
    )
    return PostureResult(
        data_date=row["data_date"],
        result=PostureValue(row["result"]),
        total=int(row["total"] or 0),
        votes=votes,
        missing_inputs=tuple(str(m) for m in row["missing_inputs"] or ()),
    )


def _sections(raw: Mapping[str, Any]) -> tuple[dict[str, SectionStatus], dict[str, str]]:
    """A section is a status text, or an object with ``status`` and ``reason``."""
    statuses: dict[str, SectionStatus] = {}
    reasons: dict[str, str] = {}
    for name, value in raw.items():
        if isinstance(value, Mapping):
            statuses[name] = SectionStatus(value["status"])
            if value.get("reason"):
                reasons[name] = str(value["reason"])
        else:
            statuses[name] = SectionStatus(value)
    return statuses, reasons


def _usable_from(data_date: date) -> datetime:
    """The open of the next session after the data date (FR-048a)."""
    day = data_date + timedelta(days=1)
    while not _md.is_session(day):
        day += timedelta(days=1)
    return _md.session_open_close(day)[0]


def snapshot_from_row(
    store: IntelStore, row: Mapping[str, Any], *, benchmark: str
) -> MarketSnapshot:
    """Build a snapshot from a stored ``snapshot`` row, read through ``store``. ``benchmark``
    picks the regime notices. It does not use the target store."""
    key = SnapshotKey(row["data_date"], row["config_version"], row["revision"])
    notices = _notices(row["notices"])

    def rows(table: str) -> list[dict[str, Any]]:
        return repo.read_results(store, table, key)

    regime_rows = rows("regime")
    sentiment_rows = rows("sentiment_reading")
    posture_rows = rows("risk_posture")
    statuses, reasons = _sections(row["sections"])
    return MarketSnapshot(
        data_date=key.data_date,
        config_version=key.config_version,
        revision=key.revision,
        run_id=row["run_id"],
        created_at=_utc(row["created_at"]),
        usable_from=_usable_from(key.data_date),
        source_as_of=_utc(row["source_as_of"]),
        regime=_regime(regime_rows[0], notices, benchmark) if regime_rows else None,
        breadth=tuple(_breadth(r) for r in rows("breadth")),
        rotation=tuple(_rotation(r) for r in rows("rotation_rank")),
        cross_asset=tuple(_cross_asset(r) for r in rows("cross_asset_signal")),
        macro=tuple(_macro_item(r) for r in rows("macro_view")),
        sentiment=_sentiment(sentiment_rows[0]) if sentiment_rows else None,
        posture=_posture(posture_rows[0]) if posture_rows else None,
        sections=statuses,
        notices=notices,
        section_reasons=reasons,
    )


def _snapshot(store: IntelStore, row: Mapping[str, Any]) -> MarketSnapshot:
    return snapshot_from_row(store, row, benchmark=_current_target().benchmark)


def _brief_info(row: Mapping[str, Any]) -> BriefInfo:
    return BriefInfo(
        brief_day=row["brief_day"],
        version=int(row["version"]),
        data_date=row["data_date"],
        written_at=_utc(row["written_at"]),
        late=bool(row["late"]),
        stale=bool(row["stale"]),
    )


def _brief(row: Mapping[str, Any]) -> BriefRecord:
    info = _brief_info(row)
    return BriefRecord(
        brief_day=info.brief_day,
        version=info.version,
        data_date=info.data_date,
        written_at=info.written_at,
        late=info.late,
        stale=info.stale,
        config_version=row["config_version"],
        run_id=row["run_id"],
        missing_data_date=row["missing_data_date"],
        content=row["content"],
        word_count=int(row["word_count"]),
    )


# --- Functions ------------------------------------------------------------------------------


def latest_data_date(
    *,
    config_version: str | None = None,
    known_at: datetime | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
) -> date | None:
    """The latest data date that has a snapshot, or None."""
    with _read(config_version, busy_retry_seconds) as (store, version):
        return repo.latest_snapshot_date(store, version, known_at=known_at)


def get_snapshot(
    data_date: date,
    *,
    config_version: str | None = None,
    known_at: datetime | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
) -> MarketSnapshot | None:
    """The latest revision of the snapshot of ``data_date``, or None."""
    with _read(config_version, busy_retry_seconds) as (store, version):
        row = repo.latest_snapshot(store, data_date, version, at_or_before=known_at)
        return None if row is None else _snapshot(store, row)


def _macro_event(row: Mapping[str, Any]) -> MacroEvent:
    return MacroEvent(
        event_id=row["event_id"],
        kind=row["kind"],
        series_id=row["series_id"],
        event_date=row["event_date"],
        event_time_utc=None if row["event_time_utc"] is None else _utc(row["event_time_utc"]),
        scheduled=row["scheduled"],
        status=row["status"],
        source=row["source"],
        retrieved_at=_utc(row["retrieved_at"]),
    )


def get_macro_events(
    start: date,
    end: date,
    *,
    as_of: datetime | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
) -> tuple[MacroEvent, ...]:
    """The events from ``start`` to ``end``, by date. With ``as_of``, only the events that the
    store knew at that time (``retrieved_at`` is not after ``as_of``)."""
    with _read(None, busy_retry_seconds) as (store, _version):
        rows = repo.macro_events(store)
    found = [
        _macro_event(r)
        for r in rows
        if start <= r["event_date"] <= end
        and (as_of is None or _utc(r["retrieved_at"]) <= _utc(as_of))
    ]
    return tuple(sorted(found, key=lambda e: (e.event_date, e.event_id)))


def get_regime(
    data_date: date,
    *,
    config_version: str | None = None,
    known_at: datetime | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
) -> Regime | None:
    """The regime of ``data_date``, or None."""
    found = get_regime_history(
        data_date,
        data_date,
        config_version=config_version,
        known_at=known_at,
        busy_retry_seconds=busy_retry_seconds,
    )
    return found[0] if found else None


def get_regime_history(
    start: date,
    end: date,
    *,
    config_version: str | None = None,
    known_at: datetime | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
) -> tuple[Regime, ...]:
    """One regime for each date with a snapshot, in date order. The regime carries the notices
    of its inputs (the benchmark and the VIX)."""
    with _read(config_version, busy_retry_seconds) as (store, version):
        benchmark = _current_target().benchmark
        regimes = repo.read_range(store, "regime", version, start, end, known_at=known_at)
        snapshots = repo.read_range(store, "snapshot", version, start, end, known_at=known_at)
        notices = {s["data_date"]: _notices(s["notices"]) for s in snapshots}
        return tuple(_regime(r, notices.get(r["data_date"], ()), benchmark) for r in regimes)


def get_regime_changes(
    start: date,
    end: date,
    *,
    config_version: str | None = None,
    known_at: datetime | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
) -> tuple[RegimeChange, ...]:
    """The regime changes from ``start`` to ``end``, in date order."""
    with _read(config_version, busy_retry_seconds) as (store, version):
        rows = repo.read_range(store, "regime_change", version, start, end, known_at=known_at)
        return tuple(_regime_change(r) for r in rows)


def get_breadth(
    start: date,
    end: date,
    index_code: str,
    *,
    config_version: str | None = None,
    known_at: datetime | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
) -> tuple[BreadthResult, ...]:
    """The breadth rows of one index from ``start`` to ``end``, in date order."""
    with _read(config_version, busy_retry_seconds) as (store, version):
        rows = repo.read_range(
            store,
            "breadth",
            version,
            start,
            end,
            known_at=known_at,
            where="breadth.index_code = ?",
            params=[index_code],
        )
        return tuple(_breadth(r) for r in rows)


def list_runs(
    *,
    limit: int = 50,
    kind: str | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
) -> tuple[RunInfo, ...]:
    """The newest runs first, at most ``limit``. ``kind`` filters by run kind."""
    with _read(None, busy_retry_seconds) as (store, _version):
        rows = repo.list_runs(store, limit=limit, kind=kind)
        return tuple(
            RunInfo(
                run_id=r["run_id"],
                kind=RunKind(r["kind"]),
                trigger=RunTrigger(r["trigger"]),
                config_version=r["config_version"],
                data_date=r["data_date"],
                started_at=_utc(r["started_at"]),
                ended_at=_utc(r["ended_at"]) if r["ended_at"] is not None else None,
                result=RunResult(r["result"]) if r["result"] else None,
                counts=dict(r["counts"] or {}),
            )
            for r in rows
        )


def get_brief(
    brief_day: date,
    *,
    version: int | None = None,
    busy_retry_seconds: Sequence[float] | None = None,
) -> BriefRecord | None:
    """The brief of ``brief_day``: the latest version, or the chosen ``version``. None when
    there is no such brief."""
    with _read(None, busy_retry_seconds) as (store, _version):
        rows = repo.briefs(store, brief_day, brief_day)
        if version is not None:
            rows = [r for r in rows if r["version"] == version]
        return _brief(rows[-1]) if rows else None


def list_briefs(
    start: date,
    end: date,
    *,
    busy_retry_seconds: Sequence[float] | None = None,
) -> tuple[BriefInfo, ...]:
    """The briefs with a brief day from ``start`` to ``end``, in day and version order."""
    with _read(None, busy_retry_seconds) as (store, _version):
        return tuple(_brief_info(r) for r in repo.briefs(store, start, end))
