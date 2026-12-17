"""Shared state of one CLI call: configuration, exit codes and output."""

from __future__ import annotations

import functools
import json
import os
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import Any, NoReturn

import typer

from strikelens.cli.report import render_text
from strikelens.cli.wiring import Sources, calendar_for, real_sources
from strikelens.config.marketdata import ConfigError, MarketDataConfig, load_config
from strikelens.core.clock import Clock, SystemClock
from strikelens.core.logging import configure_logging
from strikelens.marketdata.api import open_reader
from strikelens.marketdata.domain import StoreUnavailableError
from strikelens.marketdata.ports import TradingCalendar
from strikelens.marketdata.store.db import Store, StoreLockedError
from strikelens.marketintel.ports import MarketReaderFactory, Sleeper, StepRunner
from strikelens.marketintel.runtime import RealSleeper, ThreadStepRunner
from strikelens.view.server import ServerLauncher


class ExitCode(IntEnum):
    """contracts/cli.md exit codes."""

    OK = 0
    PARTIAL = 1
    FAILED = 2
    CONFIG = 3
    LOCKED = 4
    USAGE = 64


@dataclass
class AppContext:
    config_path: Path
    log_dir: Path
    clock: Clock = field(default_factory=SystemClock)
    env: Mapping[str, str] = field(default_factory=lambda: dict(os.environ))
    # Tests set these to fakes through ``context_hook``.
    calendar: TradingCalendar | None = None
    sources_factory: Callable[[AppContext], Sources] | None = None
    # Spec 002 (intel commands). Tests give fakes. ``max_checks`` stops the schedule loop.
    intel_config_file: Path | None = None
    sleeper: Sleeper = field(default_factory=RealSleeper)
    step_runner: StepRunner = field(default_factory=ThreadStepRunner)
    max_checks: int | None = None
    # The server launcher of ``intel view``. None: start the real server.
    view_launcher: ServerLauncher | None = None
    _config: MarketDataConfig | None = None

    def config(self) -> MarketDataConfig:
        """Load and check the configuration first. A bad value exits with code 3."""
        if self._config is None:
            try:
                self._config = load_config(self.config_path)
            except ConfigError as exc:
                fail(ExitCode.CONFIG, f"configuration error: {exc}")
            configure_logging(self.log_dir)
        return self._config

    def get_calendar(self) -> TradingCalendar:
        if self.calendar is None:
            self.calendar = calendar_for(self.config())
        return self.calendar

    def sources(self) -> Sources:
        """The vendor sources. A missing secret exits with code 3."""
        if self.sources_factory is not None:
            return self.sources_factory(self)
        try:
            return real_sources(self.config(), dict(self.env), self.clock, self.get_calendar())
        except ConfigError as exc:
            fail(ExitCode.CONFIG, f"configuration error: {exc}")

    def reader_factory(self) -> MarketReaderFactory:
        """A factory of spec 001 readers. It uses the CLI configuration and the context clock."""
        return functools.partial(open_reader, Path(self.config().store.path), clock=self.clock)

    @contextmanager
    def writer_store(self) -> Iterator[Store]:
        """Open the store for writing. When another job holds the lock, exit with code 4."""
        try:
            store = Store.open(Path(self.config().store.path), writer=True, clock=self.clock)
        except StoreLockedError as exc:
            fail(ExitCode.LOCKED, f"store locked: {exc}")
        try:
            yield store
        finally:
            store.close()

    @contextmanager
    def reader_store(self) -> Iterator[Store]:
        """Open the store for reading. With no database file, the store is empty."""
        path = Path(self.config().store.path)
        if not path.exists():
            store = Store.empty(self.clock)
        else:
            try:
                store = Store.open(path, writer=False, clock=self.clock)
            except StoreUnavailableError as exc:
                fail(ExitCode.LOCKED, f"store not readable: {exc}")
        try:
            yield store
        finally:
            store.close()


# Tests replace this hook to give the CLI a fake clock, fake sources or a test environment.
context_hook: Callable[[AppContext], None] | None = None


def get_context(ctx: typer.Context) -> AppContext:
    app_ctx: AppContext = ctx.find_root().obj
    if context_hook is not None:
        context_hook(app_ctx)
    return app_ctx


def fail(code: ExitCode, message: str) -> NoReturn:
    typer.echo(message, err=True)
    raise typer.Exit(int(code))


def emit(as_json: bool, data: Mapping[str, Any], lines: Iterable[str]) -> None:
    """Print a report: one JSON object with ``--json``, else text with the disclaimer."""
    if as_json:
        typer.echo(json.dumps(data, default=str, sort_keys=True, indent=2))
    else:
        typer.echo(render_text(lines), nl=False)


def echo_out(lines: Iterable[str]) -> None:
    """Print a text report. The last line is the disclaimer."""
    typer.echo(render_text(lines), nl=False)
