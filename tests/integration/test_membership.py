"""Membership with the store (tasks T079; features/membership.feature, universe.feature)."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

import pytest

from strikelens.calendar.xnys import XnysCalendar
from strikelens.config.marketdata import MarketDataConfig, MembershipSourceConfig, UniverseConfig
from strikelens.marketdata.adapters.factory import make_membership_sources
from strikelens.marketdata.adapters.membership_etf_holdings import parse_holdings
from strikelens.marketdata.api import MarketDataReader
from strikelens.marketdata.domain import MembershipData, RawAction, TickerPeriod
from strikelens.marketdata.ingest.backfill import run_backfill
from strikelens.marketdata.ingest.membership import load_snapshot, run_membership_refresh
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.fakes import FakeCalendar, FakeClock, FakeCorporateActionSource, FakeDailyBarSource
from tests.ingest_support import OLD, bar, make_ctx

D = date.fromisoformat
FIXTURES = Path(__file__).parents[1] / "fixtures" / "membership"
CAL = FakeCalendar.regular(D("2016-12-01"), D("2026-12-31"))


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def security(repo: Repository, ticker: str, valid_from: str = "2016-12-15") -> int:
    return repo.ensure_security(
        ticker,
        security_type="stock",
        name=ticker,
        source="test",
        retrieved_at=OLD,
        valid_from=D(valid_from),
    )


def daily(repo: Repository, sid: int, days: list[date]) -> None:
    for d in days:
        p = bar("X", d)
        repo.upsert_daily_bar(
            sid,
            d,
            (p.open, p.high, p.low, p.close),
            p.volume,
            source="test",
            retrieved_at=OLD,
            run_id=None,
        )


@pytest.mark.tc("TC-024")
def test_ticker_change_keeps_one_history(store: Store, clock: FakeClock) -> None:
    clock.set(utc("2022-06-13T22:00:00Z"))
    repo = Repository(store)
    sid = security(repo, "OLDCO", "2022-06-01")
    repo.close_ticker_period(sid, D("2022-06-09"))
    repo.add_ticker_period(
        TickerPeriod("NEWCO", sid, D("2022-06-09")), source="test", retrieved_at=OLD
    )
    daily(repo, sid, [s.day for s in CAL.sessions(D("2022-06-06"), D("2022-06-13"))])
    result = MarketDataReader(store, CAL, clock).get_daily_bars(
        ["NEWCO"], D("2022-06-06"), D("2022-06-13"), adjustment="raw"
    )
    assert len(result.bars) == 6
    assert {(b.sid, b.symbol) for b in result.bars} == {(sid, "NEWCO")}
    assert result.notices == ()


def snapshot(day: str, tickers: str) -> MembershipData:
    return MembershipData(
        "R1000",
        "snapshot",
        "etf-holdings",
        day,
        utc(f"{day}T23:00:00Z"),
        current=tuple(t.strip() for t in tickers.split(",")),
        snapshot_date=D(day),
    )


@pytest.mark.tc("TC-113")
def test_snapshots_grow_the_history(store: Store, clock: FakeClock) -> None:
    clock.set(utc("2026-12-23T00:00:00Z"))
    repo = Repository(store)
    sids = {t: security(repo, t) for t in ("AAA", "DDD", "EEE")}
    load_snapshot(repo, snapshot("2026-12-15", "AAA, DDD"), run_id=None)
    assert repo.coverage() == {"R1000": D("2026-12-15")}
    assert store.one("SELECT method FROM index_history_coverage") == ("snapshots",)
    load_snapshot(repo, snapshot("2026-12-22", "AAA, EEE"), run_id=None)
    rows = {sid: (s, e) for sid, s, e in repo.membership_rows("R1000")}
    assert rows[sids["DDD"]] == (D("2026-12-15"), D("2026-12-22"))
    assert rows[sids["EEE"]] == (D("2026-12-22"), None)
    assert rows[sids["AAA"]] == (D("2026-12-15"), None)
    assert store.query("SELECT count(*) FROM membership_snapshot") == [(2,)]


@pytest.mark.tc("TC-114")
def test_delisted_member_keeps_its_history(
    store: Store, config: MarketDataConfig, clock: FakeClock
) -> None:
    clock.set(utc("2026-03-10T22:00:00Z"))
    repo = Repository(store)
    days = [s.day for s in CAL.sessions(D("2019-05-01"), D("2019-05-31"))]
    source = FakeDailyBarSource("alpaca", [bar("GGG", d) for d in days], clock=clock, calendar=CAL)
    actions = FakeCorporateActionSource(
        "alpaca", [RawAction("GGG", "delisting", D("2019-05-31"), "alpaca", OLD)], clock=clock
    )
    run_backfill(
        make_ctx(store, config, clock, CAL, source, actions=actions),
        symbols=["GGG"],
        start=D("2019-05-01"),
    )
    sid = repo.resolve_latest("GGG")
    assert sid is not None
    repo.replace_membership(
        "SP500", [(sid, D("2016-12-15"), D("2019-05-20"))], source="test", retrieved_at=OLD
    )
    result = MarketDataReader(store, CAL, clock).get_daily_bars(
        ["GGG"], D("2019-05-01"), D("2019-06-30"), adjustment="raw"
    )
    assert result.bars[-1].session_date == D("2019-05-31")
    assert len(result.bars) == len(days)
    sec = repo.get_security(sid)
    assert sec is not None and (sec.delisted_on, sec.history_status) == (
        D("2019-05-31"),
        "complete",
    )
    assert result.notices == ()


def _hhh(store: Store, config: MarketDataConfig, clock: FakeClock) -> int:
    """HHH left the SP500 on 2018-03-19, was delisted, and no source has its bars."""
    clock.set(utc("2026-03-10T22:00:00Z"))
    repo = Repository(store)
    source = FakeDailyBarSource("alpaca", [], clock=clock, calendar=CAL)
    actions = FakeCorporateActionSource(
        "alpaca", [RawAction("HHH", "delisting", D("2018-03-19"), "alpaca", OLD)], clock=clock
    )
    run_backfill(
        make_ctx(store, config, clock, CAL, source, actions=actions),
        symbols=["HHH"],
        start=D("2017-01-03"),
    )
    sid = repo.resolve_latest("HHH")
    assert sid is not None
    repo.replace_membership(
        "SP500", [(sid, D("2016-12-15"), D("2018-03-19"))], source="test", retrieved_at=OLD
    )
    return sid


@pytest.mark.tc("TC-115")
def test_bar_read_of_symbol_with_no_history(
    store: Store, config: MarketDataConfig, clock: FakeClock
) -> None:
    sid = _hhh(store, config, clock)
    result = MarketDataReader(store, CAL, clock).get_daily_bars(
        ["HHH"], D("2018-01-02"), D("2018-03-16"), adjustment="raw"
    )
    assert result.bars == ()
    assert [(n.code, n.symbols) for n in result.notices] == [("HISTORY_NOT_AVAILABLE", ("HHH",))]
    sec = Repository(store).get_security(sid)
    assert sec is not None and sec.history_status == "not_available"


@pytest.mark.tc("TC-196")
def test_member_read_names_member_with_no_history(
    store: Store, config: MarketDataConfig, clock: FakeClock
) -> None:
    _hhh(store, config, clock)
    Repository(store).set_coverage("SP500", D("2016-12-15"), "change_list")
    result = MarketDataReader(store, CAL, clock).get_index_members("SP500", D("2018-03-01"))
    assert "HHH" in result.symbols
    assert [(n.code, n.symbols) for n in result.notices] == [("HISTORY_NOT_AVAILABLE", ("HHH",))]


@pytest.mark.tc("TC-116")
def test_etfs_and_members_in_a_point_in_time_universe(store: Store, clock: FakeClock) -> None:
    repo = Repository(store)
    rows = [(security(repo, t), D("2016-12-15"), None) for t in ("AAA", "BBB")]
    repo.replace_membership("SP500", rows, source="test", retrieved_at=OLD)
    repo.set_coverage("SP500", D("2016-12-15"), "change_list")
    universe = UniverseConfig(indexes=("SP500",), etfs=("SPY",), watchlist=())
    result = MarketDataReader(store, CAL, clock, universe=universe).get_universe(
        "default", D("2020-09-18")
    )
    assert result.symbols == ("AAA", "BBB", "SPY")
    assert result.notices == ()


@pytest.mark.tc("TC-118")
def test_members_around_each_fixture_change(
    store: Store, config: MarketDataConfig, clock: FakeClock
) -> None:
    clock.set(utc("2026-03-10T22:00:00Z"))
    cal = XnysCalendar()
    config = config.model_copy(
        update={
            "membership": {
                "SP500": MembershipSourceConfig(
                    method="change_list",
                    source=str(FIXTURES / "sp500_changes.json"),
                    parser="sp500_changes",
                ),
                "NDX": MembershipSourceConfig(
                    method="change_list",
                    source=str(FIXTURES / "ndx_changes.json"),
                    parser="ndx_changes",
                ),
            }
        }
    )
    repo = Repository(store)
    report = run_membership_refresh(
        repo, config, "v", cal, clock, make_membership_sources(config, clock)
    )
    assert report.result == "succeeded", report.error
    reader = MarketDataReader(store, cal, clock)
    checks = json.loads((FIXTURES / "expected_members.json").read_text())["checks"]
    wrong = []
    for c in checks:
        got = set(reader.get_index_members(c["index"], D(c["date"])).symbols)
        if not (set(c["in"]) <= got and not set(c["out"]) & got and len(got) == c["count"]):
            wrong.append(c)
    assert (len(checks), wrong) == (40, [])


@pytest.mark.tc("support")
def test_holdings_parser_reads_equity_rows() -> None:
    data = parse_holdings(
        (FIXTURES / "r1000_holdings.csv").read_text(), "R1000", source="f", retrieved_at=OLD
    )
    assert (data.snapshot_date, data.current) == (D("2026-12-15"), ("AAA", "DDD"))
