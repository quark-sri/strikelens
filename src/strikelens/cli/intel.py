"""``strikelens intel ...`` commands (specs/002 contracts/cli.md)."""

from __future__ import annotations

from pathlib import Path

import typer

from strikelens.cli.context import AppContext, ExitCode, fail, get_context
from strikelens.config.marketdata import ConfigError
from strikelens.config.marketintel import (
    MarketIntelConfig,
    intel_config_path,
    load_config,
)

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


@intel_app.command("analyze")
def analyze(ctx: typer.Context) -> None:
    """Run the daily analysis (not built yet: tasks T028)."""
    load_intel_config(get_context(ctx))
    fail(ExitCode.FAILED, "intel analyze is not built yet")
