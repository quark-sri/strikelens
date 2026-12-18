"""The brief job (FR-039 to FR-046a, FR-059; plan.md Key Design Point 7; decisions Q8, Q17, Q19;
data-model.md ``brief``; contracts/brief.md).

Rules:
- Brief day b: the asked day, else the Eastern calendar date of the clock. When b is not a
  session (holiday, weekend, unplanned closure from the calendar), write nothing; the run result
  is ``market_closed`` (TC-086, TC-091 also for a future closed day). A future SESSION day
  (after the Eastern date of the clock) is refused next: the job raises ``FutureBriefDayError``
  before any wait or snapshot read, and writes no run row.
- Wanted data date d: the last session before b (the last complete session; FR-039).
- Brief time: the open of b − ``config.brief.minutes_before_open``. Deadline: brief time +
  ``config.brief.wait_minutes`` (an absolute time; decisions Q19).
- Snapshot check: open the intel store READ-ONLY with NO busy retries and read the latest
  snapshot of (d, config version). A ``StoreBusyError`` counts as "no snapshot yet" (Q19).
- When there is no snapshot of d at the first check: start the analysis of d as a background
  step: ``deps.step_runner.start_background("analysis", lambda cancel: deps.start_analysis(d,
  cancel), timeout_seconds=<analysis time-out>)``. Then check at each
  ``config.schedule.check_seconds`` from the first check (sleep with ``deps.sleeper``), and once
  more AT the deadline; a snapshot that exists at the deadline is used (TC-087 rows 29 and 30).
  When the clock is at or after the deadline, check once only and start NO background analysis
  (a daemon thread would die when the CLI ends).
- After the wait: no snapshot of d → a STALE brief from the latest snapshot of the version with a
  data date before d; ``missing_data_date`` = d (FR-039b). No snapshot at all → write nothing,
  result ``failed`` with a clear error.
- Context for the renderer (``brief.render.BriefContext``): the snapshot (read API types), the
  previous session's regime and breadth (snapshot of the session before the data date, or none),
  the macro events (intel store ``macro_event``) from b through the next
  ``config.brief.events_sessions`` sessions, the early closes in that window (calendar sessions
  with ``early_close``), ``missed_weekdays`` (weekdays from the day after ``last_session`` to the
  day before b that are not sessions), ``last_session`` = d.
- Write: after the wait, read, render and write in ONE writer store session opened with the busy
  retries (``open_with_retries``, ``config.schedule.busy_retry_seconds``, ``deps.sleeper``;
  TC-136). ``written_at`` is the store clock at the insert (after the retries).
  ``late`` = ``written_at`` > the open of b (TC-088: at the open is not late). The renderer gets
  the same ``late``/``stale`` flags, so compute ``late`` from the clock just before the render
  and use the same value for the row.
- Row columns: ``brief.run_id`` is the run ID of the SNAPSHOT used (the "Run:" value of the
  header), not the run ID of the brief job (that one is in ``intel_run``).
- Versions (FR-046a, TC-089, TC-092): add a version only when the snapshot used differs from the
  one of the latest version: compare (``data_date``, ``run_id``) of the latest brief row with the
  snapshot's data date and run ID (a new snapshot revision has a new run ID). Else write
  nothing; result ``no_change``. Earlier versions never change.
- File: write the content of the new version to ``<config.brief.output_dir>/<b>.md``
  (the folder comes from the config; tests use a temporary folder).
- Run record: one ``intel_run`` of kind ``brief`` with ``data_date`` = the BRIEF DAY b (the
  schedule reads it as "brief of b done"). Keep the start time in memory at the start of the
  job, and write the WHOLE row (start and end) in the SAME writer session as the brief row, at the
  end. Do not open a writer store at the start: a held store at the brief time must not add busy
  retries before the wait (TC-136 counts the retries of the final write only). When no brief is
  written (market closed, no change, failed), write the row in its own writer session at the end.
  ``repositories.start_run`` may need a ``started_at`` argument for this. Result: ``ok``;
  ``partial`` when the new version is late or stale; ``no_change``; ``market_closed``;
  ``failed`` (and the error raised again) on an exception.
- Each writer session writes in ONE transaction: the brief row and the run row are saved
  together or not at all.
- Short connections (FR-060): each check and the write open and close their own store; the
  calendar reads open their own reader block. The calendar needs no spec 001 store file
  (``CalendarFactory``), so a held spec 001 store does not stop the job (FR-059).
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager, suppress
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ulid import ULID

from strikelens.config.marketintel import MarketIntelConfig
from strikelens.core.clock import Clock
from strikelens.marketintel import api
from strikelens.marketintel.brief.render import BriefContext, render_brief
from strikelens.marketintel.domain import (
    MacroEvent,
    MarketSnapshot,
    RunKind,
    RunResult,
    RunTrigger,
)
from strikelens.marketintel.ports import CancelToken, Sleeper, StepRunner
from strikelens.marketintel.schedule_plan import CalendarFactory, SessionCalendar
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import IntelStore, StoreBusyError

__all__ = ["BriefDeps", "BriefOutcome", "FutureBriefDayError", "NoSnapshotError", "run_brief"]

_EASTERN = ZoneInfo("America/New_York")
_LOOK_BACK_DAYS = 20  # the longest search for a session before a day
_LOOK_AHEAD_DAYS = 60  # the longest search for the sessions after the brief day


class NoSnapshotError(RuntimeError):
    """There is no snapshot at all for the configuration version: no brief can be written."""


class FutureBriefDayError(ValueError):
    """The brief day is after the Eastern date of the clock: no brief can be written yet."""


@dataclass(frozen=True)
class BriefDeps:
    config: MarketIntelConfig
    config_version: str
    reader_factory: CalendarFactory  # the calendar (sessions, open and close times)
    # Opens the intel store. ``writer`` false: read-only with no busy retries (a busy store
    # raises StoreBusyError). ``writer`` true: a writer with the busy retries.
    open_store: Callable[[bool], AbstractContextManager[IntelStore]]
    clock: Clock
    sleeper: Sleeper
    step_runner: StepRunner
    start_analysis: Callable[[date, CancelToken], object]  # runs the analysis of a data date
    output_dir: Path


@dataclass(frozen=True)
class BriefOutcome:
    run_id: str
    result: RunResult
    brief_day: date
    version: int | None  # the version written, or the latest one when nothing was written
    data_date: date | None
    late: bool
    stale: bool
    missing_data_date: date | None
    written_at: datetime | None
    content: str | None


@dataclass(frozen=True)
class _Calendar:
    open_utc: datetime
    data_date: date
    previous_date: date | None
    window_end: date
    early_closes: tuple[tuple[date, datetime], ...]
    missed_weekdays: int


def _session_before(reader: SessionCalendar, day: date) -> date | None:
    probe = day - timedelta(days=1)
    for _ in range(_LOOK_BACK_DAYS):
        if reader.is_session(probe):
            return probe
        probe -= timedelta(days=1)
    return None


def _read_calendar(deps: BriefDeps, brief_day: date) -> _Calendar | None:
    """The calendar facts of the brief day in one reader block. None: not a session."""
    with deps.reader_factory() as reader:
        if not reader.is_session(brief_day):
            return None
        data_date = _session_before(reader, brief_day)
        if data_date is None:
            raise RuntimeError(f"no session found before {brief_day.isoformat()}")
        ahead = reader.sessions(brief_day, brief_day + timedelta(days=_LOOK_AHEAD_DAYS))
        window = ahead[: deps.config.brief.events_sessions + 1]
        missed = 0
        probe = data_date + timedelta(days=1)
        while probe < brief_day:
            if probe.weekday() < 5:
                missed += 1
            probe += timedelta(days=1)
        return _Calendar(
            open_utc=reader.session_open_close(brief_day)[0],
            data_date=data_date,
            previous_date=_session_before(reader, data_date),
            window_end=window[-1].day,
            early_closes=tuple((s.day, s.close_utc) for s in window if s.early_close),
            missed_weekdays=missed,
        )


def _check(deps: BriefDeps, data_date: date) -> dict[str, Any] | None:
    """One read-only check. A busy store counts as "no snapshot yet" (decisions Q19)."""
    try:
        with deps.open_store(False) as store:
            return repo.latest_snapshot(store, data_date, deps.config_version)
    except StoreBusyError:
        return None


def _map_snapshot(deps: BriefDeps, store: IntelStore, row: dict[str, Any]) -> MarketSnapshot:
    return api.snapshot_from_row(store, row, benchmark=deps.config.benchmark)


def _wait_for_snapshot(deps: BriefDeps, data_date: date, deadline: datetime) -> None:
    if _check(deps, data_date) is not None:
        return
    if deps.clock.now() >= deadline:
        return  # past the deadline: one check only, no background analysis
    minutes = deps.config.schedule.timeout_minutes.analysis
    deps.step_runner.start_background(
        "analysis",
        lambda cancel: deps.start_analysis(data_date, cancel),
        timeout_seconds=minutes * 60,
    )
    while deps.clock.now() < deadline:
        left = (deadline - deps.clock.now()).total_seconds()
        deps.sleeper.sleep(min(float(deps.config.schedule.check_seconds), left))
        if _check(deps, data_date) is not None:
            return


def _event(row: dict[str, Any]) -> MacroEvent:
    return MacroEvent(**{name: row[name] for name in MacroEvent.__dataclass_fields__})


def _same_snapshot(brief_row: dict[str, Any], snapshot: MarketSnapshot) -> bool:
    return bool(
        brief_row["data_date"] == snapshot.data_date and brief_row["run_id"] == snapshot.run_id
    )


def run_brief(
    deps: BriefDeps,
    brief_day: date | None = None,
    *,
    trigger: RunTrigger = RunTrigger.MANUAL,
) -> BriefOutcome:
    """Run the brief job. See the module docstring."""
    started = deps.clock.now()
    run_id = str(ULID.from_datetime(started))
    today = started.astimezone(_EASTERN).date()
    day = brief_day if brief_day is not None else today

    def end_alone(result: RunResult) -> None:
        with deps.open_store(True) as store, store.transaction():
            _write_run(deps, store, run_id, trigger, started, day, result)

    try:
        calendar = _read_calendar(deps, day)
        if calendar is None:
            end_alone(RunResult.MARKET_CLOSED)
            return BriefOutcome(
                run_id, RunResult.MARKET_CLOSED, day, None, None, False, False, None, None, None
            )
        if day > today:  # a future session day: refuse before any wait (closed days: TC-091)
            raise FutureBriefDayError(
                f"the brief day {day.isoformat()} is after today "
                f"({today.isoformat()}, Eastern time)"
            )
        config = deps.config
        brief_time = calendar.open_utc - timedelta(minutes=config.brief.minutes_before_open)
        deadline = brief_time + timedelta(minutes=config.brief.wait_minutes)
        _wait_for_snapshot(deps, calendar.data_date, deadline)
        with deps.open_store(True) as store, store.transaction():
            outcome = _write(deps, store, run_id, trigger, started, day, calendar)
    except FutureBriefDayError:
        raise  # a refused request, not a failed run: no run row
    except BaseException:
        with suppress(Exception):  # the first error is the one to raise
            end_alone(RunResult.FAILED)
        raise
    if outcome.result is RunResult.NO_CHANGE:
        return outcome
    deps.output_dir.mkdir(parents=True, exist_ok=True)
    assert outcome.content is not None
    (deps.output_dir / f"{day.isoformat()}.md").write_text(outcome.content, encoding="utf-8")
    return outcome


def _write_run(
    deps: BriefDeps,
    store: IntelStore,
    run_id: str,
    trigger: RunTrigger,
    started: datetime,
    day: date,
    result: RunResult,
) -> None:
    repo.start_run(
        store,
        run_id=run_id,
        kind=RunKind.BRIEF,
        trigger=trigger,
        config_version=deps.config_version,
        data_date=day,
        started_at=started,
    )
    repo.end_run(store, run_id, result=result, counts={}, data_date=day)


def _write(
    deps: BriefDeps,
    store: IntelStore,
    run_id: str,
    trigger: RunTrigger,
    started: datetime,
    day: date,
    calendar: _Calendar,
) -> BriefOutcome:
    """Read, render and write in the one writer session."""
    version_id = deps.config_version
    late = deps.clock.now() > calendar.open_utc
    row = repo.latest_snapshot(store, calendar.data_date, version_id)
    stale = row is None
    if row is None:
        row = repo.latest_snapshot_before(store, version_id, calendar.data_date)
    if row is None:
        raise NoSnapshotError(
            f"no snapshot of configuration version {version_id} exists: run the analysis first"
        )
    snapshot = _map_snapshot(deps, store, row)
    last = repo.latest_brief(store, day)
    if last is not None and _same_snapshot(last, snapshot):
        _write_run(deps, store, run_id, trigger, started, day, RunResult.NO_CHANGE)
        return BriefOutcome(
            run_id,
            RunResult.NO_CHANGE,
            day,
            last["version"],
            last["data_date"],
            last["late"],
            last["stale"],
            last["missing_data_date"],
            last["written_at"],
            last["content"],
        )
    previous = None
    if calendar.previous_date is not None:
        previous_row = repo.latest_snapshot(store, calendar.previous_date, version_id)
        if previous_row is not None:
            previous = _map_snapshot(deps, store, previous_row)
    events = tuple(
        _event(r) for r in repo.macro_events(store) if day <= r["event_date"] <= calendar.window_end
    )
    missing = calendar.data_date if stale else None
    context = BriefContext(
        brief_day=day,
        snapshot=snapshot,
        last_session=calendar.data_date,
        previous_regime=previous.regime if previous is not None else None,
        previous_breadth=previous.breadth if previous is not None else (),
        events=events,
        early_closes=calendar.early_closes,
        missed_weekdays=calendar.missed_weekdays,
        late=late,
        stale=stale,
        missing_data_date=missing,
    )
    rendered = render_brief(context, config=deps.config.brief)
    version = repo.insert_brief(
        store,
        {
            "brief_day": day,
            "data_date": snapshot.data_date,
            "config_version": version_id,
            "run_id": snapshot.run_id,
            "late": late,
            "stale": stale,
            "missing_data_date": missing,
            "content": rendered.content,
            "word_count": rendered.word_count,
        },
    )
    written = repo.latest_brief(store, day)
    assert written is not None
    result = RunResult.PARTIAL if late or stale else RunResult.OK
    _write_run(deps, store, run_id, trigger, started, day, result)
    return BriefOutcome(
        run_id,
        result,
        day,
        version,
        snapshot.data_date,
        late,
        stale,
        missing,
        written["written_at"],
        rendered.content,
    )
