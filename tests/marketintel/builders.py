"""Named market states for spec 002 tests (tasks T006).

The ``FakeMarketReader`` functions are small and generic. Later tasks add more states.
``IntelStoreBuilder`` writes intel store data through the repositories only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from strikelens.marketintel.domain import RunKind, RunResult, RunTrigger
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import IntelStore
from strikelens.marketintel.store.repositories import SnapshotKey
from tests.fakes import FakeCalendar, FakeClock
from tests.marketintel.fakes import FakeMarketReader


def last_sessions(reader: FakeMarketReader, count: int) -> list[date]:
    """The last ``count`` closed sessions of the reader calendar, oldest first."""
    last = reader.last_closed_session()
    first = last - timedelta(days=count * 2 + 15)
    days = [s.day for s in reader.sessions(first, last)]
    if len(days) < count:
        raise ValueError(f"the calendar has {len(days)} sessions before {last}; need {count}")
    return days[-count:]


def uptrend_benchmark(
    reader: FakeMarketReader,
    symbol: str = "SPY",
    sessions: int = 300,
    *,
    start_close: Decimal = Decimal("100"),
    step: Decimal = Decimal("0.5"),
) -> list[date]:
    """Bars that rise by ``step`` each session, up to the last closed session."""
    days = last_sessions(reader, sessions)
    for i, day in enumerate(days):
        reader.add_bar(symbol, day, start_close + step * i)
    return days


def flat_benchmark(
    reader: FakeMarketReader,
    symbol: str = "SPY",
    sessions: int = 300,
    *,
    close: Decimal = Decimal("100"),
) -> list[date]:
    """Bars with one close value, up to the last closed session."""
    days = last_sessions(reader, sessions)
    for day in days:
        reader.add_bar(symbol, day, close)
    return days


def members(reader: FakeMarketReader, index: str, symbols: Sequence[str], from_date: date) -> None:
    """Each symbol is a member of ``index`` from ``from_date`` with no end."""
    for symbol in symbols:
        reader.add_member(index, symbol, from_date)


def spec001_store(
    tmp_path: Path,
    clock: FakeClock,
    bars: Mapping[str, Sequence[tuple[date, Decimal]]],
) -> Path:
    """Build a real spec 001 store file with daily bars and return its path.

    ``bars`` maps a symbol to (session date, close) pairs. Open, high and low equal the close.
    Each bar is retrieved at the close of its session. The store is closed when the function
    returns, so ``api.open_reader(path, clock=clock)`` can open it. The caller sets
    ``STRIKELENS_CONFIG``, because ``open_reader`` loads the spec 001 configuration.
    """
    path = tmp_path / "marketdata.duckdb"
    calendar = XnysCalendar()
    store = Store.open(path, writer=True, clock=clock)
    try:
        repo = Repository(store)
        for symbol, rows in bars.items():
            first = min(day for day, _ in rows)
            sid = repo.ensure_security(
                symbol,
                security_type="stock",
                name=symbol,
                source="test",
                retrieved_at=calendar.open_close_utc(first)[1],
                valid_from=first,
            )
            for day, close in rows:
                repo.upsert_daily_bar(
                    sid,
                    day,
                    (close, close, close, close),
                    1000,
                    source="test",
                    retrieved_at=calendar.open_close_utc(day)[1],
                    run_id=None,
                )
    finally:
        store.close()
    return path


class IntelStoreBuilder:
    """Named intel store states. Each method writes through the repositories and returns keys.

    The builder uses the clock of the store for the time stamps. A method with ``created_at``
    moves the clock to that time for the write and puts it back.
    """

    def __init__(self, store: IntelStore, clock: FakeClock) -> None:
        self.store = store
        self.clock = clock
        self._runs = 0

    def run(
        self,
        *,
        kind: RunKind = RunKind.ANALYSIS,
        trigger: RunTrigger = RunTrigger.MANUAL,
        config_version: str = "cfg1",
        data_date: date | None = None,
        result: RunResult | None = RunResult.OK,
        counts: Mapping[str, Any] | None = None,
        run_id: str | None = None,
    ) -> str:
        """Write one run (ended when ``result`` is not None). Return its run id."""
        self._runs += 1
        rid = run_id or f"run-{self._runs:04d}"
        repo.start_run(
            self.store,
            run_id=rid,
            kind=kind,
            trigger=trigger,
            config_version=config_version,
            data_date=data_date,
        )
        if result is not None:
            repo.end_run(self.store, rid, result=result, counts=counts or {}, data_date=data_date)
        return rid

    def snapshot(
        self,
        data_date: date,
        config_version: str = "cfg1",
        revision: int = 1,
        *,
        created_at: datetime | None = None,
        sections: Mapping[str, Any] | None = None,
        fingerprint: str | None = None,
        notices: Sequence[Any] = (),
        macro_point_in_time: bool = True,
        regime: bool = False,
        breadth: Sequence[str] = (),
        posture: str | None = None,
        rows: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
        run_id: str | None = None,
    ) -> SnapshotKey:
        """Write one snapshot with its run and the optional result rows. Return its key."""
        key = SnapshotKey(data_date, config_version, revision)
        saved = self.clock.now()
        if created_at is not None:
            self.clock.set(created_at)
        try:
            rid = self.run(
                kind=RunKind.ANALYSIS,
                config_version=config_version,
                data_date=data_date,
                run_id=run_id,
            )
            repo.insert_snapshot(
                self.store,
                key,
                input_fingerprint=fingerprint or f"fp-{data_date.isoformat()}-{revision}",
                run_id=rid,
                source_as_of=self.clock.now(),
                macro_point_in_time=macro_point_in_time,
                sections=sections if sections is not None else {"regime": "ok"},
                notices=notices,
            )
        finally:
            self.clock.set(saved)
        if regime:
            repo.insert_results(self.store, "regime", key, [_regime_row(data_date)])
        if breadth:
            repo.insert_results(self.store, "breadth", key, [_breadth_row(c) for c in breadth])
        if posture is not None:
            repo.insert_results(
                self.store,
                "risk_posture",
                key,
                [{"result": posture, "total": 0, "votes": [], "missing_inputs": []}],
            )
        for table, table_rows in (rows or {}).items():
            repo.insert_results(self.store, table, key, table_rows)
        return key

    def snapshot_with_revisions(
        self, data_date: date, n: int, config_version: str = "cfg1", **kwargs: Any
    ) -> list[SnapshotKey]:
        """Write revisions 1 to ``n`` of one data date, each one minute after the one before."""
        base = kwargs.pop("created_at", None) or self.clock.now()
        return [
            self.snapshot(
                data_date,
                config_version,
                revision,
                created_at=base + timedelta(minutes=revision - 1),
                fingerprint=f"fp-{data_date.isoformat()}-{revision}",
                **kwargs,
            )
            for revision in range(1, n + 1)
        ]

    def history(
        self,
        config_version: str,
        start: date,
        end: date,
        calendar: FakeCalendar,
        **kwargs: Any,
    ) -> list[SnapshotKey]:
        """One revision-1 snapshot for each session from ``start`` to ``end`` (both included)."""
        return [
            self.snapshot(s.day, config_version, 1, **kwargs) for s in calendar.sessions(start, end)
        ]

    def brief(
        self,
        brief_day: date,
        version: int | None = None,
        *,
        data_date: date | None = None,
        config_version: str = "cfg1",
        content: str = "Brief text.",
        late: bool = False,
        stale: bool = False,
        missing_data_date: date | None = None,
    ) -> tuple[date, int]:
        """Write briefs of ``brief_day`` up to ``version`` (default 1). Return (day, version).

        The repository numbers the versions. A call writes only the versions after the last
        stored one, so a second call can write a version with other flags.
        """
        target = version or 1
        existing = self.store.one(
            "SELECT coalesce(max(version), 0) FROM brief WHERE brief_day = ?", [brief_day]
        )
        last = int(existing[0]) if existing else 0
        while last < target:
            rid = self.run(kind=RunKind.BRIEF, config_version=config_version, data_date=data_date)
            last = repo.insert_brief(
                self.store,
                {
                    "brief_day": brief_day,
                    "data_date": data_date or brief_day,
                    "config_version": config_version,
                    "run_id": rid,
                    "late": late,
                    "stale": stale,
                    "missing_data_date": missing_data_date,
                    "content": content,
                    "word_count": len(content.split()),
                },
            )
        return brief_day, last


def _regime_row(data_date: date) -> dict[str, Any]:
    return {
        "trend_state": "uptrend",
        "trend_pending": None,
        "trend_pending_count": 0,
        "vol_state": "normal",
        "vol_pending": None,
        "vol_pending_count": 0,
        "regime_start": data_date,
        "stale": False,
        "inputs": {},
        "reasons": [],
    }


def _breadth_row(index_code: str) -> dict[str, Any]:
    return {
        "index_code": index_code,
        "members": 10,
        "covered": 10,
        "coverage": 1.0,
        "advancing": 6,
        "declining": 4,
        "unchanged": 0,
        "left_out_no_prev": 0,
        "net_advances": 2,
        "ad_line": 2,
        "pct_above_20": 0.5,
        "pct_above_50": 0.5,
        "pct_above_200": 0.5,
        "left_out_20": 0,
        "left_out_50": 0,
        "left_out_200": 0,
        "new_highs": 1,
        "new_lows": 0,
        "left_out_52w": 0,
        "incomplete": False,
        "notices": [],
    }


FULL_DAY = date(2026, 3, 10)
FULL_DAY_FIRST = date(2026, 1, 27)


@dataclass(frozen=True)
class FullDay:
    """The two store files of the named state "full day" (features/view.feature)."""

    marketdata_path: Path
    intel_path: Path
    sessions: tuple[date, ...]


def _page_rows() -> dict[str, list[dict[str, Any]]]:
    """Rows of the rotation, macro, cross-asset, sentiment and posture pages of "full day"."""
    day = FULL_DAY

    def rotation(kind: str, symbol: str, rank: int, quadrant: str) -> dict[str, Any]:
        return {
            "group_kind": kind,
            "symbol": symbol,
            "rs_by_period": {"20": 1.5 - rank * 0.4, "60": 2.0 - rank * 0.5},
            "weights_used": {"20": 0.5, "60": 0.5},
            "periods_left_out": [],
            "rs_score": 1.75 - rank * 0.45,
            "rs_momentum": 0.6 - rank * 0.3,
            "rank": rank,
            "rank_change": None if rank == 1 else 1,
            "quadrant": quadrant,
        }

    def asset(name: str, instrument: str, value: str) -> dict[str, Any]:
        return {
            "asset": name,
            "instrument": instrument,
            "value": Decimal(value),
            "trend_state": "uptrend",
            "change_by_period": {"21": 0.5, "63": 1.25},
            "value_date": day,
            "notices": [],
        }

    return {
        "rotation_rank": [
            rotation("sector", "XLE", 1, "leading"),
            rotation("sector", "XLK", 2, "weakening"),
            rotation("sector", "XLU", 3, "lagging"),
            rotation("industry", "SMH", 1, "leading"),
        ],
        "macro_view": [
            {
                "item": "dgs10",
                "value": Decimal("4.250000"),
                "value_date": date(2026, 3, 9),
                "release_date": day,
                "change": Decimal("0.010000"),
                "inverted": None,
                "inverted_sessions": 0,
                "below_zero_count": 0,
                "notices": [],
            },
            {
                "item": "t10y2y",
                "value": Decimal("-0.150000"),
                "value_date": date(2026, 3, 9),
                "release_date": day,
                "change": Decimal("-0.020000"),
                "inverted": True,
                "inverted_sessions": 12,
                "below_zero_count": 12,
                "notices": [],
            },
        ],
        "cross_asset_signal": [
            asset("dollar", "UUP", "28.100000"),
            asset("bonds", "TLT", "92.400000"),
            asset("gold", "GLD", "190.100000"),
            asset("oil", "USO", "71.300000"),
        ],
        "sentiment_reading": [
            {
                "vix_9d": Decimal("15.100000"),
                "vix_30d": Decimal("16.200000"),
                "vix_3m": Decimal("18.300000"),
                "vix_6m": Decimal("19.400000"),
                "term_state": "contango",
                "vix_ratio_30d_3m": 0.885,
                "vix_pct": 41.25,
                "pc_ratio": Decimal("0.910000"),
                "pc_ma10": 0.905,
                "pc_pct": 55.5,
                "flags": [],
                "notices": [],
            }
        ],
    }


def build_full_day(tmp_path: Path, clock: FakeClock) -> FullDay:
    """The named state "full day": bars of SPY for each session from 2026-01-27 to 2026-03-10,
    and one snapshot of 2026-03-10 (revision 2, run ID "01JRUN", version "cfg1") with the
    regime and the breadth of SP500 and NDX, two runs, and two versions of the brief of
    2026-03-11 (for data date 2026-03-10).

    The pages of the rotation, macro, cross-asset and sentiment add their rows later.
    """
    days = tuple(s.day for s in XnysCalendar().sessions(FULL_DAY_FIRST, FULL_DAY))
    closes = [Decimal("601.30") + Decimal("0.25") * i for i in range(len(days))]
    marketdata_path = spec001_store(tmp_path, clock, {"SPY": list(zip(days, closes, strict=True))})
    intel_path = tmp_path / "marketintel.duckdb"
    store = IntelStore.open(intel_path, writer=True, clock=clock)
    try:
        builder = IntelStoreBuilder(store, clock)
        builder.run(
            config_version="cfg1",
            data_date=date(2026, 3, 9),
            result=RunResult.OK,
            run_id="01JOLD",
        )
        builder.snapshot(
            FULL_DAY,
            "cfg1",
            2,
            sections={
                "regime": "ok",
                "breadth": "ok",
                "rotation": "ok",
                "macro": "ok",
                "cross_asset": "ok",
                "sentiment": "ok",
            },
            regime=True,
            breadth=("SP500", "NDX"),
            posture="risk_on",
            rows=_page_rows(),
            run_id="01JRUN",
        )
        # The next Fed meeting and one release, known at the data date (rule 9).
        repo.replace_macro_events(
            store,
            "fred",
            [
                {
                    "event_id": "fred-cpi-2026-03-12",
                    "kind": "release",
                    "series_id": "CPIAUCSL",
                    "event_date": date(2026, 3, 12),
                    "event_time_utc": None,
                    "scheduled": True,
                    "status": "scheduled",
                    "retrieved_at": datetime(2026, 3, 10, 12, 0, tzinfo=UTC),
                }
            ],
        )
        repo.replace_macro_events(
            store,
            "fed_calendar_file",
            [
                {
                    "event_id": "fed-2026-03-18",
                    "kind": "fed_meeting",
                    "series_id": None,
                    "event_date": date(2026, 3, 18),
                    "event_time_utc": None,
                    "scheduled": True,
                    "status": "scheduled",
                    "retrieved_at": datetime(2026, 3, 10, 12, 0, tzinfo=UTC),
                }
            ],
        )
        # The brief of 2026-03-11 for data date 2026-03-10: version 1 on time, version 2 late
        # and stale (features/view.feature, TC-181).
        builder.brief(date(2026, 3, 11), 1, data_date=FULL_DAY, config_version="cfg1")
        builder.brief(
            date(2026, 3, 11), 2, data_date=FULL_DAY, config_version="cfg1", late=True, stale=True
        )
    finally:
        store.close()
    return FullDay(marketdata_path, intel_path, days)
