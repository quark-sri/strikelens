"""``strikelens intel ...`` commands (specs/002 contracts/cli.md)."""

from __future__ import annotations

import functools
import os
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Annotated, Any, get_args

import typer

from strikelens.cli import data as data_cli
from strikelens.cli.context import AppContext, ExitCode, echo_out, emit, fail, get_context
from strikelens.cli.intel_schedule import ScheduleDeps, run_schedule
from strikelens.config.marketdata import ConfigError
from strikelens.config.marketintel import (
    IndexCode,
    MarketIntelConfig,
    config_version,
    intel_config_path,
    load_config,
)
from strikelens.core.timeutil import format_eastern, to_eastern
from strikelens.marketdata.api import CalendarReader
from strikelens.marketintel.domain import RunResult, RunTrigger
from strikelens.marketintel.jobs.analysis import AnalysisDeps, AnalysisOutcome, run_analysis
from strikelens.marketintel.jobs.brief import (
    BriefDeps,
    FutureBriefDayError,
    NoSnapshotError,
    run_brief,
)
from strikelens.marketintel.measures.breadth import coverage_by_year
from strikelens.marketintel.ports import CancelToken, StepCancelled
from strikelens.marketintel.schedule_plan import CalendarFactory, SessionCalendar
from strikelens.marketintel.store import repositories as repo
from strikelens.marketintel.store.db import (
    IntelStore,
    StoreBusyError,
    StoreUnavailableError,
    open_with_retries,
)
from strikelens.marketintel.store.repositories import SnapshotKey
from strikelens.view.server import resolve_address, run_server, start_command

intel_app = typer.Typer(help="Market intelligence commands.", no_args_is_help=True)


def intel_config_file(app: AppContext) -> Path:
    """The option, else STRIKELENS_INTEL_CONFIG of the app environment, else the default."""
    return app.intel_config_file or intel_config_path(app.env)


def load_intel_config(app: AppContext) -> MarketIntelConfig:
    """Load the intel configuration. A bad value exits with code 3."""
    universe = [*app.config().universe.etfs, *app.config().universe.watchlist]
    try:
        return load_config(intel_config_file(app), universe=universe)
    except ConfigError as exc:
        fail(ExitCode.CONFIG, str(exc))


def _parse_day(value: str | None) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise typer.BadParameter(f"{value!r} is not a date (YYYY-MM-DD)") from None


def _state_text(row: dict[str, Any], kind: str) -> str:
    """For example ``uptrend`` or ``uptrend (pending sideways 2)``."""
    text = str(row[f"{kind}_state"])
    pending = row[f"{kind}_pending"]
    if pending:
        text += f" (pending {pending} {row[f'{kind}_pending_count']})"
    return text


def _regime_lines(row: dict[str, Any]) -> list[str]:
    return [
        f"Trend     {_state_text(row, 'trend')}",
        f"Vol       {_state_text(row, 'vol')}",
        f"Since     {row['regime_start']}",
        f"Stale     {'yes' if row['stale'] else 'no'}",
    ]


def _regime_row_from_outcome(outcome: AnalysisOutcome) -> dict[str, Any] | None:
    regime = outcome.regime
    if regime is None:
        return None
    return {
        "trend_state": regime.trend.value,
        "trend_pending": regime.trend_pending.value if regime.trend_pending else None,
        "trend_pending_count": regime.trend_pending_count,
        "vol_state": regime.vol.value,
        "vol_pending": regime.vol_pending.value if regime.vol_pending else None,
        "vol_pending_count": regime.vol_pending_count,
        "regime_start": regime.start,
        "stale": regime.stale,
    }


BAD_SECTION = {"stale", "incomplete", "not_available"}


def analyze_deps(
    app: AppContext, config: MarketIntelConfig, busy: list[str], token: CancelToken | None
) -> AnalysisDeps:
    """The deps of the analysis job. A busy store is noted in ``busy``."""
    path = Path(config.store.path)

    def open_fn() -> IntelStore:
        return IntelStore.open(path, writer=True, clock=app.clock)

    @contextmanager
    def open_store() -> Iterator[IntelStore]:
        try:
            store = open_with_retries(
                open_fn, config.schedule.busy_retry_seconds, app.sleeper, token
            )
        except StoreBusyError as exc:
            busy.append(str(exc))
            raise
        try:
            yield store
        finally:
            store.close()

    return AnalysisDeps(
        config=config,
        config_version=config_version(config),
        reader_factory=app.reader_factory(),
        open_store=open_store,
        clock=app.clock,
    )


@intel_app.command("analyze")
def analyze(
    ctx: typer.Context,
    date_: Annotated[
        str | None, typer.Option("--date", help="Data date, YYYY-MM-DD. Default: last session.")
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Run the daily analysis for the last complete session, or for DATE (FR-004)."""
    app = get_context(ctx)
    config = load_intel_config(app)
    day = _parse_day(date_)
    busy: list[str] = []
    minutes = config.schedule.timeout_minutes.analysis

    def step(token: CancelToken) -> tuple[AnalysisOutcome, dict[str, str], datetime | None]:
        deps = analyze_deps(app, config, busy, token)
        outcome = run_analysis(deps, day, cancel=token)
        sections: dict[str, str] = {}
        created: datetime | None = None
        with deps.open_store() as store:
            snap = repo.latest_snapshot(store, outcome.data_date, deps.config_version)
        if snap is not None:
            sections = {str(k): str(v) for k, v in snap["sections"].items()}
            created = snap["created_at"]
        return outcome, sections, created

    result = app.step_runner.run("analysis", step, timeout_seconds=minutes * 60)
    if busy:
        fail(ExitCode.LOCKED, f"intel store busy after the retries: {busy[-1]}")
    if result.outcome == "timed_out":
        fail(ExitCode.FAILED, f"analysis timed out after {minutes} minutes")
    if result.outcome == "failed" or result.value is None:
        fail(ExitCode.FAILED, f"analysis failed: {result.error}")
    outcome, sections, created = result.value
    _report_analysis(outcome, sections, created, as_json)


def _report_analysis(
    outcome: AnalysisOutcome,
    sections: dict[str, str],
    created: datetime | None,
    as_json: bool,
) -> None:
    row = _regime_row_from_outcome(outcome)
    data: dict[str, Any] = {
        "run_id": outcome.run_id,
        "result": outcome.result.value,
        "data_date": outcome.data_date,
        "regime": row,
        "posture": None,
        "sections": sections,
        "revision": outcome.revision,
        "snapshot_created_at": created,
        "notices": [{"code": n.code.value, "text": n.text} for n in outcome.notices],
    }
    lines = [f"Run       {outcome.run_id}", f"Data date {outcome.data_date}"]
    if outcome.result is RunResult.MARKET_CLOSED:
        emit(as_json, data, [*lines, "market closed: no session on this date"])
        return
    if outcome.result is RunResult.NO_CHANGE:
        lines.append("no change")
    if row is not None:
        lines += _regime_lines(row)
    else:
        lines.append("Regime    not available")
    lines.append("Posture   not available")
    lines += [f"Notice    {n.code.value}: {n.text}" for n in outcome.notices]
    lines += [f"Section   {name}: {status}" for name, status in sections.items()]
    if outcome.revision is not None:
        lines.append(f"Revision  {outcome.revision}")
    if created is not None:
        lines.append(f"Written   {format_eastern(created)}")
    emit(as_json, data, lines)
    if outcome.result is RunResult.NO_CHANGE:
        return
    if outcome.regime is None or any(v in BAD_SECTION for v in sections.values()):
        raise typer.Exit(int(ExitCode.PARTIAL))


@contextmanager
def _read_store(config: MarketIntelConfig, app: AppContext) -> Iterator[IntelStore | None]:
    """Open the intel store read-only. None when there is no file. A busy store exits with 4."""
    path = Path(config.store.path)
    if not path.exists():
        yield None
        return
    try:
        store = IntelStore.open(path, writer=False, clock=app.clock)
    except StoreBusyError as exc:
        fail(ExitCode.LOCKED, f"intel store busy: {exc}")
    except StoreUnavailableError as exc:
        fail(ExitCode.FAILED, f"intel store not readable: {exc}")
    try:
        yield store
    finally:
        store.close()


@intel_app.command("regime")
def regime(
    ctx: typer.Context,
    date_: Annotated[
        str | None, typer.Option("--date", help="Data date, YYYY-MM-DD. Default: latest snapshot.")
    ] = None,
    history: Annotated[
        tuple[str, str] | None,
        typer.Option("--history", help="List the regime changes from FROM to TO."),
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Print the regime and its reasons, or the regime changes in a range (FR-025)."""
    app = get_context(ctx)
    config = load_intel_config(app)
    version = config_version(config)
    day = _parse_day(date_)
    with _read_store(config, app) as store:
        if history is not None:
            start, end = _parse_day(history[0]), _parse_day(history[1])
            if start is None or end is None or start > end:
                raise typer.BadParameter("--history needs FROM and TO, with FROM not after TO")
            changes = [] if store is None else repo.regime_changes(store, version, start, end)
            _report_history(changes, start, end, as_json)
            return
        if store is not None:
            found = day or repo.latest_snapshot_date(store, version)
            snap = None if found is None else repo.latest_snapshot(store, found, version)
        else:
            snap = None
        if snap is None:
            fail(
                ExitCode.PARTIAL, f"no snapshot for {day or 'any date'} of configuration {version}"
            )
        key = SnapshotKey(snap["data_date"], version, int(snap["revision"]))
        rows = repo.read_results(store, "regime", key) if store is not None else []
    if not rows:
        fail(ExitCode.PARTIAL, f"the snapshot of {key.data_date} has no regime")
    _report_regime(rows[0], key, snap, as_json)


def _report_history(changes: list[dict[str, Any]], start: date, end: date, as_json: bool) -> None:
    data = {
        "from": start,
        "to": end,
        "changes": [
            {"date": c["data_date"], "old": c["old_regime"], "new": c["new_regime"]}
            for c in changes
        ],
    }
    lines = [f"Regime changes {start} to {end}"]
    lines += [f"{c['data_date']}  {c['old_regime']} -> {c['new_regime']}" for c in changes]
    if not changes:
        lines.append("no regime change in this range")
    emit(as_json, data, lines)


def _report_regime(
    row: dict[str, Any], key: SnapshotKey, snap: dict[str, Any], as_json: bool
) -> None:
    reasons = row["reasons"]
    data = {
        "data_date": key.data_date,
        "revision": key.revision,
        "created_at": snap["created_at"],
        "regime": {k: row[k] for k in row if k not in ("data_date", "config_version")},
    }
    lines = [
        f"Data date {key.data_date}  revision {key.revision}",
        f"Written   {format_eastern(snap['created_at'])}",
        *_regime_lines(row),
        "Reasons",
    ]
    lines += [
        f"  {r['rule']}: value {r['value']}, limit {r['limit']}, "
        f"{'passed' if r['passed'] else 'not passed'}"
        for r in reasons
    ]
    lines.append("Inputs")
    lines += [f"  {k}: {v}" for k, v in row["inputs"].items()]
    emit(as_json, data, lines)


@intel_app.command("coverage")
def coverage(
    ctx: typer.Context,
    index: Annotated[
        str, typer.Option("--index", help="Index code: SP500, NDX or R1000.")
    ] = "SP500",
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Print, for each year, the share of point-in-time members that have bars (research R5)."""
    allowed = get_args(IndexCode)
    if index not in allowed:
        fail(ExitCode.USAGE, f"--index must be one of {', '.join(allowed)}, not {index!r}")
    app = get_context(ctx)
    this_year = app.clock.now().year
    years = range(this_year - app.config().history.daily_years, this_year + 1)
    rows = coverage_by_year(app.reader_factory(), index, list(years))
    data = {
        "index": index,
        "years": [
            {
                "year": r.year,
                "session": r.on,
                "members": r.members,
                "with_bars": r.with_bars,
                "coverage": r.coverage,
            }
            for r in rows
        ],
    }
    lines = [f"Coverage of {index}: year, session, members, with bars, share"]
    lines += [
        f"{r.year}  {r.on}  {r.members}  {r.with_bars}  {100 * r.coverage:.1f}%" for r in rows
    ]
    if as_json:
        emit(True, data, [])
    else:
        echo_out(lines)


@intel_app.command("view")
def view(
    ctx: typer.Context,
    port: Annotated[
        str | None, typer.Option("--port", help="The port of the view (1 to 65535).")
    ] = None,
) -> None:
    """Start the local read-only view and print its address (FR-061, FR-067).

    The command opens no store. The view opens the stores read-only, one read at a time.
    """
    app = get_context(ctx)
    config = load_intel_config(app)
    try:
        host, number = resolve_address(config.view, port)
    except ValueError as exc:
        fail(ExitCode.CONFIG, str(exc))
    address = f"http://{host}:{number}"
    echo_out([f"Local view at {address}", "Press Ctrl-C to stop."])
    launcher = app.view_launcher
    if launcher is None:
        # The child process reads the same configuration files.
        env = {
            **app.env,
            "STRIKELENS_CONFIG": str(app.config_path),
            "STRIKELENS_INTEL_CONFIG": str(intel_config_file(app)),
        }
        launcher = functools.partial(run_server, env={**os.environ, **env})
    code = launcher(start_command(host, number))
    if code != 0:
        raise typer.Exit(code)


# --- brief and schedule commands (T044) -------------------------------------------------------

brief_app = typer.Typer(help="The morning brief.", no_args_is_help=True)
intel_app.add_typer(brief_app, name="brief")
schedule_app = typer.Typer(help="The schedule loop.", no_args_is_help=True)
intel_app.add_typer(schedule_app, name="schedule")


def _store_opener(
    app: AppContext, config: MarketIntelConfig, busy: list[str], token: CancelToken | None = None
) -> Callable[[bool], AbstractContextManager[IntelStore]]:
    """``open_store(writer)``: a writer with the busy retries, or a reader with no retries."""
    path = Path(config.store.path)

    @contextmanager
    def open_store(writer: bool) -> Iterator[IntelStore]:
        if writer:
            try:
                store = open_with_retries(
                    lambda: IntelStore.open(path, writer=True, clock=app.clock),
                    config.schedule.busy_retry_seconds,
                    app.sleeper,
                    token,
                )
            except StoreBusyError as exc:
                busy.append(str(exc))
                raise
        else:
            store = IntelStore.open(path, writer=False, clock=app.clock)
        try:
            yield store
        finally:
            store.close()

    return open_store


def _analysis_runner(
    app: AppContext, config: MarketIntelConfig, busy: list[str]
) -> Callable[[date, CancelToken, RunTrigger], object]:
    def analysis(day: date, cancel: CancelToken, trigger: RunTrigger) -> object:
        deps = analyze_deps(app, config, busy, cancel)
        return run_analysis(deps, day, trigger=trigger, cancel=cancel)

    return analysis


def _calendar_reader_factory(app: AppContext) -> CalendarFactory:
    """A calendar-only reader. It needs no spec 001 store file, so a writer on that file does
    not stop it (FR-059)."""

    @contextmanager
    def factory() -> Iterator[SessionCalendar]:
        yield CalendarReader(app.get_calendar(), app.clock)

    return factory


def _brief_deps(app: AppContext, config: MarketIntelConfig, busy: list[str]) -> BriefDeps:
    analysis = _analysis_runner(app, config, busy)
    return BriefDeps(
        config=config,
        config_version=config_version(config),
        reader_factory=_calendar_reader_factory(app),
        open_store=_store_opener(app, config, busy),
        clock=app.clock,
        sleeper=app.sleeper,
        step_runner=app.step_runner,
        start_analysis=lambda day, cancel: analysis(day, cancel, RunTrigger.MANUAL),
        output_dir=Path(config.brief.output_dir),
    )


@brief_app.command("write")
def brief_write(
    ctx: typer.Context,
    day: Annotated[
        str | None, typer.Option("--day", help="Brief day, YYYY-MM-DD. Default: today (Eastern).")
    ] = None,
) -> None:
    """Write the brief of the day, or of DAY (FR-039 to FR-046a)."""
    app = get_context(ctx)
    config = load_intel_config(app)
    brief_day = _parse_day(day)
    busy: list[str] = []
    try:
        outcome = run_brief(_brief_deps(app, config, busy), brief_day, trigger=RunTrigger.MANUAL)
    except FutureBriefDayError as exc:
        fail(ExitCode.USAGE, f"no brief written: {exc}")
    except NoSnapshotError as exc:
        fail(ExitCode.FAILED, f"no brief written: {exc}")
    except StoreBusyError as exc:
        fail(ExitCode.LOCKED, f"intel store busy after the retries: {exc}")
    except Exception as exc:
        fail(ExitCode.FAILED, f"brief failed: {exc}")
    if outcome.result is RunResult.MARKET_CLOSED:
        echo_out([f"market closed: {outcome.brief_day} is not a session; no brief written"])
        return
    if outcome.content is not None:
        typer.echo(outcome.content.rstrip("\n"))
    if outcome.late or outcome.stale:
        raise typer.Exit(int(ExitCode.PARTIAL))


@brief_app.command("show")
def brief_show(
    ctx: typer.Context,
    day: Annotated[
        str | None, typer.Option("--day", help="Brief day, YYYY-MM-DD. Default: today (Eastern).")
    ] = None,
    version: Annotated[
        int | None, typer.Option("--version", help="Version number. Default: the latest.")
    ] = None,
) -> None:
    """Print the stored brief of the day exactly as it was written (FR-046a)."""
    app = get_context(ctx)
    config = load_intel_config(app)
    brief_day = _parse_day(day) or to_eastern(app.clock.now()).date()
    content: str | None = None
    with _read_store(config, app) as store:
        if store is not None:
            if version is None:
                row = repo.latest_brief(store, brief_day)
            else:
                rows = store.query(
                    "SELECT content FROM brief WHERE brief_day = ? AND version = ?",
                    [brief_day, version],
                )
                row = {"content": rows[0][0]} if rows else None
            content = None if row is None else str(row["content"])
    if content is None:
        what = f"version {version} of the brief" if version is not None else "the brief"
        fail(ExitCode.PARTIAL, f"no stored brief: {what} of {brief_day} does not exist")
    typer.echo(content.rstrip("\n"))


@schedule_app.command("run")
def schedule_run(ctx: typer.Context) -> None:
    """Run the schedule loop: the after-close job and the brief job (FR-052 to FR-060)."""
    app = get_context(ctx)
    config = load_intel_config(app)
    busy: list[str] = []
    sources = app.config().sources
    if sources.alpaca is None:
        fail(
            ExitCode.CONFIG,
            "configuration error: sources.alpaca is not set, so the after-close delay is unknown",
        )
    delay = sources.alpaca.min_delay_minutes
    analysis = _analysis_runner(app, config, busy)
    brief_deps = _brief_deps(app, config, busy)

    def marketdata_refresh(cancel: CancelToken) -> object:
        # A locked store exits with typer.Exit in ``writer_store``: the step fails.
        try:
            report = data_cli.run_daily_refresh(app, lambda: cancel.cancelled)
        except data_cli.RefreshCancelledError as exc:
            raise StepCancelled(str(exc)) from exc
        if report.result == "failed":
            raise RuntimeError(report.error or "the market data refresh failed")
        return report

    deps = ScheduleDeps(
        config=config,
        config_version=config_version(config),
        reader_factory=_calendar_reader_factory(app),
        store_path=Path(config.store.path),
        open_store=_store_opener(app, config, busy),
        clock=app.clock,
        sleeper=app.sleeper,
        step_runner=app.step_runner,
        after_close_delay=timedelta(minutes=delay),
        marketdata_refresh=marketdata_refresh,
        sources_refresh=lambda cancel: None,  # T057 fills this step
        analysis=analysis,
        brief=lambda day, trigger: run_brief(brief_deps, day, trigger=trigger),
        echo=typer.echo,
        max_checks=app.max_checks,
    )
    echo_out(["Schedule loop started. Press Ctrl-C to stop."])
    try:
        run_schedule(deps)
    except KeyboardInterrupt:
        echo_out(["Schedule loop stopped."])
