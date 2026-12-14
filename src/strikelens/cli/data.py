"""``strikelens data ...`` commands (contracts/cli.md)."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

import typer

from strikelens.cli.context import ExitCode, emit, fail, get_context
from strikelens.config.marketdata import config_version
from strikelens.core.logging import bind_run, get_logger, unbind_run
from strikelens.core.timeutil import to_eastern
from strikelens.marketdata.ingest.backfill import (
    IngestContext,
    ResumeConfigChangedError,
    run_backfill,
)
from strikelens.marketdata.store.repositories import Repository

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
    config = app.config()
    sources = app.sources()
    with app.writer_store() as store:
        ingest = IngestContext(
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
        tickers = [s.strip().upper() for s in symbols.split(",") if s.strip()] if symbols else None
        try:
            report = run_backfill(ingest, symbols=tickers, start=start, resume=resume)
        except ResumeConfigChangedError as exc:
            fail(ExitCode.CONFIG, f"configuration error: {exc}")
    if report.run_id:
        bind_run(report.run_id)
    log.info("backfill_finished", result=report.result, counts=report.counts)
    unbind_run()
    if report.result == "nothing_to_resume":
        emit(as_json, {"result": report.result}, ["nothing to resume"])
    else:
        lines = [f"Run      {report.run_id}", f"Result   {report.result}"]
        lines += [f"{k:<14}{v}" for k, v in report.counts.items()]
        if report.error:
            lines.append(f"Error    {report.error}")
        data = {
            "run_id": report.run_id,
            "result": report.result,
            "counts": report.counts,
            "data_date": report.data_date,
            "error": report.error,
        }
        emit(as_json, data, lines)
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
    lines = ["Date        Open ET  Close ET  Open UTC  Close UTC"]
    lines += [
        f"{e['date']}  {e['open_et']}    {e['close_et']}     {e['open_utc']}     {e['close_utc']}"
        + ("  early close" if e["early_close"] else "")
        for e in entries
    ]
    emit(as_json, {"sessions": entries}, lines)


@data_app.command("refresh")
def refresh(ctx: typer.Context) -> None:
    """Add new sessions and corporate actions (FR-017). Implemented in US4 (T075)."""
    get_context(ctx).config()  # the configuration check comes first (TC-004)
    fail(ExitCode.FAILED, "refresh is not implemented yet (tasks T072 to T075)")
