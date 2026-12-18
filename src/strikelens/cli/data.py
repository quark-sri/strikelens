"""``strikelens data ...`` commands (contracts/cli.md)."""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any

import typer

from strikelens.cli.context import AppContext, ExitCode, emit, fail, get_context
from strikelens.cli.wiring import Sources
from strikelens.config.marketdata import config_version
from strikelens.core.logging import bind_run, get_logger, unbind_run
from strikelens.core.timeutil import format_eastern, to_eastern
from strikelens.marketdata.adapters.factory import make_membership_sources
from strikelens.marketdata.domain import InvalidRequestError
from strikelens.marketdata.ingest.backfill import (
    BackfillReport,
    IngestContext,
    ResumeConfigChangedError,
    last_closed_session,
    run_backfill,
)
from strikelens.marketdata.ingest.intraday import IntradayReport, run_intraday_refresh
from strikelens.marketdata.ingest.membership import run_membership_refresh
from strikelens.marketdata.ingest.refresh import RefreshReport, run_refresh
from strikelens.marketdata.ingest.run_checks import CheckScope, run_checks
from strikelens.marketdata.quality.quarantine import Quarantine
from strikelens.marketdata.status import (
    last_runs,
    status_lines,
    summary_counts,
    summary_lines,
    summary_rows,
    symbol_status,
)
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository, RunResult

data_app = typer.Typer(help="Market data commands.", no_args_is_help=True)
log = get_logger(__name__)

RESULT_EXIT = {
    "succeeded": ExitCode.OK,
    "no_new_data": ExitCode.OK,
    "market_closed": ExitCode.OK,
    "nothing_to_resume": ExitCode.OK,
    "partial": ExitCode.PARTIAL,
    "failed": ExitCode.FAILED,
}


def _ingest_context(app: AppContext, store: Store, sources: Sources) -> IngestContext:
    config = app.config()
    return IngestContext(
        repo=Repository(store),
        config=config,
        config_version=config_version(config),
        calendar=app.get_calendar(),
        clock=app.clock,
        primary=sources.primary,
        fallback=sources.fallback,
        actions=sources.actions,
        fallback_actions=sources.fallback_actions,
        assets=sources.assets,
    )


class RefreshCancelledError(Exception):
    """The caller asked to stop the daily refresh before or after the store work."""


def run_daily_refresh(
    app: AppContext, is_cancelled: Callable[[], bool] | None = None
) -> RefreshReport:
    """Run the daily refresh in one writer store session (FR-017 to FR-021d).

    ``is_cancelled`` is checked before the writer store opens and after the refresh. The
    refresh has no hook between its batches. Raises ``RefreshCancelledError`` when it is true.
    """

    def check() -> None:
        if is_cancelled is not None and is_cancelled():
            raise RefreshCancelledError("the daily refresh was cancelled")

    sources = app.sources()
    check()
    with app.writer_store() as store:
        report = run_refresh(_ingest_context(app, store, sources))
    check()
    return report


def _report(
    job: str, report: BackfillReport | RefreshReport | IntradayReport, as_json: bool
) -> None:
    """Log and print the run summary of an ingest job (contracts/cli.md)."""
    if report.run_id:
        bind_run(report.run_id)
    log.info(f"{job}_finished", result=report.result, counts=report.counts)
    unbind_run()
    if report.result == "nothing_to_resume":
        emit(as_json, {"result": report.result}, ["nothing to resume"])
        return
    lines = [f"Run      {report.run_id}", f"Result   {report.result}"]
    if report.result == "market_closed":
        lines.append("market closed: no session to fetch")
    elif report.result == "no_new_data":
        lines.append("no new data")
    lines += [f"{k:<14}{v}" for k, v in report.counts.items()]
    if report.error:
        lines.append(f"Error    {report.error}")
    data = {
        "run_id": report.run_id,
        "result": report.result,
        "counts": report.counts,
        "data_date": getattr(report, "data_date", None),
        "error": report.error,
    }
    emit(as_json, data, lines)


def calendar_lines(entries: list[dict[str, Any]]) -> list[str]:
    lines = ["Date        Open ET  Close ET  Open UTC  Close UTC"]
    lines += [
        f"{e['date']}  {e['open_et']}    {e['close_et']}     {e['open_utc']}     {e['close_utc']}"
        + ("  early close" if e["early_close"] else "")
        for e in entries
    ]
    return lines


def quarantine_lines(items: list[dict[str, Any]]) -> list[str]:
    return [
        f"{i['item_id']:>5}  {i['symbol'] or '-':<8} {i['status']:<9} {i['severity']:<10} "
        f"{i['reason']}  {json.dumps(i['target_key'])}  found {format_eastern(i['found_at'])}"
        for i in items
    ] or ["no items"]


def _parse_day(value: str | None) -> date | None:
    if value is None:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise typer.BadParameter(f"{value!r} is not a date (YYYY-MM-DD)") from None


@data_app.command("backfill")
def backfill(
    ctx: typer.Context,
    symbols: Annotated[
        str | None, typer.Option("--symbols", help="Comma-separated tickers.")
    ] = None,
    from_: Annotated[str | None, typer.Option("--from", help="First date, YYYY-MM-DD.")] = None,
    resume: Annotated[
        bool, typer.Option("--resume", help="Continue the stopped backfill.")
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Load the daily history window for the universe or the given symbols (FR-016)."""
    start = _parse_day(from_)
    app = get_context(ctx)
    app.config()
    sources = app.sources()
    with app.writer_store() as store:
        ingest = _ingest_context(app, store, sources)
        tickers = [s.strip().upper() for s in symbols.split(",") if s.strip()] if symbols else None
        try:
            report = run_backfill(ingest, symbols=tickers, start=start, resume=resume)
        except ResumeConfigChangedError as exc:
            fail(ExitCode.CONFIG, f"configuration error: {exc}")
    _report("backfill", report, as_json)
    raise typer.Exit(int(RESULT_EXIT[report.result]))


@data_app.command("calendar")
def calendar(
    ctx: typer.Context,
    from_: Annotated[str | None, typer.Option("--from", help="First date, YYYY-MM-DD.")] = None,
    to: Annotated[str | None, typer.Option("--to", help="Last date, YYYY-MM-DD.")] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Print the XNYS sessions with open and close times in ET and UTC (FR-010, FR-012)."""
    app = get_context(ctx)
    today = to_eastern(app.clock.now()).date()
    start = _parse_day(from_) or today
    end = _parse_day(to) or start + timedelta(days=14)
    if start > end:
        raise typer.BadParameter(f"--from {start} is after --to {end}")
    sessions = app.get_calendar().sessions(start, end)
    entries = [
        {
            "date": s.day.isoformat(),
            "open_et": to_eastern(s.open_utc).strftime("%H:%M"),
            "close_et": to_eastern(s.close_utc).strftime("%H:%M"),
            "open_utc": s.open_utc.strftime("%H:%M"),
            "close_utc": s.close_utc.strftime("%H:%M"),
            "early_close": s.early_close,
        }
        for s in sessions
    ]
    emit(as_json, {"sessions": entries}, calendar_lines(entries))


@data_app.command("refresh")
def refresh(
    ctx: typer.Context,
    intraday: Annotated[
        bool, typer.Option("--intraday", help="Refresh the 5-minute and 1-hour watchlist bars.")
    ] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Add new sessions and corporate actions after the close (FR-017 to FR-021d). With
    --intraday, refresh the intraday bars of the watchlist only (FR-009)."""
    app = get_context(ctx)
    config = app.config()  # the configuration check comes first (TC-004)
    sources = app.sources()
    if intraday:
        if sources.intraday is None:
            fail(ExitCode.CONFIG, "configuration error: no intraday source is configured")
        with app.writer_store() as store:
            report = run_intraday_refresh(
                Repository(store),
                sources.intraday,
                app.get_calendar(),
                app.clock.now(),
                watchlist=config.universe.watchlist,
                intraday_days=config.history.intraday_days,
                recheck_sessions=config.refresh.recheck_sessions,
                config_version=config_version(config),
            )
        _report("intraday_refresh", report, as_json)
        raise typer.Exit(int(RESULT_EXIT[report.result]))
    daily = run_daily_refresh(app)
    _report("refresh", daily, as_json)
    raise typer.Exit(int(RESULT_EXIT[daily.result]))


@data_app.command("status")
def status(
    ctx: typer.Context,
    symbol: Annotated[str, typer.Argument(help="The ticker.")],
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Show the data status of one symbol (FR-030). An untracked symbol exits with 0."""
    app = get_context(ctx)
    app.config()
    with app.reader_store() as store:
        found = symbol_status(Repository(store), symbol, to_eastern(app.clock.now()).date())
    if found is None:
        text = f"{symbol.upper()} is not tracked"
        emit(as_json, {"symbol": symbol.upper(), "tracked": False, "message": text}, [text])
        return
    emit(as_json, found.to_json() | {"tracked": True}, status_lines(found))


@data_app.command("summary")
def summary(
    ctx: typer.Context,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Show the universe summary and the last run of each type (FR-031)."""
    app = get_context(ctx)
    app.config()
    now = app.clock.now()
    last_closed = last_closed_session(app.get_calendar(), now)
    with app.reader_store() as store:
        repo = Repository(store)
        counts = summary_counts(summary_rows(repo, to_eastern(now).date()), last_closed)
        runs = last_runs(repo)
    data = {"last_closed_session": last_closed, "counts": counts, "last_runs": runs}
    emit(as_json, data, summary_lines(counts, runs))


membership_app = typer.Typer(help="Index membership.", no_args_is_help=True)
data_app.add_typer(membership_app, name="membership")


@membership_app.command("refresh")
def membership_refresh(
    ctx: typer.Context,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Load the index change lists and take a Russell 1000 snapshot (FR-013a, FR-013b)."""
    app = get_context(ctx)
    config = app.config()
    if not config.membership:
        fail(ExitCode.CONFIG, "configuration error: no membership sources are configured")
    sources = make_membership_sources(config, app.clock)
    with app.writer_store() as store:
        report = run_membership_refresh(
            Repository(store),
            config,
            config_version(config),
            app.get_calendar(),
            app.clock,
            sources,
        )
    bind_run(report.run_id)
    log.info("membership_finished", result=report.result, changed=report.changed)
    unbind_run()
    lines = [f"Run      {report.run_id}", f"Result   {report.result}"]
    lines += [f"{k:<8}{'changed' if v else 'no change'}" for k, v in report.changed.items()]
    lines += [f"Warning  {w}" for w in report.warnings]
    if report.error:
        lines.append(f"Error    {report.error}")
    data = {
        "run_id": report.run_id,
        "result": report.result,
        "changed": report.changed,
        "warnings": report.warnings,
        "error": report.error,
    }
    emit(as_json, data, lines)
    raise typer.Exit(int(RESULT_EXIT[report.result]))


# --- quality checks and quarantine (FR-024, FR-029) ---------------------------------------------


def _user(app: AppContext) -> str:
    """The owner name from the environment (contracts/cli.md)."""
    return app.env.get("STRIKELENS_USER") or app.env.get("USER") or "unknown"


@data_app.command("check")
def check(
    ctx: typer.Context,
    symbols: Annotated[
        str | None, typer.Option("--symbols", help="Comma-separated tickers.")
    ] = None,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """Run the quality checks again on stored data (FR-024). It calls no vendor."""
    app = get_context(ctx)
    config = app.config()
    calendar = app.get_calendar()
    with app.writer_store() as store:
        repo = Repository(store)
        run_id = repo.start_run("quality", config_version(config))
        bind_run(run_id)
        counts = dict.fromkeys(("added", "changed", "quarantined", "gaps"), 0)
        last = last_closed_session(calendar, app.clock.now())
        wanted = {s.strip().upper() for s in symbols.split(",")} if symbols else None
        with store.transaction():
            for security in repo.securities():
                ticker = repo.ticker_of(security.sid)
                if ticker is None or (wanted is not None and ticker not in wanted):
                    continue
                first_row = store.one(
                    "SELECT min(session_date) FROM daily_bar WHERE sid = ?", [security.sid]
                )
                if first_row is None or first_row[0] is None:
                    continue
                sessions = [s.day for s in calendar.sessions(first_row[0], last)]
                run_checks(
                    repo,
                    config,
                    CheckScope(run_id, {ticker: security.sid}, sessions, large_moves=False),
                    counts,
                )
        result: RunResult = "partial" if counts["gaps"] or counts["quarantined"] else "succeeded"
        repo.finish_run(run_id, result, counts=counts, data_date=last)
    log.info("check_finished", result=result, counts=counts)
    unbind_run()
    lines = [f"Run      {run_id}", f"Result   {result}"]
    lines += [f"{k:<14}{v}" for k, v in counts.items()]
    emit(as_json, {"run_id": run_id, "result": result, "counts": counts}, lines)
    raise typer.Exit(int(RESULT_EXIT[result]))


quarantine_app = typer.Typer(help="Quality items and owner decisions.", no_args_is_help=True)
data_app.add_typer(quarantine_app, name="quarantine")


@quarantine_app.command("list")
def quarantine_list(
    ctx: typer.Context,
    open_only: Annotated[bool, typer.Option("--open", help="Only open items.")] = False,
    as_json: Annotated[bool, typer.Option("--json", help="Print JSON.")] = False,
) -> None:
    """List quality items with their check, reason and values."""
    app = get_context(ctx)
    app.config()
    with app.writer_store() as store:
        repo = Repository(store)
        items = [
            {
                "item_id": i["item_id"],
                "symbol": repo.ticker_of(int(i["sid"])) if i["sid"] is not None else None,
                "target": i["target"],
                "target_key": i["target_key"],
                "check": i["check_name"],
                "severity": i["severity"],
                "reason": i["reason"],
                "values": i["values"],
                "status": i["status"],
                "found_at": i["found_at"],
            }
            for i in repo.items(open_only=open_only)
        ]
    emit(as_json, {"items": items}, quarantine_lines(items))


@quarantine_app.command("accept")
def quarantine_accept(
    ctx: typer.Context,
    item_id: Annotated[int, typer.Argument(help="The item ID.")],
    note: Annotated[str, typer.Option("--note", help="Why the data is right.")],
) -> None:
    """Accept a quarantined record (FR-029). The note is required."""
    app = get_context(ctx)
    app.config()
    with app.writer_store() as store:
        try:
            Quarantine(Repository(store)).accept(item_id, user=_user(app), note=note)
        except InvalidRequestError as exc:
            fail(ExitCode.FAILED, f"accept failed: {exc}")
    emit(False, {}, [f"item {item_id} accepted by {_user(app)}"])


@quarantine_app.command("replace")
def quarantine_replace(
    ctx: typer.Context,
    item_id: Annotated[int, typer.Argument(help="The item ID.")],
    file: Annotated[
        Path,
        typer.Option(
            "--file", exists=True, dir_okay=False, help="JSON with open, high, low, close, volume."
        ),
    ],
    note: Annotated[str, typer.Option("--note", help="Where the corrected values come from.")],
) -> None:
    """Replace a quarantined bar with corrected values (FR-029). The old values are kept."""
    try:
        data = json.loads(file.read_text(encoding="utf-8"), parse_float=Decimal)
        prices = tuple(Decimal(str(data[k])) for k in ("open", "high", "low", "close"))
        volume = int(data["volume"])
    except (ValueError, KeyError) as exc:
        raise typer.BadParameter(f"{file} must hold open, high, low, close and volume") from exc
    app = get_context(ctx)
    app.config()
    with app.writer_store() as store:
        try:
            Quarantine(Repository(store)).replace(
                item_id,
                user=_user(app),
                note=note,
                prices=prices,  # type: ignore[arg-type]
                volume=volume,
            )
        except InvalidRequestError as exc:
            fail(ExitCode.FAILED, f"replace failed: {exc}")
    emit(False, {}, [f"item {item_id} replaced by {_user(app)}"])
