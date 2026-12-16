"""The daily analysis job on a real intel store and a fake reader (tasks T024).

TC-014 (regime.feature), TC-100 and TC-110 (history.feature).
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from strikelens.config.marketintel import MarketIntelConfig, RegimeConfig, config_version
from strikelens.marketintel.domain import NoticeCode, RunResult
from strikelens.marketintel.jobs.analysis import WARM_UP_SESSIONS, AnalysisDeps, run_analysis
from strikelens.marketintel.ports import MarketReader
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import IntelStore
from strikelens.marketintel.store.repositories import SnapshotKey
from tests.fakes import FakeClock
from tests.marketintel.fakes import FakeMarketReader

pytestmark = pytest.mark.integration

DAY_09 = date(2026, 3, 9)  # a Monday
DAY_06 = date(2026, 3, 6)  # the Friday before
CLOSE_09 = datetime(2026, 3, 9, 21, 30, tzinfo=UTC)
CLOSE_06 = datetime(2026, 3, 6, 21, 30, tzinfo=UTC)
ULID = re.compile(r"^[0-9A-HJKMNP-TV-Z]{26}$")  # Crockford base32 (no I, L, O, U)


def _config() -> MarketIntelConfig:
    """Defaults, with the VIX off so the regime needs no VIX data. No breadth index: these tests
    are about the regime, and the fake reader has no members."""
    return MarketIntelConfig(breadth_indexes=(), regime=RegimeConfig(use_vix=False))


def _deps(reader: FakeMarketReader, path: Path, clock: FakeClock) -> AnalysisDeps:
    config = _config()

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


def _add_closes(reader: FakeMarketReader, end: date, closes: list[Decimal]) -> list[date]:
    """Add one SPY bar for each close, on the sessions that end at ``end`` (oldest first)."""
    days = [s.day for s in reader.sessions(date(2024, 1, 1), end)][-len(closes) :]
    assert len(days) == len(closes)
    for day, close in zip(days, closes, strict=True):
        reader.add_bar("SPY", day, close)
    return days


def _rising(count: int) -> list[Decimal]:
    return [Decimal("100") + Decimal("0.5") * i for i in range(count)]


def _read[T](path: Path, clock: FakeClock, fn: Callable[[IntelStore], T]) -> T:
    store = IntelStore.open(path, writer=True, clock=clock)
    try:
        return fn(store)
    finally:
        store.close()


@pytest.mark.tc("TC-100")
def test_second_run_with_same_inputs_changes_nothing(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    clock.set(CLOSE_09)
    _add_closes(fake_reader, DAY_09, _rising(WARM_UP_SESSIONS + 5))
    deps = _deps(fake_reader, intel_store_path, clock)
    first = run_analysis(deps, DAY_09)
    key = SnapshotKey(DAY_09, deps.config_version, 1)

    def state(store: IntelStore) -> tuple[Any, ...]:
        return (
            store.one("SELECT count(*) FROM snapshot WHERE data_date = ?", [DAY_09]),
            store.one("SELECT max(revision) FROM snapshot WHERE data_date = ?", [DAY_09]),
            repo.latest_snapshot(store, DAY_09, deps.config_version),
            repo.read_results(store, "regime", key),
        )

    before = _read(intel_store_path, clock, state)
    assert first.revision == 1
    assert before[0] == (1,)  # the premise: snapshot revision 1 exists

    clock.advance(timedelta(minutes=5))
    second = run_analysis(deps, DAY_09)

    after = _read(intel_store_path, clock, state)
    assert after == before  # one revision; the snapshot and regime rows are the same rows
    assert after[1] == (1,)
    assert second.result is RunResult.NO_CHANGE
    assert second.written == ()
    assert second.revision == 1
    run = _read(intel_store_path, clock, lambda s: repo.get_run(s, second.run_id))
    assert run is not None
    assert run["result"] == "no_change"


@pytest.mark.tc("TC-110")
def test_run_record_has_id_version_date_times_and_result(
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    intel_store_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock.set(CLOSE_09)
    # 300 sessions end on 2026-03-09, so the regime is "ok" and not stale.
    _add_closes(fake_reader, DAY_09, _rising(300))
    original = fake_reader.get_daily_bars
    calls: list[int] = []

    def moving_get_daily_bars(*args: Any, **kwargs: Any) -> Any:
        if not calls:  # the first call of the job moves the clock by 2 seconds
            clock.advance(timedelta(seconds=2))
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(fake_reader, "get_daily_bars", moving_get_daily_bars)
    deps = _deps(fake_reader, intel_store_path, clock)

    outcome = run_analysis(deps, DAY_09)

    assert calls  # the job did call the source
    run = _read(intel_store_path, clock, lambda s: repo.get_run(s, outcome.run_id))
    assert run is not None
    assert ULID.match(run["run_id"])
    assert run["config_version"] == deps.config_version
    assert run["data_date"] == DAY_09
    assert run["started_at"] == datetime(2026, 3, 9, 21, 30, 0, tzinfo=UTC)
    assert run["ended_at"] == datetime(2026, 3, 9, 21, 30, 2, tzinfo=UTC)
    assert run["result"] == "ok"
    assert outcome.result is RunResult.OK


@pytest.mark.tc("TC-014")
def test_regime_is_a_replay_and_ignores_the_stored_pending_count(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    # Data: 282 bars = 252 warm-up bars + 30 sessions after the warm-up (session k is bar
    # index 251 + k, counted from 0). Bar i closes at 100 + 0.5 * i up to index 278 (session 27).
    # Then the close falls to 150 at indexes 279, 280 and 281 (sessions 28, 29 and 30).
    # Arithmetic for the raw trend state (sma_long 200, sma_short 50, slope over 20 sessions):
    # - Session 27 (index 278): close 239; the 200-session average is about 189.3 (a straight
    #   line, centre 100 + 0.5 * 178.5); the 50-session average is about 227; the average rises
    #   by 0.5 each session (10 in 20 sessions). Close above the long average, short above long,
    #   slope above 0: raw "uptrend". Sessions 1 to 27 are the same on the straight line.
    # - Sessions 28, 29, 30: close 150 is below the 200-session average (about 190). The short
    #   average is about 225 (above the long one), and the long average still rises, because each
    #   new value 150 replaces an old value of about 140 (+0.05 each session) and the other 19
    #   changes of the 20-session slope are +0.5 each. The rule needs all three tests to agree,
    #   so the raw state is "sideways".
    # - Replay with 3 confirmation sessions: sessions 28 and 29 give pending "sideways" count 1
    #   then 2, the confirmed trend stays "uptrend". Session 30 is the third: it confirms.
    # A job that reads the stored session-29 row and its count 0 would get count 1 on session
    # 30, and the confirmed trend would stay "uptrend".
    closes = _rising(279) + [Decimal("150")] * 3
    assert len(closes) == WARM_UP_SESSIONS + 30
    clock.set(CLOSE_06)
    days = _add_closes(fake_reader, DAY_06, closes[:-1])  # without session 30 now
    assert days[-1] == DAY_06
    deps = _deps(fake_reader, intel_store_path, clock)

    run_analysis(deps, DAY_06)  # catch-up writes the snapshots of sessions 1 to 29

    key29 = SnapshotKey(DAY_06, deps.config_version, 1)
    rows = _read(intel_store_path, clock, lambda s: repo.read_results(s, "regime", key29))
    assert len(rows) == 1  # the premise of the scenario, checked before the change
    assert rows[0]["trend_state"] == "uptrend"
    assert rows[0]["trend_pending"] == "sideways"
    assert rows[0]["trend_pending_count"] == 2

    def tamper(store: IntelStore) -> None:
        store.conn.execute(
            "UPDATE regime SET trend_pending_count = 0 WHERE data_date = ? AND config_version = ?",
            [DAY_06, deps.config_version],
        )

    _read(intel_store_path, clock, tamper)
    # New inputs: the bar of session 30 arrives, so the fingerprint of session 30 is new.
    clock.set(CLOSE_09)
    fake_reader.add_bar("SPY", DAY_09, closes[-1])

    outcome = run_analysis(deps, DAY_09)

    key30 = SnapshotKey(DAY_09, deps.config_version, 1)
    regime = _read(intel_store_path, clock, lambda s: repo.read_results(s, "regime", key30))
    changes = _read(intel_store_path, clock, lambda s: repo.read_results(s, "regime_change", key30))
    assert outcome.written[-1] == key30
    assert len(regime) == 1
    assert regime[0]["trend_state"] == "sideways"
    assert len(changes) == 1
    assert changes[0]["old_regime"].startswith("uptrend")
    assert changes[0]["new_regime"].startswith("sideways")
    assert outcome.change is not None


def _wavy(count: int) -> list[Decimal]:
    return [Decimal("100") + Decimal("0.5") * i + Decimal("0.3") * (i % 7) for i in range(count)]


def _snapshot_view(path: Path, clock: FakeClock, deps: AnalysisDeps, day: date) -> Any:
    def view(store: IntelStore) -> tuple[Any, ...]:
        snap = repo.latest_snapshot(store, day, deps.config_version)
        assert snap is not None
        key = SnapshotKey(day, deps.config_version, int(snap["revision"]))
        rows = repo.read_results(store, "regime", key)
        return snap["input_fingerprint"], snap["revision"], rows

    return _read(path, clock, view)


@pytest.mark.tc("support")
def test_result_of_a_date_is_the_same_for_a_daily_run_a_catch_up_and_a_re_run(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path, tmp_path: Path
) -> None:
    _add_closes(fake_reader, DAY_09, _wavy(570))  # all sessions the fake calendar holds before d1
    path_b = tmp_path / "store_b.duckdb"
    deps_a = _deps(fake_reader, intel_store_path, clock)
    deps_b = _deps(fake_reader, path_b, clock)

    clock.set(CLOSE_06)
    run_analysis(deps_a, DAY_06)  # store A: a daily run on d1
    clock.set(CLOSE_09)
    run_analysis(deps_b, DAY_09)  # store B: d1 is made by the catch-up of d2

    clock.set(CLOSE_09)
    a = _snapshot_view(intel_store_path, clock, deps_a, DAY_06)
    b = _snapshot_view(path_b, clock, deps_b, DAY_06)
    assert a == b  # fingerprint, revision and the regime row (reasons, regime_start, ...)
    rerun = run_analysis(deps_b, DAY_06)
    assert rerun.result is RunResult.NO_CHANGE
    assert rerun.revision == 1


@pytest.mark.tc("support")
def test_a_gap_before_the_data_date_is_skipped_with_an_input_missing_notice(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    clock.set(CLOSE_09)
    days = [s.day for s in fake_reader.sessions(date(2024, 1, 1), DAY_09)][-300:]
    gap = days[-101]  # 100 sessions before the data date
    for day, close in zip(days, _rising(300), strict=True):
        if day != gap:
            fake_reader.add_bar("SPY", day, close)
    deps = _deps(fake_reader, intel_store_path, clock)

    outcome = run_analysis(deps, DAY_09)

    assert outcome.regime is not None
    assert not outcome.regime.stale
    assert outcome.result is RunResult.OK
    missing = [n for n in outcome.regime.notices if n.code is NoticeCode.INPUT_MISSING]
    assert len(missing) == 1
    assert missing[0].dates == (gap,)


@pytest.mark.tc("support")
def test_a_corrected_close_gives_a_new_revision_and_a_return_gives_another(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    clock.set(CLOSE_09)
    closes = _rising(300)
    _add_closes(fake_reader, DAY_09, closes)
    deps = _deps(fake_reader, intel_store_path, clock)
    run_analysis(deps, DAY_09)
    first = _snapshot_view(intel_store_path, clock, deps, DAY_09)

    clock.advance(timedelta(hours=1))
    fake_reader.add_bar("SPY", DAY_09, closes[-1] + Decimal("1"), retrieved_at=clock.now())
    second = run_analysis(deps, DAY_09)  # same bar count, a corrected close
    assert second.revision == 2
    assert second.written == (SnapshotKey(DAY_09, deps.config_version, 2),)

    clock.advance(timedelta(hours=1))
    fake_reader.add_bar("SPY", DAY_09, closes[-1], retrieved_at=clock.now())
    third = run_analysis(deps, DAY_09)  # back to the first inputs: still a new revision
    assert third.revision == 3

    def revisions(store: IntelStore) -> list[Any]:
        rows = store.conn.execute(
            "SELECT revision, input_fingerprint FROM snapshot WHERE data_date = ? ORDER BY 1",
            [DAY_09],
        ).fetchall()
        return list(rows)

    rows = _read(intel_store_path, clock, revisions)
    assert [r[0] for r in rows] == [1, 2, 3]
    assert rows[0][1] == first[0] == rows[2][1]
    assert rows[1][1] != rows[0][1]


@pytest.mark.tc("support")
def test_a_data_date_inside_the_warm_up_is_partial_and_writes_nothing(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    clock.set(CLOSE_09)
    _add_closes(fake_reader, DAY_09, _rising(100))
    deps = _deps(fake_reader, intel_store_path, clock)

    outcome = run_analysis(deps, DAY_09)

    assert outcome.result is RunResult.PARTIAL
    assert outcome.regime is None
    assert [n.code for n in outcome.notices] == [NoticeCode.SHORT_HISTORY]
    assert outcome.written == ()
    count = _read(intel_store_path, clock, lambda s: s.one("SELECT count(*) FROM snapshot"))
    assert count == (0,)


def _stale_case(
    clock: FakeClock, reader: FakeMarketReader, path: Path, missing: date, asked: date
) -> None:
    days = [s.day for s in reader.sessions(date(2024, 1, 1), DAY_09)][-300:]
    for day, close in zip(days, _rising(300), strict=True):
        if day != missing:
            reader.add_bar("SPY", day, close)
    clock.set(CLOSE_09)
    deps = _deps(reader, path, clock)
    outcome = run_analysis(deps, asked)
    assert outcome.result is RunResult.PARTIAL
    regime = outcome.regime
    assert regime is not None
    assert regime.stale
    last_good = [d for d in days if d < asked and d != missing][-1]
    assert regime.data_date == last_good
    stale = [n for n in regime.notices if n.code is NoticeCode.STALE_DATA]
    assert [n.dates for n in stale] == [(asked,)]
    snap = _read(path, clock, lambda s: repo.latest_snapshot(s, asked, deps.config_version))
    assert snap is not None
    codes = [(n["code"], n["dates"]) for n in snap["notices"]]
    assert ("STALE_DATA", [asked.isoformat()]) in codes


@pytest.mark.tc("support")
def test_a_missing_bar_on_the_data_date_gives_stale_data_in_regime_and_snapshot(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    _stale_case(clock, fake_reader, intel_store_path, DAY_09, DAY_09)


@pytest.mark.tc("support")
def test_a_missing_bar_on_a_past_asked_date_gives_stale_data_in_regime_and_snapshot(
    clock: FakeClock, fake_reader: FakeMarketReader, intel_store_path: Path
) -> None:
    _stale_case(clock, fake_reader, intel_store_path, DAY_06, DAY_06)
