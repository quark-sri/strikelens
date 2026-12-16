"""The breadth part of the daily analysis job on a real intel store (tasks T030).

TC-023 (breadth.feature) and TC-101 (history.feature).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from itertools import accumulate
from pathlib import Path
from time import perf_counter
from typing import Any

import pytest

from strikelens.config.marketintel import MarketIntelConfig, RegimeConfig, config_version
from strikelens.marketintel.domain import NoticeCode
from strikelens.marketintel.jobs.analysis import WARM_UP_SESSIONS, AnalysisDeps, run_analysis
from strikelens.marketintel.ports import MarketReader
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import IntelStore
from strikelens.marketintel.store.repositories import SnapshotKey
from tests.fakes import FakeClock
from tests.marketintel.fakes import FakeMarketReader

pytestmark = pytest.mark.integration

DAY_09 = date(2026, 3, 9)
CLOSE_09 = datetime(2026, 3, 9, 21, 30, tzinfo=UTC)


def _deps(reader: FakeMarketReader, path: Path, clock: FakeClock) -> AnalysisDeps:
    config = MarketIntelConfig(breadth_indexes=("SP500",), regime=RegimeConfig(use_vix=False))

    @contextmanager
    def reader_factory() -> Iterator[MarketReader]:
        yield reader

    @contextmanager
    def open_store() -> Iterator[IntelStore]:
        store = IntelStore.open(path, writer=True, clock=clock)
        try:
            yield store
        finally:
            store.close()

    return AnalysisDeps(
        config=config,
        config_version=config_version(config),
        reader_factory=reader_factory,
        open_store=open_store,
        clock=clock,
    )


def _read[T](path: Path, clock: FakeClock, fn: Callable[[IntelStore], T]) -> T:
    store = IntelStore.open(path, writer=True, clock=clock)
    try:
        return fn(store)
    finally:
        store.close()


def _session_days(reader: FakeMarketReader, end: date, count: int) -> list[date]:
    days = [s.day for s in reader.sessions(date(2024, 1, 1), end)][-count:]
    assert len(days) == count
    return days


def _add_benchmark(reader: FakeMarketReader, days: list[date]) -> None:
    for i, day in enumerate(days):
        reader.add_bar("SPY", day, Decimal("100") + Decimal("0.5") * i)


MEMBERS = 7


def _step(member: int, session: int) -> int:
    """The close change of a member on session ``session`` (1 to 11): -1, 0, 1 or 2."""
    return ((session * 3 + member * member + session // 4) % 4) - 1


@pytest.mark.tc("TC-023")
def test_a_missing_date_is_filled_before_the_advance_decline_line_is_summed(
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    intel_store_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Bar index 251 is the last warm-up bar, so session k is bar index 251 + k.
    days = _session_days(fake_reader, DAY_09, WARM_UP_SESSIONS + 11)
    sessions = days[WARM_UP_SESSIONS - 1 :]  # sessions[0] = last warm-up day, sessions[k] = k
    _add_benchmark(fake_reader, days)
    closes = [[1000] for _ in range(MEMBERS)]
    for member in range(MEMBERS):
        symbol = f"M{member}"
        fake_reader.add_member("SP500", symbol, date(2024, 1, 2))
        fake_reader.add_bar(symbol, sessions[0], Decimal(1000))
        for session in range(1, 12):
            closes[member].append(closes[member][-1] + _step(member, session))
            fake_reader.add_bar(symbol, sessions[session], Decimal(closes[member][-1]))
    # Net counts from the designed closes: advancing minus declining on each session.
    nets = [
        sum(
            (c[s] > c[s - 1]) - (c[s] < c[s - 1])  # bool arithmetic: +1, -1 or 0
            for c in closes
        )
        for s in range(1, 12)
    ]
    assert len(set(nets)) > 1  # the premise: the counts vary
    assert nets[5] != 0  # a hole at session 6 changes the sum
    assert sum(nets) == 25  # the hand value of the sum of sessions 1 to 11
    assert sum(nets) - nets[5] != 25

    deps = _deps(fake_reader, intel_store_path, clock)
    clock.set(fake_reader.session_open_close(sessions[5])[1])
    run_analysis(deps, sessions[5])  # sessions 1 to 5
    hole = sessions[6]
    real = repo.snapshot_dates
    with monkeypatch.context() as patch:
        # A real hole: the job believes that session 6 has a snapshot, so it writes 7 to 10 and
        # their A-D lines miss the net of session 6.
        patch.setattr(repo, "snapshot_dates", lambda store, version: real(store, version) | {hole})
        clock.set(fake_reader.session_open_close(sessions[10])[1])
        run_analysis(deps, sessions[10])

    def latest(day: date) -> Callable[[IntelStore], dict[str, Any]]:
        def read(store: IntelStore) -> dict[str, Any]:
            snap = repo.latest_snapshot(store, day, deps.config_version)
            assert snap is not None, day
            key = SnapshotKey(day, deps.config_version, int(snap["revision"]))
            rows = repo.read_results(store, "breadth", key)
            assert len(rows) == 1, day
            return {**rows[0], "revision": key.revision}

        return read

    stale = _read(intel_store_path, clock, latest(sessions[7]))
    assert stale["ad_line"] == sum(nets[:7]) - nets[5]  # the premise: the line is wrong now
    clock.set(fake_reader.session_open_close(sessions[11])[1])

    run_analysis(deps, sessions[11])  # fills session 6, then corrects 7 to 10, then writes 11

    rows = [_read(intel_store_path, clock, latest(day)) for day in sessions[1:]]
    assert [r["net_advances"] for r in rows] == nets
    assert rows[5]["data_date"] == hole  # session 6 has a breadth result again
    running = list(accumulate(nets))
    assert [r["ad_line"] for r in rows] == running  # lines of 1 to 11, 7 to 11 included
    assert running[10] == 25
    assert [r["revision"] for r in rows[:5]] == [1] * 5  # sessions 1 to 5 did not change
    assert [r["revision"] for r in rows[6:10]] == [2] * 4  # 7 to 10 got a corrected revision


@pytest.mark.tc("TC-101")
def test_late_member_bars_add_a_revision_and_keep_the_first_one(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    members, late = 600, 10
    clock.set(CLOSE_09)
    days = _session_days(fake_reader, DAY_09, WARM_UP_SESSIONS + 1)  # DAY_09 is session 1
    _add_benchmark(fake_reader, days)
    prev = days[-2]
    for i in range(members):
        symbol = f"M{i:03d}"
        fake_reader.add_member("SP500", symbol, date(2024, 1, 2))
        fake_reader.add_bar(symbol, prev, Decimal("50"))
        if i >= late:  # the last 590 members have the bar of the data date
            fake_reader.add_bar(symbol, DAY_09, Decimal("51"))
    deps = _deps(fake_reader, intel_store_path, clock)
    run_analysis(deps, DAY_09)

    def breadth(revision: int) -> Callable[[IntelStore], list[dict[str, Any]]]:
        key = SnapshotKey(DAY_09, deps.config_version, revision)
        return lambda s: repo.read_results(s, "breadth", key)

    first = _read(intel_store_path, clock, breadth(1))
    assert len(first) == 1
    assert first[0]["members"] == members
    assert first[0]["covered"] == members - late  # 590 of 600
    assert first[0]["coverage"] < 1.0

    clock.advance(timedelta(hours=1))  # the 10 late bars arrive
    for i in range(late):
        fake_reader.add_bar(f"M{i:03d}", DAY_09, Decimal("51"), retrieved_at=clock.now())
    second = run_analysis(deps, DAY_09)

    assert second.revision == 2
    again = _read(intel_store_path, clock, breadth(2))
    assert len(again) == 1
    assert again[0]["covered"] == members
    assert again[0]["coverage"] == 1.0
    assert _read(intel_store_path, clock, breadth(1)) == first  # revision 1 did not change


@pytest.mark.tc("support")
def test_a_long_catch_up_reads_the_bars_in_a_few_calls(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    """SC-008: the reads do not grow with the dates times the members."""
    dates, members = 300, 100
    days = _session_days(fake_reader, DAY_09, WARM_UP_SESSIONS + dates)
    _add_benchmark(fake_reader, days)
    for m in range(members):
        symbol = f"M{m:03d}"
        fake_reader.add_member("SP500", symbol, date(2024, 1, 2))
        for i, day in enumerate(days):
            fake_reader.add_bar(symbol, day, Decimal(50 + (i * (m + 3)) % 7))
    clock.set(CLOSE_09)
    deps = _deps(fake_reader, intel_store_path, clock)
    before = len(fake_reader.bar_requests)

    started = perf_counter()
    outcome = run_analysis(deps, DAY_09)
    elapsed = perf_counter() - started

    assert len(outcome.written) == dates
    assert len(fake_reader.bar_requests) - before <= 2  # the benchmark and one index
    assert elapsed < 20  # a few seconds; the bound leaves room for a slow machine


def _latest_breadth(path: Path, clock: FakeClock, version: str, day: date) -> dict[str, Any]:
    def read(store: IntelStore) -> dict[str, Any]:
        snap = repo.latest_snapshot(store, day, version)
        assert snap is not None, day
        key = SnapshotKey(day, version, int(snap["revision"]))
        rows = repo.read_results(store, "breadth", key)
        assert len(rows) == 1, day
        return {**rows[0], "revision": key.revision}

    return _read(path, clock, read)


@pytest.mark.tc("support")
def test_a_new_revision_of_a_past_date_corrects_the_later_lines_on_the_next_run(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    days = _session_days(fake_reader, DAY_09, WARM_UP_SESSIONS + 11)
    sessions = days[WARM_UP_SESSIONS - 1 :]
    _add_benchmark(fake_reader, days)
    closes = [[1000] for _ in range(MEMBERS)]
    for member in range(MEMBERS):
        fake_reader.add_member("SP500", f"M{member}", date(2024, 1, 2))
        fake_reader.add_bar(f"M{member}", sessions[0], Decimal(1000))
        for session in range(1, 12):
            closes[member].append(closes[member][-1] + _step(member, session))
            fake_reader.add_bar(f"M{member}", sessions[session], Decimal(closes[member][-1]))
    deps = _deps(fake_reader, intel_store_path, clock)
    clock.set(fake_reader.session_open_close(sessions[10])[1])
    run_analysis(deps, sessions[10])  # sessions 1 to 10, no hole

    # A late bar changes member 0 on session 4. Session 4 gets revision 2 with another net.
    old_net = _read(
        intel_store_path,
        clock,
        lambda s: s.one("SELECT net_advances FROM breadth WHERE data_date = ?", [sessions[4]]),
    )
    assert old_net is not None
    old_close = closes[0][4]
    closes[0][4] = closes[0][3] - 1 if old_close > closes[0][3] else closes[0][3] + 3
    clock.advance(timedelta(hours=1))
    fake_reader.add_bar("M0", sessions[4], Decimal(closes[0][4]), retrieved_at=clock.now())
    past = run_analysis(deps, sessions[4])
    nets = [sum((c[s] > c[s - 1]) - (c[s] < c[s - 1]) for c in closes) for s in range(1, 12)]
    assert nets[3] != old_net[0]  # the premise: the net of session 4 changed
    assert (
        _latest_breadth(intel_store_path, clock, deps.config_version, sessions[4])["revision"] == 2
    )

    # The same call goes on to the latest stored date: the lines of 5 to 10 are already right.
    after_past = [
        _latest_breadth(intel_store_path, clock, deps.config_version, day) for day in sessions[5:11]
    ]
    assert [r["ad_line"] for r in after_past] == list(accumulate(nets))[4:10]
    assert all(r["revision"] == 2 for r in after_past)
    run = _read(intel_store_path, clock, lambda s: repo.get_run(s, past.run_id))
    assert run is not None
    assert run["data_date"] == sessions[4]  # the run record keeps the asked date

    clock.set(fake_reader.session_open_close(sessions[11])[1])
    run_analysis(deps, sessions[11])  # the daily run writes 11 and changes nothing before

    rows = [
        _latest_breadth(intel_store_path, clock, deps.config_version, day) for day in sessions[1:]
    ]
    assert [r["net_advances"] for r in rows] == nets
    assert [r["ad_line"] for r in rows] == list(accumulate(nets))
    assert [r["revision"] for r in rows[:3]] == [1, 1, 1]
    assert rows[3]["revision"] == 2
    assert all(r["revision"] == 2 for r in rows[4:10])  # 5 to 10: one new revision, no more


@pytest.mark.tc("support")
def test_each_ticker_is_read_in_the_group_of_its_last_member_date(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    """The real API resolves a ticker on the end of the read. So a member that left the index
    is read by a call that ends on its last member date, not on the data date."""
    days = _session_days(fake_reader, DAY_09, WARM_UP_SESSIONS + 8)
    sessions = days[WARM_UP_SESSIONS - 1 :]  # sessions[k] is session k
    _add_benchmark(fake_reader, days)
    fake_reader.add_member("SP500", "LEFT", date(2024, 1, 2), sessions[6])  # last member: 5
    fake_reader.add_member("SP500", "STAY", date(2024, 1, 2))
    for session in range(0, 9):
        fake_reader.add_bar("LEFT", sessions[session], Decimal(10 + session))
        fake_reader.add_bar("STAY", sessions[session], Decimal(20 + session))
    clock.set(CLOSE_09)
    deps = _deps(fake_reader, intel_store_path, clock)
    before = len(fake_reader.bar_requests)

    run_analysis(deps, sessions[8])

    reads = {(request[0], request[2]): request[1] for request in fake_reader.bar_requests[before:]}
    assert set(reads) == {
        (("SPY",), sessions[8]),
        (("LEFT",), sessions[5]),
        (("STAY",), sessions[8]),
    }
    assert reads[(("LEFT",), sessions[5])] == reads[(("STAY",), sessions[8])]  # the same start
    for session, members in ((3, 2), (5, 2), (6, 1), (8, 1)):
        row = _latest_breadth(intel_store_path, clock, deps.config_version, sessions[session])
        assert row["members"] == members, session
        assert row["covered"] == members, session


@pytest.mark.tc("support")
def test_a_ticker_that_leaves_and_comes_back_is_read_in_two_runs(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    """Ticker LEFT is a member on 1 to 5, absent on 6 to 8, a member again from 9. The real API
    resolves a ticker on the end of the read: a company that has the ticker later must not give
    its closes to the dates 1 to 5. So the run 1 to 5 is read with its own end."""
    days = _session_days(fake_reader, DAY_09, WARM_UP_SESSIONS + 12)
    sessions = days[WARM_UP_SESSIONS - 1 :]
    _add_benchmark(fake_reader, days)
    fake_reader.add_member("SP500", "LEFT", date(2024, 1, 2), sessions[6])
    fake_reader.add_member("SP500", "LEFT", sessions[9])
    fake_reader.add_member("SP500", "STAY", date(2024, 1, 2))
    for session in range(12):
        fake_reader.add_bar("LEFT", sessions[session], Decimal(10 + session))
        fake_reader.add_bar("STAY", sessions[session], Decimal(20 + session))
    clock.set(CLOSE_09)
    deps = _deps(fake_reader, intel_store_path, clock)
    before = len(fake_reader.bar_requests)

    run_analysis(deps, sessions[11])

    reads = {(request[0], request[2]) for request in fake_reader.bar_requests[before:]}
    assert reads == {
        (("SPY",), sessions[11]),
        (("LEFT",), sessions[5]),  # the first run
        (("LEFT", "STAY"), sessions[11]),  # the second run of LEFT and the run of STAY
    }
    for session, members in ((1, 2), (5, 2), (6, 1), (8, 1), (9, 2), (11, 2)):
        row = _latest_breadth(intel_store_path, clock, deps.config_version, sessions[session])
        assert (row["members"], row["covered"]) == (members, members), session


@pytest.mark.tc("support")
def test_a_past_date_that_is_analyzed_again_without_a_change_is_skipped(
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    intel_store_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A dateless STALE_DATA notice names the last session of one read. It is in the notices of
    the data date, but it must not change the fingerprint when the date is read again later."""
    days = _session_days(fake_reader, DAY_09, WARM_UP_SESSIONS + 12)
    sessions = days[WARM_UP_SESSIONS - 1 :]
    _add_benchmark(fake_reader, days)
    for symbol in ("AAA", "BBB", "GAP"):
        fake_reader.add_member("SP500", symbol, date(2024, 1, 2))
        for session in range(12):
            if symbol == "GAP" and session == 10:
                continue  # no bar on the data date of the first call
            fake_reader.add_bar(symbol, sessions[session], Decimal(10 + session))
    deps = _deps(fake_reader, intel_store_path, clock)
    clock.set(fake_reader.session_open_close(sessions[10])[1])
    run_analysis(deps, sessions[10])
    first = _latest_breadth(intel_store_path, clock, deps.config_version, sessions[10])
    assert NoticeCode.STALE_DATA.value in {n["code"] for n in first["notices"]}  # the premise
    real = repo.snapshot_dates
    clock.set(fake_reader.session_open_close(sessions[11])[1])
    with monkeypatch.context() as patch:
        patch.setattr(repo, "snapshot_dates", lambda store, v: real(store, v) - {sessions[10]})
        outcome = run_analysis(deps, sessions[11])  # session 10 is a hole: analyzed again
    assert sessions[10] in outcome.skipped
    again = _latest_breadth(intel_store_path, clock, deps.config_version, sessions[10])
    assert again["revision"] == 1
