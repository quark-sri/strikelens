"""The schedule loop (FR-052 to FR-060; research R11, R15; plan.md Key Design Point 7;
decisions Q18, Q19).

``run_schedule`` checks the plan (``marketintel.schedule_plan``), runs each due job in order,
prints the next job, and sleeps. It stops on the stop condition (``max_checks`` or ``until``).

Each check (an error in a check is printed and the loop goes on to the next check):
0. Stop condition, checked FIRST at each check: stop when ``max_checks`` checks were made, or
   when the clock is at or after ``until``. A check that stops runs no job.
1. Read the job records from the intel store (``intel_run``). They answer "is it done?":
   ``last_after_close`` = the latest ``data_date`` of an ENDED ``analysis`` run with trigger
   ``schedule`` or ``schedule_catch_up``, up to the latest due session (a run for a later day,
   for example a manual one, is ignored); ``last_brief`` = the latest ``data_date`` (the brief
   day) of a DONE ``brief`` run, up to the Eastern date of now (a manual brief of a later day is
   ignored). For the after-close job any ended result counts as done. For the brief only ``ok``,
   ``partial``, ``no_change`` and ``market_closed`` count: a ``failed`` brief is tried again at
   the next check, until the close of that session (then any ended run counts). When the intel
   store file does not exist yet, there are no records (both None). A busy store, or any other
   unavailable store, at this read: no jobs this check (an error other than busy is printed).
   The plan, the records and the Next-job line use a calendar only (``CalendarFactory``): a
   spec 001 store held by another process does not stop them (FR-059).
2. ``due_jobs(now, ...)`` with ``after_close_delay`` = ``deps.after_close_delay`` and
   ``minutes_before_open`` = ``config.brief.minutes_before_open``. Run each job in order.
3. Print ``Next job: <kind> <day> <HH:MM> ET`` (kind ``after-close`` or ``brief``; the planned
   time in Eastern time; TC-139). When the plan is not known at this check, print the last known
   line, or ``Next job: not known (store busy)``.
4. Sleep with ``deps.sleeper``: ``min(config.schedule.check_seconds, seconds to the next job)``,
   at least 1 second. (A test can set a large ``check_seconds`` so each sleep goes to the next
   job time, TC-132.)

After-close job of session s (FR-052, FR-056 to FR-058), three steps through
``deps.step_runner.run(name, step, timeout_seconds=...)`` with the time-outs of
``config.schedule.timeout_minutes``:
- ``marketdata_refresh``: ``deps.marketdata_refresh(cancel)`` (spec 001 ``run_refresh``; the
  CLI wires it). Record an ``intel_run`` of kind ``marketdata_refresh`` with the step result
  (``ok``/``failed``/``timed_out``). A failed or locked refresh does not stop the chain (TC-133).
- ``sources_refresh``: ``deps.sources_refresh(cancel)``: an empty step in US3 (T057 fills it).
  Record kind ``sources_refresh``. A time-out records ``timed_out`` and the notice
  ``STEP_TIMED_OUT`` in the run counts (TC-135); the chain continues.
- ``analysis``: ``deps.analysis(s, cancel, trigger)`` with trigger ``schedule`` when the job is
  on time, ``schedule_catch_up`` when it runs more than ``check_seconds`` after its planned time.
  The analysis job writes its own run record. If the step times out or fails before the job
  wrote its record, record a run of kind ``analysis`` for s with that result.
Brief job of day b: call ``deps.brief(b, trigger)`` directly, NOT inside a step. Its wait is not
inside the brief time-out (Q19); the brief job starts its own background analysis step.
Trigger: ``schedule`` on time, ``schedule_catch_up`` when late (as above).

Short connections (FR-060, TC-137): no store or reader stays open between steps or checks.
"""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ulid import ULID

from strikelens.config.marketintel import MarketIntelConfig
from strikelens.core.clock import Clock
from strikelens.marketintel.domain import NoticeCode, RunKind, RunResult, RunTrigger
from strikelens.marketintel.ports import CancelToken, Sleeper, StepRunner
from strikelens.marketintel.schedule_plan import (
    CalendarFactory,
    JobRecords,
    PlannedJob,
    SessionCalendar,
    due_jobs,
    latest_due_session,
    next_job,
)
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import IntelStore, StoreBusyError, StoreUnavailableError

__all__ = ["ScheduleDeps", "run_schedule"]


@dataclass(frozen=True)
class ScheduleDeps:
    config: MarketIntelConfig
    config_version: str
    reader_factory: CalendarFactory  # the calendar only: it needs no spec 001 store
    store_path: Path  # the intel store file
    open_store: Callable[[bool], AbstractContextManager[IntelStore]]  # as in BriefDeps
    clock: Clock
    sleeper: Sleeper
    step_runner: StepRunner
    after_close_delay: timedelta  # the spec 001 vendor delay
    marketdata_refresh: Callable[[CancelToken], object]  # raises on failure or lock
    sources_refresh: Callable[[CancelToken], object]
    analysis: Callable[[date, CancelToken, RunTrigger], object]
    brief: Callable[[date, RunTrigger], object]
    echo: Callable[[str], None]  # prints one line
    max_checks: int | None = None
    until: datetime | None = None  # stop at the first check at or after this time


_EASTERN = ZoneInfo("America/New_York")
_NOT_KNOWN = "Next job: not known (store busy)"
# Results of a brief run that count as done (a failed brief is tried again).
_BRIEF_DONE = (RunResult.OK, RunResult.PARTIAL, RunResult.NO_CHANGE, RunResult.MARKET_CLOSED)


@dataclass(frozen=True)
class _Plan:
    jobs: list[PlannedJob]
    upcoming: PlannedJob | None


def run_schedule(deps: ScheduleDeps) -> int:
    """Run the loop until the stop condition. Returns the number of checks made."""
    checks = 0
    last_line = _NOT_KNOWN
    while True:
        now = deps.clock.now()
        if deps.max_checks is not None and checks >= deps.max_checks:
            break
        if deps.until is not None and now >= deps.until:
            break
        checks += 1
        wait = float(deps.config.schedule.check_seconds)
        try:
            plan = _plan(deps, now)
            if plan is not None:
                for job in plan.jobs:
                    _run_job(deps, job, now)
                plan = _plan(deps, deps.clock.now())
        except Exception as exc:  # a check must never end the loop
            deps.echo(f"Check failed: {exc}")
            plan = None
        if plan is None:
            deps.echo(last_line)
        elif plan.upcoming is not None:
            upcoming = plan.upcoming
            kind = "after-close" if upcoming.kind == "after_close" else "brief"
            local = upcoming.at.astimezone(_EASTERN)
            last_line = f"Next job: {kind} {upcoming.day.isoformat()} {local:%H:%M} ET"
            deps.echo(last_line)  # each check prints the next job (TC-139)
            wait = min(wait, (upcoming.at - deps.clock.now()).total_seconds())
        if deps.max_checks is not None and checks >= deps.max_checks:
            break  # no sleep after the last check
        deps.sleeper.sleep(max(1.0, wait))
    return checks


def _plan(deps: ScheduleDeps, now: datetime) -> _Plan | None:
    """The due jobs and the next job at ``now``; None when the records are not available."""
    delay = deps.after_close_delay
    before_open = deps.config.brief.minutes_before_open
    with deps.reader_factory() as calendar:
        records = _read_records(deps, now, calendar)
        if records is None:
            return None
        jobs = due_jobs(
            now, calendar, records, after_close_delay=delay, minutes_before_open=before_open
        )
        upcoming = next_job(
            now, calendar, records, after_close_delay=delay, minutes_before_open=before_open
        )
    return _Plan(jobs, upcoming)


def _read_records(
    deps: ScheduleDeps, now: datetime, calendar: SessionCalendar
) -> JobRecords | None:
    """The job records, or None when no job may run at this check (store busy or unavailable)."""
    after_close_limit = latest_due_session(
        now,
        calendar,
        after_close_delay=deps.after_close_delay,
        minutes_before_open=deps.config.brief.minutes_before_open,
    )
    brief_limit = now.astimezone(_EASTERN).date()
    # A failed brief is tried again only until the close of today's session; after the close any
    # ended brief run counts as done, so a brief that keeps failing stops adding run rows.
    brief_results: tuple[RunResult, ...] | None = _BRIEF_DONE
    if calendar.is_session(brief_limit) and now >= calendar.session_open_close(brief_limit)[1]:
        brief_results = None
    try:
        with deps.open_store(False) as store:
            return JobRecords(
                last_after_close=(
                    None
                    if after_close_limit is None
                    else _latest_done(
                        store,
                        RunKind.ANALYSIS,
                        after_close_limit,
                        triggers=(RunTrigger.SCHEDULE, RunTrigger.SCHEDULE_CATCH_UP),
                    )
                ),
                last_brief=_latest_done(store, RunKind.BRIEF, brief_limit, results=brief_results),
            )
    except StoreBusyError:
        return None
    except StoreUnavailableError as exc:
        if not deps.store_path.exists():
            return JobRecords(None, None)  # no store file yet: no records
        deps.echo(f"Intel store not available: {exc}")
        return None


def _latest_done(
    store: IntelStore,
    kind: RunKind,
    limit: date,
    *,
    triggers: tuple[RunTrigger, ...] | None = None,
    results: tuple[RunResult, ...] | None = None,
) -> date | None:
    """The latest ``data_date`` up to ``limit`` of an ended run of ``kind``."""
    sql = "SELECT max(data_date) FROM intel_run WHERE kind = ? AND ended_at IS NOT NULL"
    sql += " AND data_date <= ?"
    params: list[Any] = [str(kind), limit]
    if triggers is not None:
        sql += " AND trigger IN (" + ", ".join("?" for _ in triggers) + ")"
        params.extend(str(t) for t in triggers)
    if results is not None:
        sql += " AND result IN (" + ", ".join("?" for _ in results) + ")"
        params.extend(str(r) for r in results)
    row = store.one(sql, params)
    return row[0] if row else None


def _run_job(deps: ScheduleDeps, job: PlannedJob, now: datetime) -> None:
    late = (now - job.at).total_seconds() > deps.config.schedule.check_seconds
    trigger = RunTrigger.SCHEDULE_CATCH_UP if late else RunTrigger.SCHEDULE
    try:
        if job.kind == "after_close":
            _after_close(deps, job.day, trigger)
        else:
            deps.brief(job.day, trigger)
    except Exception as exc:  # a failed job must not stop the loop
        deps.echo(f"Job {job.kind} {job.day.isoformat()} failed: {exc}")


def _record(
    deps: ScheduleDeps,
    kind: RunKind,
    trigger: RunTrigger,
    day: date,
    result: RunResult,
    counts: dict[str, Any],
) -> None:
    run_id = str(ULID.from_datetime(deps.clock.now()))
    with deps.open_store(True) as store, store.transaction():
        repo.start_run(
            store,
            run_id=run_id,
            kind=kind,
            trigger=trigger,
            config_version=deps.config_version,
            data_date=day,
        )
        repo.end_run(store, run_id, result=result, counts=counts, data_date=day)


def _after_close(deps: ScheduleDeps, day: date, trigger: RunTrigger) -> None:
    timeouts = deps.config.schedule.timeout_minutes
    steps: list[tuple[RunKind, Callable[[CancelToken], object], int]] = [
        (RunKind.MARKETDATA_REFRESH, deps.marketdata_refresh, timeouts.marketdata_refresh),
        (RunKind.SOURCES_REFRESH, deps.sources_refresh, timeouts.sources_refresh),
    ]
    for kind, fn, minutes in steps:
        result = deps.step_runner.run(str(kind), fn, timeout_seconds=minutes * 60)
        counts: dict[str, Any] = {}
        if result.outcome == "timed_out":
            counts = {"notices": [{"code": str(NoticeCode.STEP_TIMED_OUT)}]}
        elif result.outcome == "failed":
            counts = {"error": result.error or ""}
        _record(deps, kind, trigger, day, RunResult(result.outcome), counts)
    started = deps.clock.now()
    result = deps.step_runner.run(
        str(RunKind.ANALYSIS),
        lambda cancel: deps.analysis(day, cancel, trigger),
        timeout_seconds=timeouts.analysis * 60,
    )
    if result.outcome != "ok" and not _analysis_recorded(deps, day, started):
        counts = {"error": result.error or ""}
        if result.outcome == "timed_out":
            counts = {"notices": [{"code": str(NoticeCode.STEP_TIMED_OUT)}]}
        _record(deps, RunKind.ANALYSIS, trigger, day, RunResult(result.outcome), counts)


def _analysis_recorded(deps: ScheduleDeps, day: date, started: datetime) -> bool:
    try:
        with deps.open_store(False) as store:
            runs = repo.list_runs(store, limit=50, kind=str(RunKind.ANALYSIS))
    except StoreUnavailableError:
        return False
    return any(r["data_date"] == day and r["started_at"] >= started for r in runs)
