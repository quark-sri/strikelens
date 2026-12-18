"""The brief job on a real intel store, a fake reader and fake time (tasks T035).

TC-085 to TC-089 and TC-092 (features/brief.feature). The analysis step is a scripted
background step of the fake runner: its effect writes the snapshot at start + duration.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from strikelens.calendar.xnys import XnysCalendar
from strikelens.config.marketintel import (
    BriefConfig,
    MarketIntelConfig,
    RegimeConfig,
    config_version,
)
from strikelens.marketdata.ports import TradingCalendar
from strikelens.marketintel.domain import RunResult
from strikelens.marketintel.jobs.brief import BriefDeps, BriefOutcome, run_brief
from strikelens.marketintel.ports import CancelToken
from strikelens.marketintel.store.db import IntelStore, open_with_retries
from strikelens.marketintel.store.repositories import SnapshotKey
from tests.fakes import FakeCalendar, FakeClock
from tests.marketintel.builders import IntelStoreBuilder
from tests.marketintel.fakes import (
    FakeMarketReader,
    FakeSleeper,
    FakeStepRunner,
    FakeStoreLockHolder,
    StepLogEntry,
    StepScript,
    fake_reader_factory,
)

pytestmark = pytest.mark.integration

D06 = date(2026, 3, 6)  # a Friday
D09 = date(2026, 3, 9)  # the Monday after
D10 = date(2026, 3, 10)  # the brief day of TC-087 to TC-092
EASTERN = ZoneInfo("America/New_York")
BRIEF_TIME = datetime(2026, 3, 10, 12, 0, tzinfo=UTC)  # the open 13:30Z minus 90 minutes


class World:
    """The set-up of one test: the store, the fakes and the deps of the job."""

    def __init__(
        self,
        tmp_path: Path,
        clock: FakeClock,
        sleeper: FakeSleeper,
        runner: FakeStepRunner,
        holder: FakeStoreLockHolder,
    ) -> None:
        self.tmp_path = tmp_path
        self.clock = clock
        self.sleeper = sleeper
        self.runner = runner
        self.holder = holder
        self.path = tmp_path / "marketintel.duckdb"
        self.config = MarketIntelConfig(
            breadth_indexes=(),
            regime=RegimeConfig(use_vix=False),
            brief=BriefConfig(output_dir=str(tmp_path / "briefs")),
        )
        self.version = config_version(self.config)
        self.calendar: TradingCalendar = XnysCalendar()
        self.analysis_calls: list[date] = []
        self._runs = 0

    @property
    def deps(self) -> BriefDeps:
        reader = FakeMarketReader(self.calendar, self.clock)

        @contextmanager
        def open_store(writer: bool) -> Iterator[IntelStore]:
            def open_fn() -> IntelStore:
                return IntelStore.open(
                    self.path,
                    writer=writer,
                    clock=self.clock,
                    busy_check=self.holder.check,
                )

            store = (
                open_with_retries(
                    open_fn, self.config.schedule.busy_retry_seconds, self.sleeper, None
                )
                if writer
                else open_fn()
            )
            try:
                yield store
            finally:
                store.close()

        def start_analysis(day: date, cancel: CancelToken) -> None:
            self.analysis_calls.append(day)

        return BriefDeps(
            config=self.config,
            config_version=self.version,
            reader_factory=fake_reader_factory(reader),
            open_store=open_store,
            clock=self.clock,
            sleeper=self.sleeper,
            step_runner=self.runner,
            start_analysis=start_analysis,
            output_dir=Path(self.config.brief.output_dir),
        )

    def run(self, brief_day: date | None = None) -> BriefOutcome:
        return run_brief(self.deps, brief_day)

    # --- the store ----------------------------------------------------------------------------

    def snapshot(
        self, data_date: date, revision: int = 1, *, created_at: datetime | None = None
    ) -> SnapshotKey:
        """Write one snapshot. Without ``created_at`` it is one hour before the fake now."""
        self._runs += 1
        moment = created_at if created_at is not None else self.clock.now() - timedelta(hours=1)
        with IntelStore.open(self.path, writer=True, clock=self.clock) as store:
            return IntelStoreBuilder(store, self.clock).snapshot(
                data_date,
                self.version,
                revision,
                created_at=moment,
                run_id=f"seed-{self._runs:03d}",
            )

    def empty_store(self) -> None:
        IntelStore.open(self.path, writer=True, clock=self.clock).close()

    def script_analysis(self, minutes: int, make: date | None) -> None:
        """The analysis step takes ``minutes`` and then writes the snapshot of ``make``."""

        def effect() -> None:
            assert make is not None
            self.snapshot(make, created_at=self.clock.now())

        self.runner.scripts["analysis"] = StepScript(
            minutes * 60, effect=effect if make is not None else None
        )

    def analysis_starts(self) -> list[datetime]:
        """The start of each analysis step: the finished ones and the ones still pending."""
        log: list[StepLogEntry] = self.runner.timeline.log
        done = [e.start for e in log if e.name == "analysis"]
        waiting = [b.start for b in self.runner.timeline.pending if b.name == "analysis"]
        return sorted(done + waiting)

    def read(self, sql: str, params: list[object] | None = None) -> list[tuple[object, ...]]:
        with IntelStore.open(self.path, writer=False, clock=self.clock) as store:
            return store.query(sql, params or [])

    def briefs(self, day: date) -> list[tuple[int, date, bool, bool, date | None, datetime]]:
        rows = self.read(
            "SELECT version, data_date, late, stale, missing_data_date, written_at "
            "FROM brief WHERE brief_day = ? ORDER BY version",
            [day],
        )
        return [(int(r[0]), r[1], r[2], r[3], r[4], r[5]) for r in rows]  # type: ignore[misc]

    def brief_runs(self) -> list[tuple[object, ...]]:
        return self.read("SELECT result, data_date FROM intel_run WHERE kind = 'brief'")


@pytest.fixture
def world(
    tmp_path: Path,
    clock: FakeClock,
    fake_sleeper: FakeSleeper,
    fake_runner: FakeStepRunner,
    lock_holder: FakeStoreLockHolder,
) -> World:
    return World(tmp_path, clock, fake_sleeper, fake_runner, lock_holder)


def _at(world: World, moment: datetime) -> None:
    world.clock.set(moment)


# --- TC-085 -----------------------------------------------------------------------------------


@pytest.mark.tc("TC-085")
@pytest.mark.parametrize(
    ("day", "time", "data_date"),
    [
        (date(2026, 1, 13), datetime(2026, 1, 13, 13, 0, tzinfo=UTC), date(2026, 1, 12)),
        (date(2026, 7, 14), datetime(2026, 7, 14, 12, 0, tzinfo=UTC), date(2026, 7, 13)),
        (date(2026, 3, 9), datetime(2026, 3, 9, 12, 0, tzinfo=UTC), date(2026, 3, 6)),
        (date(2026, 11, 2), datetime(2026, 11, 2, 13, 0, tzinfo=UTC), date(2026, 10, 30)),
    ],
)
def test_brief_is_written_at_the_brief_time_for_the_last_complete_session(
    world: World, day: date, time: datetime, data_date: date
) -> None:
    _at(world, time)
    world.snapshot(data_date)
    outcome = world.run()
    assert outcome.result is RunResult.OK
    assert outcome.brief_day == day
    assert outcome.data_date == data_date
    assert outcome.late is False
    rows = world.briefs(day)
    assert [(r[0], r[1], r[2], r[3]) for r in rows] == [(1, data_date, False, False)]
    assert (Path(world.config.brief.output_dir) / f"{day.isoformat()}.md").read_text(
        encoding="utf-8"
    ) == outcome.content
    assert world.analysis_calls == []  # the snapshot existed: no analysis was started


# --- TC-086 -----------------------------------------------------------------------------------


@pytest.mark.tc("TC-086")
@pytest.mark.parametrize(
    ("closed", "day"),
    [
        (None, date(2026, 12, 25)),
        (None, date(2026, 12, 26)),
        (date(2026, 3, 11), date(2026, 3, 11)),
    ],
    ids=["holiday", "weekend", "unplanned-closure"],
)
def test_no_brief_on_a_day_with_no_session(world: World, closed: date | None, day: date) -> None:
    if closed is not None:
        world.calendar = FakeCalendar.regular(
            date(2024, 1, 1), date(2026, 12, 31), closed=(closed,)
        )
    world.empty_store()
    _at(world, datetime(day.year, day.month, day.day, 13, 0, tzinfo=UTC))
    outcome = world.run(day)
    assert outcome.result is RunResult.MARKET_CLOSED
    assert world.briefs(day) == []
    assert not (Path(world.config.brief.output_dir) / f"{day.isoformat()}.md").exists()
    assert world.brief_runs() == [("market_closed", day)]


# --- TC-087 -----------------------------------------------------------------------------------


@pytest.mark.tc("TC-087")
@pytest.mark.parametrize(
    ("minutes", "data_date", "stale", "missing", "written"),
    [
        (29, D09, False, None, datetime(2026, 3, 10, 12, 29, tzinfo=UTC)),
        (30, D09, False, None, datetime(2026, 3, 10, 12, 30, tzinfo=UTC)),
        (31, D06, True, D09, datetime(2026, 3, 10, 12, 30, tzinfo=UTC)),
    ],
)
def test_brief_waits_up_to_30_minutes_for_a_missing_snapshot(
    world: World,
    minutes: int,
    data_date: date,
    stale: bool,
    missing: date | None,
    written: datetime,
) -> None:
    _at(world, BRIEF_TIME)
    world.snapshot(D06)
    world.script_analysis(minutes, make=D09)
    outcome = world.run()
    assert world.analysis_starts() == [BRIEF_TIME]  # the analysis of 2026-03-09 starts at 12:00Z
    assert outcome.data_date == data_date
    assert outcome.stale is stale
    assert outcome.missing_data_date == missing
    assert outcome.late is False
    assert outcome.written_at == written
    assert world.briefs(D10) == [(1, data_date, False, stale, missing, written)]
    assert outcome.content is not None
    assert ("Missing data date: 2026-03-09" in outcome.content) is stale
    assert set(world.sleeper.sleeps) == {60.0}  # the checks only: no busy retries


# --- TC-088 -----------------------------------------------------------------------------------


@pytest.mark.tc("TC-088")
@pytest.mark.parametrize(
    ("time", "late", "et"),
    [
        (datetime(2026, 3, 10, 13, 30, tzinfo=UTC), False, "09:30 ET"),
        (datetime(2026, 3, 10, 13, 31, tzinfo=UTC), True, "09:31 ET"),
    ],
)
def test_brief_after_the_open_is_late(world: World, time: datetime, late: bool, et: str) -> None:
    _at(world, time)
    world.snapshot(D09)
    outcome = world.run()
    rows = world.briefs(D10)
    assert len(rows) == 1
    assert rows[0][2] is late
    assert outcome.late is late
    assert outcome.written_at is not None
    assert outcome.written_at.astimezone(EASTERN).strftime("%H:%M ET") == et
    assert rows[0][5].astimezone(EASTERN).strftime("%H:%M ET") == et


# --- TC-089 -----------------------------------------------------------------------------------


@pytest.mark.tc("TC-089")
@pytest.mark.parametrize(
    ("revision_2", "versions"),
    [(False, [1]), (True, [1, 2])],
    ids=["snapshot-unchanged", "snapshot-revision-2"],
)
def test_second_run_adds_a_version_only_when_the_snapshot_changed(
    world: World, revision_2: bool, versions: list[int]
) -> None:
    _at(world, datetime(2026, 3, 10, 13, 31, tzinfo=UTC))
    world.snapshot(D09, 1)
    first = world.run()  # version 1, written late, from snapshot revision 1
    assert first.late is True
    if revision_2:
        world.snapshot(D09, 2, created_at=world.clock.now())
    world.clock.advance(timedelta(minutes=5))
    second = world.run()
    rows = world.briefs(D10)
    assert [r[0] for r in rows] == versions
    assert rows[0][2] is True  # version 1 still has the flag "late"
    assert second.result is (RunResult.PARTIAL if revision_2 else RunResult.NO_CHANGE)


# --- TC-092 -----------------------------------------------------------------------------------


@pytest.mark.tc("TC-092")
def test_real_snapshot_after_a_stale_brief_gives_a_version_that_is_not_stale(
    world: World,
) -> None:
    _at(world, datetime(2026, 3, 10, 13, 0, tzinfo=UTC))  # after the deadline, before the open
    world.snapshot(D06)
    first = world.run()
    assert first.stale is True
    assert first.missing_data_date == D09
    world.snapshot(D09, created_at=world.clock.now())
    world.clock.advance(timedelta(minutes=5))
    second = world.run()
    assert second.stale is False
    assert second.missing_data_date is None
    rows = world.briefs(D10)
    assert [(r[0], r[1], r[3], r[4]) for r in rows] == [
        (1, D06, True, D09),
        (2, D09, False, None),
    ]
