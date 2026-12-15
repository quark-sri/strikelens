"""The ``strikelens`` command (contracts/cli.md)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from typer._click.exceptions import UsageError  # typer vendors click

from strikelens.cli.context import AppContext
from strikelens.cli.data import data_app

# contracts/cli.md: a usage error (a bad option or a missing argument) exits with code 64.
UsageError.exit_code = 64

app = typer.Typer(
    name="strikelens",
    help="StrikeLens: personal US stock research. Not investment advice.",
    no_args_is_help=True,
    add_completion=False,
)
app.add_typer(data_app, name="data")


@app.callback()
def main(
    ctx: typer.Context,
    config: Annotated[
        Path,
        typer.Option(
            "--config", envvar="STRIKELENS_CONFIG", help="The configuration file.", dir_okay=False
        ),
    ] = Path("config/marketdata.yaml"),
    log_dir: Annotated[
        Path, typer.Option("--log-dir", envvar="STRIKELENS_LOG_DIR", help="The log folder.")
    ] = Path("logs"),
) -> None:
    ctx.obj = AppContext(config_path=config, log_dir=log_dir)


def run() -> None:  # pragma: no cover - console entry
    app()
