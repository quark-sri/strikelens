"""Refresh runs (tasks T067; features/refresh.feature)."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from strikelens.config.marketdata import CrossCheckConfig, MarketDataConfig
from strikelens.marketdata.api import MarketDataReader
from strikelens.marketdata.domain import RawAction, RawBar
from strikelens.marketdata.ingest.backfill import IngestContext, run_backfill
from strikelens.marketdata.ingest.refresh import RefreshReport, run_refresh
from strikelens.marketdata.store.db import Store
from tests.fakes import FakeCalendar, FakeClock, FakeCorporateActionSource, FakeDailyBarSource
from tests.ingest_support import OLD, bar, make_ctx

D = date.fromisoformat
N = Decimal
CAL = FakeCalendar.regular(D("2026-02-16"), D("2026-03-20"))
START = D("2026-02-23")
TABLES = (
    "security",
    "ticker_history",
    "daily_bar",
    "bar_revision",
    "corporate_action",
    "quality_item",
)


def close_at(day: date) -> datetime:
    return CAL.open_close_utc(day)[1]


def days(start: str, end: str) -> list[date]:
    return [s.day for s in CAL.sessions(D(start), D(end))]


def series(ticker: str, start: str, end: str, close: str = "10.0000") -> list[RawBar]:
    return [bar(ticker, d, close) for d in days(start, end)]


class World:
    """A store seeded by a backfill, and sources that the test changes before the refresh."""

    def __init__(
        self, store: Store, config: MarketDataConfig, seed: list[RawBar], tickers: Sequence[str]
    ):
        self.store, self.config = store, config
        self.clock = FakeClock(
            close_at(max(b.session_date for b in seed if b.session_date)).replace(minute=30)
        )
        self.primary = FakeDailyBarSource("alpaca", seed, clock=self.clock, calendar=CAL)
        self.fallback = FakeDailyBarSource("tiingo", [], clock=self.clock, calendar=CAL)
        self.actions = FakeCorporateActionSource("alpaca", [], clock=self.clock)
        ctx = self.ctx()
        run_backfill(ctx, symbols=list(tickers), start=START)

    def ctx(self) -> IngestContext:
        ctx = make_ctx(
            self.store,
            self.config,
            self.clock,
            CAL,
            self.primary,
            fallback=self.fallback,
            actions=self.actions,
        )
        return ctx

    def refresh(self, at: str = "2026-03-10T22:00:00Z") -> RefreshReport:
        self.clock.set(datetime.fromisoformat(at.replace("Z", "+00:00")))
        return run_refresh(self.ctx())

    def rows(self, table: str) -> list[tuple[object, ...]]:
        return sorted(self.store.query(f"SELECT * FROM {table}"), key=repr)

    def close(self, ticker: str, day: str, adjustment: str = "raw") -> Decimal | None:
        reader = MarketDataReader(self.store, CAL, self.clock)
        result = reader.get_daily_bars([ticker], D(day), D(day), adjustment=adjustment)
        return result.bars[0].close if result.bars else None


@pytest.mark.tc("TC-092")
def test_second_refresh_changes_no_data(store: Store, config: MarketDataConfig) -> None:
    w = World(
        store,
        config,
        series("AAA", "2026-02-23", "2026-03-09") + series("BBB", "2026-02-23", "2026-03-09"),
        ["AAA", "BBB"],
    )
    w.primary.add(bar("AAA", D("2026-03-10")), bar("BBB", D("2026-03-10")))
    first = w.refresh()
    assert (first.result, first.counts["added"]) == ("succeeded", 2)
    copy = {t: w.rows(t) for t in TABLES}
    second = w.refresh("2026-03-10T23:00:00Z")
    assert second.result == "no_new_data"
    assert set(second.counts.values()) == {0}
    runs = [r for r in w.ctx().repo.runs("refresh")]
    assert [r.result for r in runs] == ["succeeded", "no_new_data"]
    assert {t: w.rows(t) for t in TABLES} == copy


@pytest.mark.tc("TC-095")
def test_vendor_correction_keeps_old_and_new(store: Store, config: MarketDataConfig) -> None:
    seed = series("AAA", "2026-02-23", "2026-03-06", "49.0000")
    seed = [b for b in seed if b.session_date not in (D("2026-02-27"), D("2026-03-06"))]
    seed += [bar("AAA", D("2026-02-27"), "48.0000"), bar("AAA", D("2026-03-06"), "50.0000")]
    w = World(store, config, seed, ["AAA"])
    w.primary = FakeDailyBarSource(
        "alpaca",
        [b for b in seed if b.session_date not in (D("2026-02-27"), D("2026-03-06"))]
        + [bar("AAA", D("2026-02-27"), "48.5000"), bar("AAA", D("2026-03-06"), "50.1000")]
        + series("AAA", "2026-03-09", "2026-03-10", "50.1000"),
        clock=w.clock,
        calendar=CAL,
    )
    report = w.refresh()
    assert w.close("AAA", "2026-03-06") == N("50.1000")
    revisions = w.store.query(
        "SELECT session_date, old_values, new_values, changed_at FROM bar_revision"
    )
    assert len(revisions) == 1
    day, old, new, changed_at = revisions[0]
    assert (day, json.loads(old)["close"], json.loads(new)["close"]) == (
        D("2026-03-06"),
        "50.0000",
        "50.1000",
    )
    assert changed_at == datetime(2026, 3, 10, 22, tzinfo=UTC)
    assert w.close("AAA", "2026-02-27") == N("48.0000")
    assert report.counts["changed"] == 1


@pytest.mark.tc("TC-096")
def test_new_split_changes_adjusted_history_only(store: Store, config: MarketDataConfig) -> None:
    w = World(store, config, series("BBB", "2026-02-23", "2026-03-06", "80.0000"), ["BBB"])
    w.primary.add(bar("BBB", D("2026-03-09"), "80.0000"), bar("BBB", D("2026-03-10"), "40.0000"))
    w.actions.add(
        RawAction("BBB", "split", D("2026-03-10"), "alpaca", OLD, split_from=1, split_to=2)
    )
    w.refresh()
    w.refresh("2026-03-10T23:00:00Z")
    assert w.close("BBB", "2026-03-06") == N("80.0000")
    assert w.close("BBB", "2026-03-06", "splits") == N("40.000000")
    assert w.store.query("SELECT count(*) FROM corporate_action") == [(1,)]


@pytest.mark.tc("TC-097")
def test_both_sources_fail_writes_no_bar_data(store: Store, config: MarketDataConfig) -> None:
    w = World(store, config, series("AAA", "2026-02-23", "2026-03-09"), ["AAA"])
    before = {t: w.rows(t) for t in TABLES}
    w.primary.fail = True
    w.fallback.fail = True
    report = w.refresh()
    assert {t: w.rows(t) for t in TABLES} == before
    run = w.ctx().repo.last_run("refresh")
    assert run is not None and run.result == "failed" and run.error
    assert report.result == "failed"


@pytest.mark.tc("TC-098")
def test_cross_check_stores_a_warning(store: Store, config: MarketDataConfig) -> None:
    quality = config.quality.model_copy(
        update={"cross_check": CrossCheckConfig(sample=("AAA",), tolerance_pct=0.5)}
    )
    config = config.model_copy(update={"quality": quality})
    w = World(store, config, series("AAA", "2026-02-23", "2026-03-09", "200.0000"), ["AAA"])
    w.primary.add(bar("AAA", D("2026-03-10"), "200.0000"))
    w.fallback.add(bar("AAA", D("2026-03-10"), "201.2000"))
    w.refresh()
    items = [i for i in w.ctx().repo.items(open_only=True) if i["check_name"] == "cross_check"]
    assert len(items) == 1
    assert (
        items[0]["severity"],
        items[0]["values"]["primary_close"],
        items[0]["values"]["fallback_close"],
    ) == (
        "warning",
        "200.0000",
        "201.2000",
    )
    assert w.close("AAA", "2026-03-10") == N("200.0000")


@pytest.mark.tc("TC-163")
def test_refresh_runs_the_checks(store: Store, config: MarketDataConfig) -> None:
    w = World(store, config, series("AAA", "2026-02-23", "2026-03-09"), ["AAA"])
    w.primary.add(bar("AAA", D("2026-03-10"), "0.0000"))
    report = w.refresh()
    items = w.ctx().repo.items(open_only=True)
    assert [i["check_name"] for i in items] == ["non_positive_price"]
    assert w.close("AAA", "2026-03-10") is None
    assert report.result == "partial"


@pytest.mark.tc("TC-181")
def test_fallback_fills_a_gap_and_closes_the_item(store: Store, config: MarketDataConfig) -> None:
    seed = [
        b for b in series("AAA", "2026-02-23", "2026-03-09") if b.session_date != D("2026-03-06")
    ]
    w = World(store, config, seed, ["AAA"])
    gaps = [i for i in w.ctx().repo.items(open_only=True) if i["check_name"] == "gap"]
    assert [g["target_key"] for g in gaps] == [{"session_date": "2026-03-06"}]
    w.primary.add(bar("AAA", D("2026-03-10")))
    w.fallback.add(bar("AAA", D("2026-03-06")))
    w.refresh()
    sid = w.ctx().repo.resolve("AAA", D("2026-03-06"))
    row = w.store.one(
        "SELECT source FROM daily_bar WHERE sid = ? AND session_date = ?", [sid, D("2026-03-06")]
    )
    assert row == ("tiingo",)
    item = w.ctx().repo.get_item(int(gaps[0]["item_id"]))
    assert item is not None and item["status"] == "closed"


@pytest.mark.tc("TC-183")
def test_both_sources_fail_for_one_symbol(store: Store, config: MarketDataConfig) -> None:
    w = World(
        store,
        config,
        series("AAA", "2026-02-23", "2026-03-09") + series("BBB", "2026-02-23", "2026-03-09"),
        ["AAA", "BBB"],
    )
    w.primary.add(bar("AAA", D("2026-03-10")))
    w.primary.fail_tickers = {"BBB"}
    w.fallback.fail_tickers = {"BBB"}
    report = w.refresh()
    repo = w.ctx().repo
    assert w.close("AAA", "2026-03-10") == N("10.0000")
    assert w.close("BBB", "2026-03-10") is None
    gaps = [
        (repo.ticker_of(int(i["sid"])), i["target_key"])
        for i in repo.items(open_only=True)
        if i["check_name"] == "gap"
    ]
    assert gaps == [("BBB", {"session_date": "2026-03-10"})]
    assert report.result == "partial"
