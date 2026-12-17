"""The ``strikelens`` command (contracts/cli.md)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from typer._click.exceptions import UsageError  # typer vendors click

from strikelens.cli.context import AppContext
from strikelens.cli.data import data_app
from strikelens.cli.intel import intel_app

# contracts/cli.md: a usage error (a bad option or a missing argument) exits with code 64.
UsageError.exit_code = 64

app = typer.Typer(
    name="strikelens",
    help="StrikeLens: personal US stock research. Not investment advice.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(data_app, name="data")
app.add_typer(intel_app, name="intel")


@app.callback()
def main(
    ctx: typer.Context,
    config: Annotated[
        Path,
        typer.Option(
            "--config", envvar="STRIKELENS_CONFIG", help="The configuration file.", dir_okay=False
        ),
    ] = Path("config/marketdata.yaml"),
    intel_config: Annotated[
        Path | None,
        typer.Option(
            "--intel-config",
            envvar="STRIKELENS_INTEL_CONFIG",
            help="The market intelligence configuration file (default config/marketintel.yaml).",
            dir_okay=False,
        ),
    ] = None,
    log_dir: Annotated[
        Path, typer.Option("--log-dir", envvar="STRIKELENS_LOG_DIR", help="The log folder.")
    ] = Path("logs"),
) -> None:
    ctx.obj = AppContext(config_path=config, log_dir=log_dir, intel_config_file=intel_config)


def run() -> None:  # pragma: no cover - console entry
    app()
