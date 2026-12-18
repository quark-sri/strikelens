"""The schedule loop on a real intel store and fake ports (tasks T038).

TC-132, TC-133, TC-135, TC-136, TC-137 and TC-138 (schedule.feature). The loop is
``run_schedule``. The jobs are the real analysis and the real brief job.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pytest

from strikelens.calendar.xnys import XnysCalendar
from strikelens.cli.intel_schedule import ScheduleDeps, run_schedule
from strikelens.config.marketintel import (
    BriefConfig,
    MarketIntelConfig,
    RegimeConfig,
    ScheduleConfig,
    config_version,
)
from strikelens.marketdata.api import open_reader
from strikelens.marketdata.store.db import Store, StoreLockedError
from strikelens.marketintel.domain import RunTrigger
from strikelens.marketintel.jobs.analysis import WARM_UP_SESSIONS, AnalysisDeps, run_analysis
from strikelens.marketintel.jobs.brief import BriefDeps, BriefOutcome, run_brief
from strikelens.marketintel.ports import CancelToken
from strikelens.marketintel.schedule_plan import CalendarFactory
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import IntelStore, open_with_retries
from tests.fakes import FakeClock
from tests.marketintel.builders import IntelStoreBuilder, spec001_store
from tests.marketintel.conftest import IntelCli
from tests.marketintel.fakes import (
    FakeMarketReader,
    FakeSleeper,
    FakeStepRunner,
    FakeStoreLockHolder,
    StepScript,
    fake_reader_factory,
)

pytestmark = pytest.mark.integration

DAY_06 = date(2026, 3, 6)  # a Friday
DAY_09 = date(2026, 3, 9)  # a Monday
DAY_10 = date(2026, 3, 10)
AFTER_CLOSE_09 = datetime(2026, 3, 9, 20, 20, tzinfo=UTC)  # close 20:00Z + 20 minutes
BRIEF_10 = datetime(2026, 3, 10, 12, 0, tzinfo=UTC)  # open 13:30Z - 90 minutes
DELAY = timedelta(minutes=20)


@dataclass
class Frame:
    """The schedule deps and the collected output."""

    deps: ScheduleDeps
    path: Path
    lines: list[str] = field(default_factory=list)

    def read[T](self, fn: Callable[[IntelStore], T]) -> T:
        store = IntelStore.open(self.path, writer=False, clock=self.deps.clock)  # type: ignore[arg-type]
        try:
            return fn(store)
        finally:
            store.close()


def _config(tmp_path: Path, check_seconds: int = 60) -> MarketIntelConfig:
    """No breadth index and no VIX: these tests are about the schedule."""
    return MarketIntelConfig(
        breadth_indexes=(),
        regime=RegimeConfig(use_vix=False),
        schedule=ScheduleConfig(check_seconds=check_seconds),
        brief=BriefConfig(output_dir=str(tmp_path / "briefs")),
    )


def _noop(_cancel: CancelToken) -> object:
    return None


def _frame(
    tmp_path: Path,
    clock: FakeClock,
    sleeper: FakeSleeper,
    runner: FakeStepRunner,
    reader_factory: CalendarFactory,
    *,
    check_seconds: int = 60,
    marketdata_refresh: Callable[[CancelToken], object] = _noop,
    sources_refresh: Callable[[CancelToken], object] = _noop,
    holder: FakeStoreLockHolder | None = None,
    max_checks: int | None = None,
    until: datetime | None = None,
    path: Path | None = None,
) -> Frame:
    config = _config(tmp_path, check_seconds)
    version = config_version(config)
    store_path = path if path is not None else tmp_path / "marketintel.duckdb"
    IntelStore.open(store_path, writer=True, clock=clock).close()  # the file exists at check 1

    def open_store(writer: bool) -> AbstractContextManager[IntelStore]:
        @contextmanager
        def block() -> Iterator[IntelStore]:
            if writer:
                store = open_with_retries(
                    lambda: IntelStore.open(
                        store_path,
                        writer=True,
                        clock=clock,
                        busy_check=holder.check if holder is not None else None,
                    ),
                    config.schedule.busy_retry_seconds,
                    sleeper,
                    None,
                )
            else:
                store = IntelStore.open(store_path, writer=False, clock=clock)
            try:
                yield store
            finally:
                store.close()

        return block()

    analysis_deps = AnalysisDeps(
        config=config,
        config_version=version,
        reader_factory=reader_factory,
        open_store=lambda: open_store(True),
        clock=clock,
    )
    brief_deps = BriefDeps(
        config=config,
        config_version=version,
        reader_factory=reader_factory,
        open_store=open_store,
        clock=clock,
        sleeper=sleeper,
        step_runner=runner,
        start_analysis=lambda day, cancel: run_analysis(
            analysis_deps, day, trigger=RunTrigger.SCHEDULE, cancel=cancel
        ),
        output_dir=tmp_path / "briefs",
    )
    lines: list[str] = []
    deps = ScheduleDeps(
        config=config,
        config_version=version,
        reader_factory=reader_factory,
        store_path=store_path,
        open_store=open_store,
        clock=clock,
        sleeper=sleeper,
        step_runner=runner,
        after_close_delay=DELAY,
        marketdata_refresh=marketdata_refresh,
        sources_refresh=sources_refresh,
        analysis=lambda day, cancel, trigger: run_analysis(
            analysis_deps, day, trigger=trigger, cancel=cancel
        ),
        brief=lambda day, trigger: run_brief(brief_deps, day, trigger=trigger),
        echo=lines.append,
        max_checks=max_checks,
        until=until,
    )
    return Frame(deps, store_path, lines)


def _bars(reader: FakeMarketReader, last: date, count: int = WARM_UP_SESSIONS + 50) -> list[date]:
    """SPY bars on the ``count`` sessions that end at ``last`` (rising closes)."""
    days = [s.day for s in reader.sessions(date(2024, 1, 1), last)][-count:]
    for i, day in enumerate(days):
        reader.add_bar("SPY", day, Decimal("100") + Decimal("0.5") * i)
    return days


def _runs(frame: Frame, kind: str) -> list[dict[str, Any]]:
    return frame.read(lambda s: repo.list_runs(s, limit=500, kind=kind))


def _briefs(frame: Frame) -> list[tuple[Any, ...]]:
    return frame.read(
        lambda s: s.query(
            "SELECT brief_day, written_at, late, stale, version FROM brief ORDER BY 1, 5"
        )
    )


@pytest.mark.tc("TC-132")
def test_a_20_session_trial_writes_each_brief_on_time(
    tmp_path: Path,
    clock: FakeClock,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
) -> None:
    calendar = XnysCalendar()
    reader = FakeMarketReader(calendar, clock)
    # 00:00 ET on 2026-11-17; 00:00Z would still be the Eastern day 2026-11-16.
    clock.set(datetime(2026, 11, 17, 5, 0, tzinfo=UTC))
    _bars(reader, date(2026, 12, 15))
    frame = _frame(
        tmp_path,
        clock,
        fake_sleeper,
        fake_runner,
        fake_reader_factory(reader),
        check_seconds=86400,  # each sleep goes to the next job time
        until=datetime(2026, 12, 15, 23, 0, tzinfo=UTC),
    )

    run_schedule(frame.deps)

    session_days = [s.day for s in calendar.sessions(date(2026, 11, 17), date(2026, 12, 15))]
    assert len(session_days) == 20
    rows = _briefs(frame)
    written = {row[0]: row[1] for row in rows}
    assert sorted(written) == session_days
    for day in session_days:
        brief_time = calendar.open_close_utc(day)[0] - timedelta(minutes=90)
        assert written[day] <= brief_time, day
    assert date(2026, 11, 26) not in written  # Thanksgiving
    assert all(day.weekday() < 5 for day in written)


def _stale_frame(
    tmp_path: Path,
    clock: FakeClock,
    reader: FakeMarketReader,
    sleeper: FakeSleeper,
    runner: FakeStepRunner,
    **kwargs: Any,
) -> Frame:
    clock.set(AFTER_CLOSE_09)
    _bars(reader, DAY_06)  # the last bar is older than the session of 2026-03-09
    return _frame(
        tmp_path,
        clock,
        sleeper,
        runner,
        fake_reader_factory(reader),
        max_checks=1,
        **kwargs,
    )


def _refresh_fails(_cancel: CancelToken) -> object:
    raise RuntimeError("the vendor refresh failed")


def _refresh_locked(_cancel: CancelToken) -> object:
    raise StoreLockedError("another process holds the spec 001 store")


@pytest.mark.tc("TC-133")
@pytest.mark.parametrize("refresh", [_refresh_fails, _refresh_locked], ids=["fails", "lock-held-4"])
def test_the_analysis_runs_when_the_spec_001_refresh_fails(
    refresh: Callable[[CancelToken], object],
    tmp_path: Path,
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
) -> None:
    frame = _stale_frame(
        tmp_path, clock, fake_reader, fake_sleeper, fake_runner, marketdata_refresh=refresh
    )

    run_schedule(frame.deps)

    snap = frame.read(lambda s: repo.latest_snapshot(s, DAY_09, frame.deps.config_version))
    assert snap is not None  # the analysis ran
    stale = [n for n in snap["notices"] if n["code"] == "STALE_DATA"]
    assert [n["dates"] for n in stale] == [[DAY_09.isoformat()]]
    refreshes = _runs(frame, "marketdata_refresh")
    assert [r["result"] for r in refreshes] == ["failed"]


@pytest.mark.tc("TC-135")
def test_a_step_that_runs_too_long_is_stopped_and_the_chain_continues(
    tmp_path: Path,
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    fake_sleeper: FakeSleeper,
) -> None:
    runner = FakeStepRunner(
        clock,
        {"sources_refresh": StepScript(duration_seconds=11 * 60)},
        timeline=fake_sleeper.timeline,
    )
    frame = _stale_frame(tmp_path, clock, fake_reader, fake_sleeper, runner)

    run_schedule(frame.deps)

    sources = _runs(frame, "sources_refresh")
    assert [r["result"] for r in sources] == ["timed_out"]
    assert "STEP_TIMED_OUT" in json.dumps(sources[0]["counts"])
    assert [(e.name, e.outcome) for e in runner.log if e.name == "sources_refresh"] == [
        ("sources_refresh", "timed_out")
    ]
    assert [e.name for e in runner.log].count("analysis") == 1  # the analysis step ran
    analysis = _runs(frame, "analysis")
    assert [r["data_date"] for r in analysis] == [DAY_09]


@pytest.mark.tc("TC-136")
def test_the_brief_is_written_when_a_manual_history_build_holds_the_store(
    tmp_path: Path,
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    fake_sleeper: FakeSleeper,
    lock_holder: FakeStoreLockHolder,
) -> None:
    runner = FakeStepRunner(
        clock, {"analysis": StepScript(duration_seconds=60 * 60)}, timeline=fake_sleeper.timeline
    )
    clock.set(BRIEF_10)
    for i in range(0, 41 * 60, 10):  # 5 seconds held in each 10 seconds, from the brief time
        lock_holder.hold(BRIEF_10 + timedelta(seconds=i), 5)
    frame = _frame(
        tmp_path,
        clock,
        fake_sleeper,
        runner,
        fake_reader_factory(fake_reader),
        holder=lock_holder,
    )
    clock.set(datetime(2026, 3, 9, 22, 0, tzinfo=UTC))  # write the snapshot of 2026-03-06
    store = IntelStore.open(frame.path, writer=True, clock=clock)
    try:
        IntelStoreBuilder(store, clock).snapshot(DAY_06, frame.deps.config_version, regime=True)
    finally:
        store.close()
    clock.set(BRIEF_10)
    assert fake_sleeper.sleeps == []

    outcome = cast(BriefOutcome, frame.deps.brief(DAY_10, RunTrigger.SCHEDULE))

    assert outcome.written_at == datetime(2026, 3, 10, 12, 30, 7, tzinfo=UTC)
    assert outcome.stale is True
    assert outcome.late is False
    assert "Missing data date: 2026-03-09" in str(outcome.content)
    assert [s for s in fake_sleeper.sleeps if s in (1, 2, 4, 8)] == [1, 2, 4]
    rows = _briefs(frame)
    assert [(r[0], r[1], r[2], r[3]) for r in rows] == [
        (DAY_10, datetime(2026, 3, 10, 12, 30, 7, tzinfo=UTC), False, True)
    ]


@pytest.mark.tc("TC-137")
def test_two_schedule_days_run_in_one_process(
    intel_cli: IntelCli,
    clock: FakeClock,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
) -> None:
    tmp_path = intel_cli.tmp
    calendar = XnysCalendar()
    days = [s.day for s in calendar.sessions(date(2024, 1, 1), DAY_10)][-(WARM_UP_SESSIONS + 50) :]
    closes = [(d, Decimal("100") + Decimal("0.5") * i) for i, d in enumerate(days)]
    spec001_path = spec001_store(tmp_path, clock, {"SPY": closes})
    intel_path = tmp_path / "marketintel.duckdb"
    clock.set(AFTER_CLOSE_09)
    reader_factory = lambda: open_reader(spec001_path, clock=clock)  # noqa: E731
    refreshes: list[date] = []
    between: list[str] = []

    def refresh(_cancel: CancelToken) -> object:
        store = Store.open(spec001_path, writer=True, clock=clock)  # a writer, like run_refresh
        store.close()
        refreshes.append(clock.now().date())
        return None

    def after_step(name: str) -> None:
        spec001 = Store.open(spec001_path, writer=True, clock=clock)
        spec001.close()
        intel = IntelStore.open(intel_path, writer=True, clock=clock)
        intel.close()
        between.append(name)

    fake_runner.after_step = after_step
    frame = _frame(
        tmp_path,
        clock,
        fake_sleeper,
        fake_runner,
        reader_factory,
        check_seconds=3600,
        marketdata_refresh=refresh,
        until=datetime(2026, 3, 10, 21, 0, tzinfo=UTC),
        path=intel_path,
    )

    run_schedule(frame.deps)

    assert refreshes == [DAY_09, DAY_10]  # the refresh opened the store as a writer on both days
    analysis = _runs(frame, "analysis")
    assert sorted(r["data_date"] for r in analysis if r["trigger"] == "schedule") == [
        DAY_09,
        DAY_10,
    ]
    assert between.count("marketdata_refresh") == 2
    assert between.count("analysis") >= 2


@pytest.mark.tc("TC-138")
def test_after_the_computer_was_off_the_missed_analysis_runs_and_the_brief_is_late(
    tmp_path: Path,
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
) -> None:
    clock.set(datetime(2026, 3, 10, 14, 0, tzinfo=UTC))  # nothing ran from 2026-03-09T19:00Z
    _bars(fake_reader, DAY_09)
    frame = _frame(
        tmp_path,
        clock,
        fake_sleeper,
        fake_runner,
        fake_reader_factory(fake_reader),
        max_checks=1,
    )

    run_schedule(frame.deps)

    analysis = [r for r in _runs(frame, "analysis") if r["data_date"] == DAY_09]
    assert len(analysis) == 1
    assert analysis[0]["trigger"] == "schedule_catch_up"
    rows = _briefs(frame)
    assert [(r[0], r[2]) for r in rows] == [(DAY_10, True)]  # written with the flag "late"
    assert rows[0][1] >= analysis[0]["ended_at"]  # the analysis came first


def _store_run(frame: Frame, kind: Any, day: date, result: Any) -> None:
    """An ended run row as an earlier job left it."""
    from strikelens.marketintel.domain import RunKind, RunResult

    with frame.deps.open_store(True) as store:
        run_id = f"01TEST{kind}{day:%Y%m%d}"[:26]
        repo.start_run(
            store,
            run_id=run_id,
            kind=RunKind(kind),
            trigger=RunTrigger.MANUAL,
            config_version=frame.deps.config_version,
            data_date=day,
        )
        repo.end_run(store, run_id, result=RunResult(result), counts={}, data_date=day)


@pytest.mark.tc("support")
def test_a_manual_brief_of_a_future_day_does_not_stop_the_scheduled_briefs(
    tmp_path: Path,
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
) -> None:
    """Review M1: `intel brief write --day 2026-12-25` leaves a market_closed run of 12-25. The
    brief of today must still be written (FR-053, FR-055)."""
    clock.set(datetime(2026, 3, 10, 14, 0, tzinfo=UTC))
    _bars(fake_reader, DAY_09)
    frame = _frame(
        tmp_path, clock, fake_sleeper, fake_runner, fake_reader_factory(fake_reader), max_checks=1
    )
    _store_run(frame, "brief", date(2026, 12, 25), "market_closed")

    run_schedule(frame.deps)

    assert [r[0] for r in _briefs(frame)] == [DAY_10]


@pytest.mark.tc("support")
def test_a_failed_calendar_read_does_not_end_the_loop(
    tmp_path: Path,
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
) -> None:
    """Review M2: a calendar read that fails (a held spec 001 store) must not end the loop. The
    next check runs the jobs."""
    clock.set(datetime(2026, 3, 10, 14, 0, tzinfo=UTC))
    _bars(fake_reader, DAY_09)
    real = fake_reader_factory(fake_reader)
    calls = {"n": 0}

    def flaky() -> AbstractContextManager[Any]:
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("spec 001 store held by another writer")
        return real()

    frame = _frame(tmp_path, clock, fake_sleeper, fake_runner, flaky, max_checks=2)

    checks = run_schedule(frame.deps)

    assert checks == 2
    assert any("held by another writer" in line for line in frame.lines)
    assert [r[0] for r in _briefs(frame)] == [DAY_10]


@pytest.mark.tc("support")
def test_a_failed_brief_is_tried_again(
    tmp_path: Path,
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
) -> None:
    """Review m2: a failed brief run of today does not count as done; the next check writes the
    brief. (An after-close run of any result counts as done.)"""
    clock.set(datetime(2026, 3, 10, 14, 0, tzinfo=UTC))
    _bars(fake_reader, DAY_09)
    frame = _frame(
        tmp_path, clock, fake_sleeper, fake_runner, fake_reader_factory(fake_reader), max_checks=1
    )
    _store_run(frame, "brief", DAY_10, "failed")

    run_schedule(frame.deps)

    assert [r[0] for r in _briefs(frame)] == [DAY_10]


@pytest.mark.tc("support")
def test_a_brief_of_a_future_session_day_is_refused_with_no_run_row(
    tmp_path: Path,
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
) -> None:
    """Review m8: a future SESSION day is refused before any wait (a closed future day gives
    market_closed, TC-091)."""
    from strikelens.marketintel.jobs.brief import FutureBriefDayError

    clock.set(BRIEF_10)
    _bars(fake_reader, DAY_09)
    frame = _frame(
        tmp_path, clock, fake_sleeper, fake_runner, fake_reader_factory(fake_reader), max_checks=1
    )

    with pytest.raises(FutureBriefDayError):
        frame.deps.brief(date(2026, 3, 11), RunTrigger.MANUAL)

    assert clock.now() == BRIEF_10  # no wait
    assert _runs(frame, "brief") == []
    assert _briefs(frame) == []


@pytest.mark.tc("support")
def test_a_failed_brief_is_not_tried_again_after_the_close(
    tmp_path: Path,
    clock: FakeClock,
    fake_reader: FakeMarketReader,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
) -> None:
    """Re-review minor 1: after the session close a failed brief run counts as done, so a brief
    that keeps failing does not add a run row at each check until midnight."""
    clock.set(datetime(2026, 3, 10, 20, 5, tzinfo=UTC))  # after the 20:00Z close
    _bars(fake_reader, DAY_09)
    frame = _frame(
        tmp_path, clock, fake_sleeper, fake_runner, fake_reader_factory(fake_reader), max_checks=1
    )
    _store_run(frame, "brief", DAY_10, "failed")

    run_schedule(frame.deps)

    assert _briefs(frame) == []
    assert len(_runs(frame, "brief")) == 1  # only the stored failed run
