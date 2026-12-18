"""Page models and the view reader (tasks T092; features/view.feature, TC-171 to TC-173,
TC-179, TC-180, TC-187). All read API results are fakes in memory. The state is "full day"."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from strikelens.marketdata.domain import Adjustment, Bar, BarsResult, InvalidRequestError
from strikelens.marketdata.domain import Notice as MarketdataNotice
from strikelens.marketdata.domain import NoticeCode as MarketdataNoticeCode
from strikelens.marketdata.domain import StoreUnavailableError as MarketdataUnavailableError
from strikelens.marketintel.api import StoreBusyError, StoreUnavailableError
from strikelens.marketintel.domain import (
    BreadthResult,
    CrossAssetSignal,
    MacroEvent,
    MacroItem,
    MarketSnapshot,
    Notice,
    NoticeCode,
    PostureResult,
    PostureValue,
    Quadrant,
    Reason,
    Regime,
    RegimeChange,
    RotationRank,
    SectionStatus,
    SentimentReading,
    TermState,
    TrendState,
    VolState,
    Vote,
)
from strikelens.view.data import MarketDataPage, Message, ViewSources, default_date, read_page
from strikelens.view.model import PageModel
from strikelens.view.pages import build_page
from tests.fakes import FakeClock

BUILT_PAGES = (
    "Market data",
    "Regime",
    "Breadth",
    "Rotation",
    "Macro",
    "Cross-asset and posture",
    "Sentiment",
    "Brief",
    "Runs",
)
PAGE_TASK: dict[str, str] = {}  # every page is built
DAY = date(2026, 3, 10)
NOW = datetime(2026, 3, 11, 12, 0, tzinfo=UTC)
STALE_SPY = Notice(
    NoticeCode.STALE_DATA, "no bar for the last closed session 2026-03-10: SPY", ("SPY",)
)
STALE_XLE = Notice(
    NoticeCode.STALE_DATA, "no bar for the last closed session 2026-03-10: XLE", ("XLE",)
)


def _need_built(page: str) -> None:
    if page not in BUILT_PAGES:
        pytest.skip(f"page not built yet: {PAGE_TASK[page]}")


def _weekdays(first: date, last: date) -> list[date]:
    out = []
    day = first
    while day <= last:
        if day.weekday() < 5 and day != date(2026, 2, 16):
            out.append(day)
        day += timedelta(days=1)
    return out


def _bars(days: Sequence[date], symbol: str = "SPY") -> tuple[Bar, ...]:
    out = []
    for i, day in enumerate(days):
        close = Decimal("601.30") + Decimal("0.25") * i
        out.append(
            Bar(
                symbol=symbol,
                sid=1,
                session_date=day,
                start_utc=None,
                open=close - Decimal("0.20"),
                high=close + Decimal("1.00"),
                low=close - Decimal("0.90"),
                close=close,
                volume=1_000_000 + i,
                source="fake",
                retrieved_at=NOW,
            )
        )
    return tuple(out)


class FakeReader:
    """A fake spec 001 reader. It records each read in ``calls``."""

    def __init__(
        self, bars: Sequence[Bar], calls: list[str], notices: tuple[MarketdataNotice, ...] = ()
    ) -> None:
        self._bars = bars
        self._calls = calls
        self._notices = notices
        self.error: Exception | None = None

    def get_daily_bars(
        self,
        symbols: Sequence[str],
        start: date,
        end: date,
        *,
        adjustment: Adjustment,
        as_of: datetime | None = None,
    ) -> BarsResult:
        self._calls.append("get_daily_bars")
        if self.error is not None:
            raise self.error
        assert adjustment is Adjustment.SPLITS
        rows = tuple(
            b for b in self._bars if b.symbol in symbols and start <= b.session_date <= end
        )
        last = rows[-1].session_date if rows else None
        return BarsResult(rows, adjustment, NOW, last, self._notices)


@dataclass(frozen=True)
class FakeRun:
    run_id: str
    kind: str
    trigger: str
    config_version: str
    data_date: date | None
    started_at: datetime
    ended_at: datetime | None
    result: str
    counts: dict[str, int]


@dataclass(frozen=True)
class FakeBrief:
    brief_day: date
    version: int
    data_date: date
    written_at: datetime
    late: bool
    stale: bool
    config_version: str = "cfg1"
    run_id: str = "01JBRIEF"
    missing_data_date: date | None = None
    content: str = "Brief text."
    word_count: int = 2


@dataclass
class FakeIntel:
    """A fake read API of spec 002. The first call raises ``error`` when it is set."""

    calls: list[str]
    snapshots: dict[tuple[date, str], MarketSnapshot] = field(default_factory=dict)
    history: tuple[Regime, ...] = ()
    changes: tuple[RegimeChange, ...] = ()
    breadth: dict[str, tuple[BreadthResult, ...]] = field(default_factory=dict)
    runs: tuple[FakeRun, ...] = ()
    briefs: tuple[FakeBrief, ...] = ()
    events: tuple[MacroEvent, ...] = ()
    error: Exception | None = None
    version: str = "cfg1"
    retries: list[Any] = field(default_factory=list)
    asked_events: list[Any] = field(default_factory=list)

    def _enter(self, name: str, busy_retry_seconds: Sequence[float] | None) -> None:
        self.calls.append(name)
        self.retries.append(busy_retry_seconds)
        if self.error is not None:
            raise self.error

    def latest_data_date(
        self,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> date | None:
        self._enter("latest_data_date", busy_retry_seconds)
        days = [d for d, v in self.snapshots if v == self.version]
        return max(days) if days else None

    def get_snapshot(
        self,
        data_date: date,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> MarketSnapshot | None:
        self._enter("get_snapshot", busy_retry_seconds)
        return self.snapshots.get((data_date, config_version or self.version))

    def get_macro_events(
        self,
        start: date,
        end: date,
        *,
        as_of: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> tuple[MacroEvent, ...]:
        self._enter("get_macro_events", busy_retry_seconds)
        self.asked_events.append((start, end, as_of))
        return tuple(e for e in self.events if start <= e.event_date <= end)

    def get_regime_history(
        self,
        start: date,
        end: date,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> tuple[Regime, ...]:
        self._enter("get_regime_history", busy_retry_seconds)
        return tuple(r for r in self.history if start <= r.data_date <= end)

    def get_regime_changes(
        self,
        start: date,
        end: date,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> tuple[RegimeChange, ...]:
        self._enter("get_regime_changes", busy_retry_seconds)
        return tuple(c for c in self.changes if start <= c.data_date <= end)

    def get_breadth(
        self,
        start: date,
        end: date,
        index_code: str,
        *,
        config_version: str | None = None,
        known_at: datetime | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> tuple[BreadthResult, ...]:
        self._enter("get_breadth", busy_retry_seconds)
        return tuple(b for b in self.breadth.get(index_code, ()) if start <= b.data_date <= end)

    def list_briefs(
        self, start: date, end: date, *, busy_retry_seconds: Sequence[float] | None = None
    ) -> tuple[FakeBrief, ...]:
        self._enter("list_briefs", busy_retry_seconds)
        return tuple(b for b in self.briefs if start <= b.brief_day <= end)

    def get_brief(
        self,
        brief_day: date,
        *,
        version: int | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> FakeBrief | None:
        self._enter("get_brief", busy_retry_seconds)
        found = [b for b in self.briefs if b.brief_day == brief_day]
        if version is not None:
            found = [b for b in found if b.version == version]
        return max(found, key=lambda b: b.version) if found else None

    def list_runs(
        self,
        *,
        limit: int = 50,
        kind: str | None = None,
        busy_retry_seconds: Sequence[float] | None = None,
    ) -> tuple[FakeRun, ...]:
        self._enter("list_runs", busy_retry_seconds)
        return self.runs[:limit]


def _regime(day: date, i: int = 0, notices: tuple[Notice, ...] = ()) -> Regime:
    return Regime(
        data_date=day,
        trend=TrendState.UPTREND,
        vol=VolState.NORMAL,
        trend_pending=TrendState.DOWNTREND,
        trend_pending_count=2,
        vol_pending=None,
        vol_pending_count=0,
        start=date(2026, 2, 20),
        stale=False,
        reasons=(),
        notices=notices,
        inputs={
            "close": 612.345,
            "sma50": 605.5 + i,
            "sma200": None if i == 0 else 590.125,
            "slope200": 0.25,
            "rv20": 0.14865,
            "rv_pct": 45.25,
            "vix": 18.45,
            "vix_pct": 62.55,
        },
    )


def _breadth(day: date, code: str, ad_line: int) -> BreadthResult:
    return BreadthResult(
        data_date=day,
        index_code=code,  # type: ignore[arg-type]
        members=503,
        covered=500,
        coverage=0.946,
        advancing=300,
        declining=180,
        unchanged=15,
        left_out_no_prev=5,
        net_advances=120,
        ad_line=ad_line,
        pct_above_20=55.55,
        pct_above_50=61.25,
        pct_above_200=70.04,
        left_out_20=1,
        left_out_50=2,
        left_out_200=3,
        new_highs=25,
        new_lows=6,
        left_out_52w=2,
        incomplete=False,
    )


def _snapshot(day: date, version: str = "cfg1", **sections: SectionStatus) -> MarketSnapshot:
    rotation = RotationRank(
        data_date=day,
        group_kind="sector",
        symbol="XLE",
        rs_by_period={},
        weights_used={},
        periods_left_out=(),
        rs_score=1.0,
        rs_momentum=0.455,
        rank=1,
        rank_change=None,
        quadrant=Quadrant.LEADING,
        notices=(STALE_XLE,),
    )
    status = {
        s: SectionStatus.OK
        for s in ("regime", "breadth", "rotation", "macro", "cross_asset", "sentiment")
    }
    status.update(sections)
    return MarketSnapshot(
        data_date=day,
        config_version=version,
        revision=2,
        run_id="01JRUN",
        created_at=NOW,
        usable_from=NOW,
        source_as_of=NOW,
        regime=_regime(day, 4, (STALE_SPY,)),
        breadth=(_breadth(day, "SP500", 4210),),
        rotation=(rotation,),
        cross_asset=(
            CrossAssetSignal(
                day, "gold", "GLD", Decimal("190.10"), TrendState.UPTREND, {21: 0.5, 63: 1.25}, day
            ),
        ),
        macro=(
            MacroItem(
                day, "t10y2y", Decimal("-0.1500"), day, day, Decimal("-0.0200"), True, 12, 12
            ),
        ),
        sentiment=SentimentReading(
            day,
            Decimal("15.1"),
            Decimal("16.2"),
            Decimal("18.3"),
            None,
            TermState.CONTANGO,
            0.8851,
            41.25,
            Decimal("0.91"),
            0.9051,
            55.55,
            ("high_pc",),
        ),
        posture=PostureResult(
            day, PostureValue.NEUTRAL, 1, (Vote("vix", 18.0, 1), Vote("credit", None, None)), ()
        ),
        sections=status,
        notices=(STALE_SPY, STALE_XLE),
    )


def _sources(
    tmp_path: Path,
    intel: FakeIntel,
    reader: FakeReader,
    *,
    store_exists: bool = True,
) -> ViewSources:
    market_path = tmp_path / "marketdata.duckdb"
    if store_exists:
        market_path.write_text("")

    @contextmanager
    def open_reader() -> Iterator[FakeReader]:
        yield reader

    def factory() -> AbstractContextManager[FakeReader]:
        return open_reader()

    return ViewSources(
        intel=intel,
        intel_store_path=tmp_path / "marketintel.duckdb",
        marketdata_reader=factory,
        marketdata_store_path=market_path,
        clock=FakeClock(NOW),
    )


def _full_day(tmp_path: Path) -> tuple[ViewSources, FakeIntel, FakeReader, list[str]]:
    calls: list[str] = []
    days = _weekdays(date(2026, 1, 27), DAY)
    last5 = days[-5:]
    intel = FakeIntel(
        calls,
        snapshots={(DAY, "cfg1"): _snapshot(DAY)},
        history=tuple(_regime(d, i) for i, d in enumerate(last5)),
        changes=(
            RegimeChange(
                date(2026, 2, 20),
                (TrendState.SIDEWAYS, VolState.NORMAL),
                (TrendState.UPTREND, VolState.NORMAL),
                (Reason("close_above_sma200", 600.0, 590.0, True),),
            ),
        ),
        breadth={
            "SP500": tuple(_breadth(d, "SP500", 4000 + 70 * i) for i, d in enumerate(last5)),
            "NDX": tuple(_breadth(d, "NDX", 900 + 10 * i) for i, d in enumerate(last5)),
        },
        briefs=(
            FakeBrief(
                date(2026, 3, 11), 1, DAY, datetime(2026, 3, 11, 13, 0, tzinfo=UTC), False, False
            ),
            FakeBrief(
                date(2026, 3, 11), 2, DAY, datetime(2026, 3, 11, 15, 0, tzinfo=UTC), True, True
            ),
        ),
        events=(
            MacroEvent(
                "fed-2026-03-18",
                "fed_meeting",
                None,
                date(2026, 3, 18),
                None,
                True,
                "scheduled",
                "fed_calendar_file",
                NOW,
            ),
            MacroEvent(
                "fred-cpi",
                "release",
                "CPIAUCSL",
                date(2026, 3, 12),
                None,
                True,
                "scheduled",
                "fred",
                NOW,
            ),
            MacroEvent(
                "late", "release", "GDP", date(2026, 4, 20), None, True, "scheduled", "fred", NOW
            ),
        ),
        runs=(
            FakeRun(
                "01JRUN",
                "analysis",
                "schedule",
                "cfg1",
                DAY,
                datetime(2026, 3, 10, 22, 0, tzinfo=UTC),
                datetime(2026, 3, 10, 22, 5, tzinfo=UTC),
                "ok",
                {"written": 5, "skipped": 0, "notices": 1},
            ),
            FakeRun(
                "01JOLD",
                "marketdata_refresh",
                "manual",
                "cfg1",
                None,
                datetime(2026, 3, 9, 22, 0, tzinfo=UTC),
                None,
                "failed",
                {},
            ),
        ),
    )
    spy_notice = MarketdataNotice(MarketdataNoticeCode.STALE_DATA, "stale SPY", ("SPY",))
    reader = FakeReader(_bars(days), calls, (spy_notice,))
    return _sources(tmp_path, intel, reader), intel, reader, calls


def _model(src: ViewSources, page: str, day: date = DAY) -> PageModel:
    data = read_page(src, page, day)
    assert not isinstance(data, Message), data
    return build_page(data)


def _table(model: PageModel, name: str) -> Any:
    return next(t for t in model.tables if t.name == name)


@pytest.mark.tc("TC-171")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("page", "header", "notices"),
    [
        (
            "Regime",
            {
                "data date": "2026-03-10",
                "run ID": "01JRUN",
                "configuration version": "cfg1",
                "revision": "2",
            },
            ("STALE_DATA: no bar for the last closed session 2026-03-10: SPY",),
        ),
        (
            "Rotation",
            {
                "data date": "2026-03-10",
                "run ID": "01JRUN",
                "configuration version": "cfg1",
                "revision": "2",
            },
            ("STALE_DATA: no bar for the last closed session 2026-03-10: XLE",),
        ),
        (
            "Breadth",
            {
                "data date": "2026-03-10",
                "run ID": "01JRUN",
                "configuration version": "cfg1",
                "revision": "2",
            },
            (),
        ),
        (
            "Macro",
            {
                "data date": "2026-03-10",
                "run ID": "01JRUN",
                "configuration version": "cfg1",
                "revision": "2",
            },
            (),
        ),
        (
            "Cross-asset and posture",
            {
                "data date": "2026-03-10",
                "run ID": "01JRUN",
                "configuration version": "cfg1",
                "revision": "2",
                "posture": "neutral (total 1)",
            },
            (),
        ),
        (
            "Sentiment",
            {
                "data date": "2026-03-10",
                "run ID": "01JRUN",
                "configuration version": "cfg1",
                "revision": "2",
            },
            (),
        ),
        (
            "Market data",
            {
                "symbol": "SPY",
                "from": "2026-01-27",
                "to": "2026-03-10",
                "last complete session": "2026-03-10",
                "as of": "2026-03-11T12:00:00Z",
            },
            ("STALE_DATA: stale SPY",),
        ),
        (
            "Brief",
            {
                "brief day": "2026-03-11",
                "version": "2",
                "data date": "2026-03-10",
                "configuration version": "cfg1",
                "run ID": "01JBRIEF",
                "late": "True",
                "stale": "True",
            },
            (),
        ),
        ("Runs", {}, ()),
    ],
)
def test_page_header_and_own_notices(
    tmp_path: Path, page: str, header: dict[str, str], notices: tuple[str, ...]
) -> None:
    _need_built(page)
    # Given the "full day" results with a STALE_DATA notice on the regime and on the rotation
    src, _, _, _ = _full_day(tmp_path)
    # When the page model is built
    model = _model(src, page)
    # Then the header, the notices and the last line are as the scenario says
    assert dict(model.header) == header
    assert model.notices == notices
    assert model.footer == "Not investment advice."


@pytest.mark.tc("TC-172")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("page", "snapshots", "lines"),
    [
        (
            "Regime",
            [(date(2026, 3, 6), "cfg1"), (date(2026, 3, 9), "cfg1")],
            ("no snapshot for 2026-03-10", "latest: 2026-03-09"),
        ),
        (
            "Breadth",
            [(date(2026, 3, 12), "cfg1")],
            ("no snapshot for 2026-03-10", "latest: 2026-03-12"),
        ),
        ("Regime", [], ("no snapshot yet",)),
        ("Regime", [(DAY, "cfg0")], ("no snapshot yet",)),
    ],
)
def test_no_snapshot_gives_a_message(
    tmp_path: Path, page: str, snapshots: list[tuple[date, str]], lines: tuple[str, ...]
) -> None:
    # Given an intel store with the stored snapshots
    calls: list[str] = []
    intel = FakeIntel(calls, snapshots={(d, v): _snapshot(d, v) for d, v in snapshots})
    src = _sources(tmp_path, intel, FakeReader((), calls))
    # When the view reader reads the page
    result = read_page(src, page, DAY)
    # Then it gives the message lines and no page data (so no tables and no header)
    assert isinstance(result, Message)
    assert result.lines == lines


@pytest.mark.tc("TC-173")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("page", "api", "error", "file_exists", "message"),
    [
        ("Regime", "intel", StoreBusyError("busy"), True, "store busy, try again"),
        (
            "Regime",
            "intel",
            StoreUnavailableError("missing"),
            False,
            'no market intelligence store yet: run "strikelens intel analyze"',
        ),
        (
            "Market data",
            "marketdata",
            MarketdataUnavailableError("locked"),
            True,
            "market data store busy or unreadable, try again",
        ),
        (
            "Market data",
            "marketdata",
            MarketdataUnavailableError("missing"),
            False,
            'no market data store yet: run "strikelens data backfill"',
        ),
    ],
)
def test_store_error_gives_a_message_after_one_read(
    tmp_path: Path,
    page: str,
    api: str,
    error: Exception,
    file_exists: bool,
    message: str,
) -> None:
    # Given a read API that raises on the first call
    src, intel, reader, calls = _full_day(tmp_path)
    if api == "intel":
        intel.error = error
    else:
        reader.error = error
    if not file_exists:
        src.marketdata_store_path.unlink()
    # When the view reader reads the page
    result = read_page(src, page, DAY)
    # Then it shows the message, with one call in total and no busy retries
    assert isinstance(result, Message)
    assert result.lines == (message,)
    assert len(calls) == 1
    assert all(r == () for r in intel.retries)


@pytest.mark.tc("TC-179")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("snapshots", "expected"),
    [
        ([(date(2026, 3, 6), "cfg1"), (date(2026, 3, 9), "cfg1")], date(2026, 3, 9)),
        ([], None),
        ([(date(2026, 3, 9), "cfg0")], None),
    ],
)
def test_default_date_is_the_latest_snapshot(
    tmp_path: Path, snapshots: list[tuple[date, str]], expected: date | None
) -> None:
    calls: list[str] = []
    intel = FakeIntel(calls, snapshots={(d, v): _snapshot(d, v) for d, v in snapshots})
    src = _sources(tmp_path, intel, FakeReader((), calls))
    assert default_date(src) == expected


@pytest.mark.tc("support")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("error", "message"),
    [
        (StoreBusyError("locked"), "store busy, try again"),
        (
            StoreUnavailableError("missing"),
            'no market intelligence store yet: run "strikelens intel analyze"',
        ),
    ],
)
def test_default_date_gives_the_message_of_a_store_error(
    tmp_path: Path, error: Exception, message: str
) -> None:
    calls: list[str] = []
    src = _sources(tmp_path, FakeIntel(calls, error=error), FakeReader((), calls))
    result = default_date(src)
    assert isinstance(result, Message)
    assert result.lines == (message,)


@pytest.mark.tc("support")
@pytest.mark.unit
def test_market_data_reads_a_second_symbol_and_maps_an_unknown_one(tmp_path: Path) -> None:
    calls: list[str] = []
    days = _weekdays(date(2026, 3, 2), DAY)
    reader = FakeReader(_bars(days, "SPY") + _bars(days, "QQQ"), calls)
    src = _sources(tmp_path, FakeIntel(calls), reader)
    # A second symbol shows its own bars. The default is the benchmark.
    second = read_page(src, "Market data", DAY, symbol="QQQ")
    assert isinstance(second, MarketDataPage)
    assert second.symbol == "QQQ"
    assert {b.symbol for b in second.bars.bars} == {"QQQ"}
    default = read_page(src, "Market data", DAY)
    assert isinstance(default, MarketDataPage)
    assert default.symbol == "SPY"
    # A bad symbol (an error) and an unknown symbol (a notice, no bars) give one line.
    reader.error = InvalidRequestError("bad symbol")
    assert read_page(src, "Market data", DAY, symbol="B@D") == Message(("unknown symbol: B@D",))
    reader.error = None
    notice = MarketdataNotice(
        MarketdataNoticeCode.UNKNOWN_SYMBOL, "unknown symbol(s): ZZZZ", ("ZZZZ",)
    )
    reader_unknown = FakeReader((), calls, (notice,))
    src = _sources(tmp_path, FakeIntel(calls), reader_unknown)
    assert read_page(src, "Market data", DAY, symbol="ZZZZ") == Message(("unknown symbol: ZZZZ",))


_FULL = pytest.param
_SPY_FIRST = (
    date(2026, 1, 27),
    Decimal("601.10"),
    Decimal("602.30"),
    Decimal("600.40"),
    Decimal("601.30"),
    1_000_000,
)


@pytest.mark.tc("TC-180")
@pytest.mark.unit
@pytest.mark.parametrize("page", [*BUILT_PAGES, *PAGE_TASK])
def test_page_tables_hold_the_read_values(tmp_path: Path, page: str) -> None:
    _need_built(page)
    # Given the "full day" results
    src, _, _, _ = _full_day(tmp_path)
    days = _weekdays(date(2026, 1, 27), DAY)
    # When the page model is built
    model = _model(src, page)
    # Then each built page has its rows, literal first-row values and chart series
    if page == "Market data":
        table = _table(model, "Daily bars of SPY")
        assert len(table.rows) == len(days)
        assert table.rows[0] == _SPY_FIRST
        assert table.rows[-1][0] == DAY
        closes = model.charts[0].series["close"]
        assert closes == tuple((b.session_date, b.close) for b in _bars(days))
        assert closes[0] == (date(2026, 1, 27), Decimal("601.30"))
    elif page == "Regime":
        table = _table(model, "Regime")
        assert len(table.rows) == 1
        row = dict(zip(table.columns, table.rows[0], strict=True))
        assert row["data date"] == DAY
        assert row["trend"] == "uptrend"
        assert row["volatility"] == "normal"
        assert row["trend pending"] == "downtrend"
        assert row["trend pending count"] == 2
        assert row["vol pending"] is None
        assert row["stale"] is False
        assert row["regime start"] == date(2026, 2, 20)
        assert row["close"] == 612.35  # 612.345 rounds half up, not by float error
        assert row["sma50"] == 609.5
        assert row["sma200"] == 590.13
        assert row["slope200"] == 0.25
        assert row["rv20"] == 14.9
        assert row["rv_pct"] == 45.3
        assert row["vix"] == 18.45
        assert row["vix_pct"] == 62.6
        changes = _table(model, "Regime changes")
        assert changes.rows == (
            (
                date(2026, 2, 20),
                "sideways",
                "normal",
                "uptrend",
                "normal",
                "close_above_sma200 passed",
            ),
        )
        series = model.charts[0].series
        assert series["close"] == tuple((b.session_date, b.close) for b in _bars(days))
        assert series["sma50"][-1] == (DAY, 609.5)
        assert series["sma50"][0] == (days[-5], 605.5)
        assert len(series["sma200"]) == 4  # the first day has no 200 average
        assert series["sma200"][0] == (days[-4], 590.13)
        assert series["trend"][-1] == (DAY, "uptrend")
        assert len(series["trend"]) == 5
    elif page == "Breadth":
        table = _table(model, "Breadth")
        assert len(table.rows) == 2
        row = dict(zip(table.columns, table.rows[0], strict=True))
        assert row["index"] == "SP500"
        assert row["members"] == 503
        assert row["covered"] == 500
        assert row["coverage"] == 94.6
        assert row["advancing"] == 300
        assert row["declining"] == 180
        assert row["net"] == 120
        assert row["pct above 20"] == 55.6
        assert row["pct above 50"] == 61.3
        assert row["pct above 200"] == 70.0
        assert row["new highs"] == 25
        assert row["new lows"] == 6
        assert row["left out 20"] == 1
        assert row["incomplete"] is False
        assert dict(zip(table.columns, table.rows[1], strict=True))["index"] == "NDX"
        series = model.charts[0].series
        assert series["SP500"][-1] == (DAY, 4280)
        assert series["SP500"][0] == (days[-5], 4000)
        assert series["NDX"][-1] == (DAY, 940)
    elif page == "Rotation":
        table = _table(model, "Sector rotation")
        assert table.rows == (("XLE", 1, None, 1.0, 0.46, "leading", ""),)
        assert model.notices == ("STALE_DATA: no bar for the last closed session 2026-03-10: XLE",)
        assert model.charts[0].series == {"XLE": ((1.0, 0.46),)}  # score and momentum
    elif page == "Macro":
        items = _table(model, "Macro items")
        assert items.rows == (
            ("t10y2y", Decimal("-0.1500"), DAY, DAY, Decimal("-0.0200"), True, 12, 12),
        )
        events = _table(model, "Next events")
        # The events of 30 days from the date, by date (rule 9): the one of 2026-04-20 is out.
        assert [r[0] for r in events.rows] == [date(2026, 3, 12), date(2026, 3, 18)]
        assert src.intel.asked_events == [(DAY, date(2026, 4, 9), NOW)]  # type: ignore[attr-defined]
    elif page == "Cross-asset and posture":
        assets, votes = (_table(model, "Assets"), _table(model, "Votes"))
        assert assets.columns[-2:] == ("change 21", "change 63")
        assert assets.rows == (("gold", "GLD", Decimal("190.10"), DAY, "uptrend", 0.5, 1.3),)
        assert [r[2] for r in votes.rows] == [1, "no_vote"]
        assert dict(model.header)["posture"] == "neutral (total 1)"
    elif page == "Sentiment":
        row = dict(
            zip(_table(model, "Sentiment").columns, _table(model, "Sentiment").rows[0], strict=True)
        )
        assert row["term state"] == "contango"
        assert row["ratio 30d/3m"] == 0.89
        assert row["vix pct"] == 41.3
        assert row["put/call pct"] == 55.6
        assert row["flags"] == "high_pc"
        assert [x for x, _ in model.charts[0].series["vix"]] == ["9d", "30d", "3m"]
    elif page == "Brief":
        table = _table(model, "Brief versions")
        assert len(table.rows) == 2
        assert table.rows[0] == (
            date(2026, 3, 11),
            1,
            DAY,
            datetime(2026, 3, 11, 13, 0, tzinfo=UTC),
            False,
            False,
            False,
        )
        assert table.rows[1][1] == 2
        assert table.rows[1][-1] is True  # the latest version is the one shown
        assert model.messages == ("Brief text.",)
        assert model.charts == ()
    elif page == "Runs":
        table = _table(model, "Runs")
        assert len(table.rows) == 2
        assert table.rows[0] == (
            "01JRUN",
            "analysis",
            "schedule",
            "cfg1",
            DAY,
            datetime(2026, 3, 10, 22, 0, tzinfo=UTC),
            datetime(2026, 3, 10, 22, 5, tzinfo=UTC),
            "ok",
            '{"notices": 1, "skipped": 0, "written": 5}',
        )
        assert table.rows[1][0] == "01JOLD"
        assert table.rows[1][4] is None
        assert model.charts == ()


@pytest.mark.tc("TC-187")
@pytest.mark.unit
def test_tables_and_charts_show_at_most_252_sessions(tmp_path: Path) -> None:
    # Given a spec 001 store with SPY bars for 260 weekday sessions up to 2026-03-10
    days: list[date] = []
    day = DAY
    while len(days) < 260:
        if day.weekday() < 5:
            days.append(day)
        day -= timedelta(days=1)
    days.reverse()
    calls: list[str] = []
    src = _sources(tmp_path, FakeIntel(calls), FakeReader(_bars(days), calls))
    # When the page model of "Market data" is built
    model = _model(src, "Market data")
    # Then the table and the chart hold 252 rows, from the 252nd session back to the date
    table = _table(model, "Daily bars of SPY")
    assert len(table.rows) == 252
    assert len(model.charts[0].series["close"]) == 252
    assert table.rows[0][0] == date(2025, 3, 24)
    assert table.rows[-1][0] == DAY
    assert model.charts[0].series["close"][0][0] == date(2025, 3, 24)
    assert dict(model.header)["from"] == "2025-03-24"
