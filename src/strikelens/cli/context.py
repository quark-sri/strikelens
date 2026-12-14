"""Shared state of one CLI call: configuration, exit codes and output."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path
from typing import Any, NoReturn

import typer

from strikelens.cli.report import render_text
from strikelens.config.marketdata import ConfigError, MarketDataConfig, load_config
from strikelens.core.clock import Clock, SystemClock
from strikelens.core.logging import configure_logging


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
