"""Backfill runs (tasks T036; features/backfill.feature)."""

from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
import respx

from strikelens.calendar.xnys import XnysCalendar
from strikelens.config.marketdata import MarketDataConfig, config_version
from strikelens.marketdata.adjustment import AdjAction, PriceBar, adjust
from strikelens.marketdata.domain import Adjustment, MembershipData, RawAction, RawBar
from strikelens.marketdata.ingest.backfill import run_backfill
from strikelens.marketdata.ingest.intraday import run_intraday_refresh
from strikelens.marketdata.ingest.membership import load_change_list, load_snapshot
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.fakes import (
    FakeCalendar,
    FakeClock,
    FakeCorporateActionSource,
    FakeDailyBarSource,
    FakeIntradayBarSource,
)
from tests.ingest_support import OLD, bar, bars_for, make_ctx
from tests.vendor import ALPACA_DATA, TIINGO, alpaca, tiingo

D = date.fromisoformat
DEC_15 = datetime(2026, 12, 15, 23, 0, tzinfo=UTC)


def sessions(cal: FakeCalendar | XnysCalendar, start: date, end: date) -> list[date]:
    return [s.day for s in cal.sessions(start, end)]


def bar_rows(store: Store) -> list[tuple[object, ...]]:
    return store.query(
        "SELECT sid, session_date, open, high, low, close, volume, source FROM daily_bar "
        "ORDER BY sid, session_date"
    )


@pytest.mark.tc("TC-062")
def test_spin_off_with_no_factor_is_flagged(store: Store, config: MarketDataConfig) -> None:
    clock = FakeClock(DEC_15)
    cal = FakeCalendar.regular(D("2024-06-03"), D("2026-12-31"))
    days = sessions(cal, D("2024-06-03"), D("2026-12-15"))
    primary = FakeDailyBarSource("fake", bars_for("CCC", days), clock=clock, calendar=cal)
    spin = RawAction("CCC", "spin_off", D("2024-07-01"), "fake", OLD)
    actions = FakeCorporateActionSource("fake", [spin], clock=clock)
    ctx = make_ctx(store, config, clock, cal, primary, actions=actions)
    report = run_backfill(ctx, symbols=["CCC"], start=D("2024-06-03"))
    assert report.result == "succeeded"
    rows = store.query("SELECT action_type, ex_date, needs_review FROM corporate_action")
    assert rows == [("spin_off", D("2024-07-01"), True)]
    items = ctx.repo.open_items()
    assert [(i["target"], i["severity"], i["reason"], i["found_at"]) for i in items] == [
        ("corporate_action", "warning", "corporate action needs review", DEC_15)
    ]


@pytest.mark.tc("TC-063")
def test_stopped_backfill_resumes_without_duplicates(
    store: Store, config: MarketDataConfig, tmp_path: Path
) -> None:
    clock = FakeClock(DEC_15)
    cal = FakeCalendar.regular(D("2026-11-02"), D("2026-12-31"))
    days = sessions(cal, D("2026-11-02"), D("2026-12-15"))
    tickers = ["AAA", "BBB", "CCC", "DDD"]
    data = [b for t in tickers for b in bars_for(t, days)]

    def ctx_for(s: Store, fail: Sequence[str]) -> tuple[object, FakeDailyBarSource]:
        src = FakeDailyBarSource("fake", data, clock=clock, calendar=cal, fail_tickers=fail)
        return make_ctx(s, config, clock, cal, src), src

    ctx, _ = ctx_for(store, ["CCC"])
    first = run_backfill(ctx, symbols=tickers, start=D("2026-11-02"), batch_size=1)  # type: ignore[arg-type]
    assert first.result == "failed"
    run = Repository(store).get_run(str(first.run_id))
    assert run is not None and run.checkpoint is not None
    assert run.checkpoint["next_batch"] == 2  # batches 1 and 2 are done

    ctx, _ = ctx_for(store, [])
    resumed = run_backfill(ctx, resume=True)  # type: ignore[arg-type]
    assert resumed.batches_fetched == [3, 4]
    assert resumed.result == "succeeded"

    with Store.open(tmp_path / "clean.duckdb", writer=True, clock=clock) as clean:
        ctx, _ = ctx_for(clean, [])
        run_backfill(ctx, symbols=tickers, start=D("2026-11-02"), batch_size=1)  # type: ignore[arg-type]
        assert bar_rows(clean) == bar_rows(store)
    keys = [(r[0], r[1]) for r in bar_rows(store)]
    assert len(keys) == len(set(keys)) == 4 * len(days)


@pytest.mark.tc("support")
def test_resume_with_nothing_to_resume(store: Store, config: MarketDataConfig) -> None:
    clock = FakeClock(DEC_15)
    cal = FakeCalendar.regular(D("2026-12-01"), D("2026-12-31"))
    ctx = make_ctx(
        store, config, clock, cal, FakeDailyBarSource("fake", [], clock=clock, calendar=cal)
    )
    assert run_backfill(ctx, resume=True).result == "nothing_to_resume"


def _alpaca_bars(request: httpx.Request, days: list[date]) -> httpx.Response:
    symbols = parse_qs(request.url.query.decode())["symbols"][0].split(",")
    if "CCC" in symbols:
        return httpx.Response(503)
    rows = {
        s: [
            {
                # midnight ET in UTC: 05:00Z before the DST change on 2026-03-08
                "t": f"{d.isoformat()}T0{5 if d < D('2026-03-08') else 4}:00:00Z",
                "o": 10.0,
                "h": 10.5,
                "l": 9.5,
                "c": 10.25,
                "v": 1000,
            }
            for d in days
        ]
        for s in symbols
    }
    return httpx.Response(200, text=json.dumps({"bars": rows, "next_page_token": None}))


@pytest.mark.tc("TC-064")
def test_primary_failure_for_one_symbol_uses_fallback(
    store: Store, config: MarketDataConfig, http: respx.MockRouter
) -> None:
    clock = FakeClock(datetime(2026, 3, 13, 22, 0, tzinfo=UTC))
    cal = XnysCalendar()
    days = sessions(cal, D("2026-03-02"), D("2026-03-13"))
    assert len(days) == 10
    http.get(f"{ALPACA_DATA}/v2/stocks/bars").mock(side_effect=lambda r: _alpaca_bars(r, days))
    tiingo_rows = [
        {
            "date": f"{d.isoformat()}T00:00:00.000Z",
            "open": 5.0,
            "high": 5.5,
            "low": 4.5,
            "close": 5.25,
            "volume": 700,
        }
        for d in days
    ]
    http.get(f"{TIINGO}/tiingo/daily/ccc/prices").mock(
        return_value=httpx.Response(200, text=json.dumps(tiingo_rows))
    )
    ctx = make_ctx(store, config, clock, cal, alpaca(clock, cal), fallback=tiingo(clock, cal))
    report = run_backfill(ctx, symbols=["AAA", "BBB", "CCC"], start=D("2026-03-02"))
    by_ticker = {
        t: store.query(
            "SELECT b.source FROM daily_bar b JOIN ticker_history h USING (sid) WHERE h.ticker = ?",
            [t],
        )
        for t in ("AAA", "BBB", "CCC")
    }
    assert by_ticker["CCC"] == [("tiingo",)] * 10
    assert by_ticker["AAA"] == by_ticker["BBB"] == [("alpaca",)] * 10
    assert report.counts["fallback_used"] == 10


class SlowSource(FakeDailyBarSource):
    """Moves the clock 5 minutes on each fetch, so the run has a known end time."""

    def daily_bars(self, tickers: Sequence[str], start: date, end: date) -> Iterator[RawBar]:
        self._clock.advance(timedelta(minutes=5))
        yield from super().daily_bars(tickers, start, end)


@pytest.mark.tc("TC-066")
def test_run_record(store: Store, config: MarketDataConfig) -> None:
    clock = FakeClock(DEC_15)
    cal = FakeCalendar.regular(D("2026-12-01"), D("2026-12-31"))
    days = sessions(cal, D("2026-12-02"), D("2026-12-15"))
    assert len(days) == 10
    data = bars_for("AAA", days) + bars_for("BBB", days[:-1])
    data.append(bar("BBB", days[-1], "10.0000", high="9.0000", low="11.0000"))
    ctx = make_ctx(store, config, clock, cal, SlowSource("fake", data, clock=clock, calendar=cal))
    report = run_backfill(ctx, symbols=["AAA", "BBB"], start=D("2026-12-02"))
    runs = ctx.repo.runs()
    assert len(runs) == 1
    run = runs[0]
    assert len(run.run_id) == 26 and run.run_id == report.run_id
    assert run.run_type == "backfill"
    assert run.config_version == config_version(config)
    assert run.started_at == DEC_15
    assert run.ended_at == DEC_15 + timedelta(minutes=5)
    assert run.data_date == D("2026-12-15")
    assert run.result == "partial"
    assert (run.counts["added"], run.counts["quarantined"]) == (19, 1)


@pytest.mark.tc("TC-068")
def test_each_symbol_session_is_accounted_for(store: Store, config: MarketDataConfig) -> None:
    clock = FakeClock(DEC_15)
    cal = FakeCalendar.regular(D("2026-09-01"), D("2026-12-31"))
    days = sessions(cal, D("2026-09-01"), D("2026-12-15"))[-60:]
    tickers = ["AAA", "BBB", "CCC", "DDD"]
    data = [b for t in tickers for b in bars_for(t, days)]
    data = [
        b for b in data if (b.ticker, b.session_date) not in {("AAA", days[5]), ("CCC", days[30])}
    ]
    bad = days[10]
    data = [b for b in data if (b.ticker, b.session_date) != ("DDD", bad)]
    data.append(bar("DDD", bad, "10.0000", high="9.0000", low="11.0000"))
    ctx = make_ctx(
        store, config, clock, cal, FakeDailyBarSource("fake", data, clock=clock, calendar=cal)
    )
    run_backfill(ctx, symbols=tickers, start=days[0])
    readable = store.one("SELECT count(*) FROM daily_bar WHERE quality_status = 'clean'")
    items = ctx.repo.open_items()
    assert readable == (237,)
    assert sum(i["check_name"] == "gap" for i in items) == 2
    assert sum(i["severity"] == "quarantine" for i in items) == 1
    assert 237 + 2 + 1 == 4 * 60


@pytest.mark.tc("TC-174")
def test_ticker_change_delisting_and_merger(store: Store, config: MarketDataConfig) -> None:
    clock = FakeClock(datetime(2023, 10, 31, 22, tzinfo=UTC))
    cal = FakeCalendar.regular(D("2019-05-01"), D("2023-12-31"))
    start = D("2019-05-01")
    all_days = sessions(cal, start, D("2023-10-31"))
    data = (
        bars_for("OLDCO", all_days, "20.0000")
        + bars_for("GGG", [d for d in all_days if d <= D("2019-05-31")], "30.0000")
        + bars_for("MMM", [d for d in all_days if d <= D("2023-10-02")], "40.0000")
        + bars_for("NNN", all_days, "50.0000")
    )
    actions = [
        RawAction("OLDCO", "ticker_change", D("2022-06-09"), "fake", OLD, related_ticker="NEWCO"),
        RawAction("GGG", "delisting", D("2019-05-31"), "fake", OLD),
        RawAction("MMM", "merger", D("2023-10-02"), "fake", OLD, related_ticker="NNN"),
    ]
    ctx = make_ctx(
        store,
        config,
        clock,
        cal,
        FakeDailyBarSource("fake", data, clock=clock, calendar=cal),
        actions=FakeCorporateActionSource("fake", actions, clock=clock),
    )
    run_backfill(ctx, symbols=["OLDCO", "GGG", "MMM", "NNN"], start=start)
    repo = ctx.repo
    stored = store.query(
        "SELECT h.ticker, a.action_type, a.ex_date FROM corporate_action a "
        "JOIN ticker_history h ON h.sid = a.sid AND h.valid_from = "
        "(SELECT min(valid_from) FROM ticker_history WHERE sid = a.sid) ORDER BY a.ex_date"
    )
    assert stored == [
        ("GGG", "delisting", D("2019-05-31")),
        ("OLDCO", "ticker_change", D("2022-06-09")),
        ("MMM", "merger", D("2023-10-02")),
    ]
    old_sid = repo.resolve("OLDCO", D("2022-06-08"))
    assert old_sid is not None and repo.resolve("NEWCO", D("2022-06-09")) == old_sid
    assert repo.resolve("OLDCO", D("2022-06-09")) is None
    ggg = repo.get_security(repo.resolve_latest("GGG") or 0)
    assert ggg is not None and ggg.delisted_on == D("2019-05-31")
    nnn = repo.resolve_latest("NNN")
    nnn_closes = {r[0] for r in store.query("SELECT close FROM daily_bar WHERE sid = ?", [nnn])}
    assert nnn_closes == {Decimal("50.0000")}
    assert repo.open_items() == []  # no false gaps after the delisting and the merger
    for sid in {r[0] for r in store.query("SELECT sid FROM daily_bar")}:
        raw = [
            PriceBar(r[0], r[1], r[2], r[3], r[4], r[5])
            for r in store.query(
                "SELECT session_date, open, high, low, close, volume FROM daily_bar WHERE sid = ?",
                [sid],
            )
        ]
        acts = [
            AdjAction(r[0], r[1])
            for r in store.query(
                "SELECT action_type, ex_date FROM corporate_action WHERE sid = ?", [sid]
            )
        ]
        adjusted = adjust(raw, acts, Adjustment.SPLITS_AND_DIVIDENDS)
        assert [b.close for b in adjusted] == [b.close for b in raw]


REFERENCE = Path(__file__).parents[1] / "fixtures" / "tiingo" / "reference"


@pytest.mark.tc("TC-069")
def test_adjusted_closes_match_reference(http: respx.MockRouter) -> None:
    """Each file is one recorded Tiingo daily response (raw prices, divCash, splitFactor and
    the vendor adjClose). Task T008 (owner) records 50 symbols once."""
    files = sorted(REFERENCE.glob("*.json"))
    if len(files) < 50:
        pytest.skip(f"needs 50 recorded Tiingo responses in {REFERENCE} (task T008)")
    clock = FakeClock(datetime(2026, 12, 15, 23, tzinfo=UTC))
    cal = XnysCalendar()
    source = tiingo(clock, cal)
    for path in files:
        ticker = path.stem.upper()
        text = path.read_text(encoding="utf-8")
        rows = json.loads(text, parse_float=Decimal)
        http.get(f"{TIINGO}/tiingo/daily/{ticker.lower()}/prices").mock(
            return_value=httpx.Response(200, text=text)
        )
        first = D(rows[0]["date"][:10])
        last = D(rows[-1]["date"][:10])
        raw = list(source.daily_bars([ticker], first, last))
        actions = [
            AdjAction(a.action_type, a.ex_date, a.split_from, a.split_to, a.cash_amount)
            for a in source.actions([ticker], first, last)
        ]
        bars = [
            PriceBar(b.session_date, b.open, b.high, b.low, b.close, b.volume)
            for b in raw
            if b.session_date
        ]  # type: ignore[arg-type]
        adjusted = {b.day: b.close for b in adjust(bars, actions, Adjustment.SPLITS_AND_DIVIDENDS)}
        reference = {D(r["date"][:10]): Decimal(str(r["adjClose"])) for r in rows}
        for day, close in adjusted.items():
            assert abs(close - reference[day]) <= reference[day] * Decimal("0.0001"), (ticker, day)


@pytest.mark.tc("TC-065")
def test_each_record_has_source_and_utc_retrieval_time(
    store: Store, config: MarketDataConfig
) -> None:
    clock = FakeClock(DEC_15)
    cal = FakeCalendar.regular(D("2026-11-02"), D("2026-12-31"))
    days = sessions(cal, D("2026-11-02"), D("2026-12-15"))
    primary = FakeDailyBarSource("fake", bars_for("AAA", days), clock=clock, calendar=cal)
    dividend = RawAction(
        "AAA", "cash_dividend", D("2026-11-16"), "actions", OLD, cash_amount=Decimal("0.2500")
    )
    actions = FakeCorporateActionSource("actions", [dividend], clock=clock)
    ctx = make_ctx(store, config, clock, cal, primary, actions=actions)
    assert run_backfill(ctx, symbols=["AAA"], start=D("2026-11-02")).result == "succeeded"
    # an intraday refresh: one 5-minute bar on the open of the last session
    start = datetime(2026, 12, 15, 14, 30, tzinfo=UTC)
    p = Decimal("10.0000")
    intraday = [RawBar("AAA", None, start, p, p, p, p, 400, "alpaca", OLD)]
    run_intraday_refresh(
        ctx.repo,
        FakeIntradayBarSource("alpaca", intraday, clock=clock),
        XnysCalendar(),
        clock.now(),
        watchlist=["AAA"],
        intraday_days=10,
        recheck_sessions=5,
        config_version="v",
    )
    # a change list and a snapshot
    changes = MembershipData(
        "SP500",
        "change_list",
        "fixture",
        "v1",
        DEC_15,
        current=("AAA",),
    )
    load_change_list(ctx.repo, changes, cal, history_from=D("2026-11-02"), limits=None)
    snap = MembershipData(
        "R1000",
        "snapshot",
        "etf-holdings",
        "2026-12-15",
        DEC_15,
        current=("AAA",),
        snapshot_date=D("2026-12-15"),
    )
    load_snapshot(ctx.repo, snap, run_id=None)
    # Each write path keeps the source that delivered the record and the fetch time (the
    # fake sources stamp the clock time, DEC_15). Distinct source names catch a mix-up.
    expected = {
        "security": {("fake", DEC_15)},
        "ticker_history": {("fake", DEC_15)},
        "daily_bar": {("fake", DEC_15)},
        "intraday_bar": {("alpaca", DEC_15)},
        "corporate_action": {("actions", DEC_15)},
        "index_membership": {("fixture@v1", DEC_15), ("etf-holdings@2026-12-15", DEC_15)},
        "membership_snapshot": {("etf-holdings", DEC_15)},
    }
    for table, pairs in expected.items():
        rows = store.query(f"SELECT source, retrieved_at FROM {table}")
        assert rows, f"{table} has no rows"
        assert {(s, r) for s, r in rows} == pairs, table
        assert all(r.utcoffset() == timedelta(0) for _, r in rows), table
