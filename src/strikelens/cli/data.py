"""``strikelens data ...`` commands (contracts/cli.md). Commands are added by user story."""

from __future__ import annotations

import typer

from strikelens.cli.context import ExitCode, fail, get_context

data_app = typer.Typer(help="Market data commands.", no_args_is_help=True)


@data_app.command("refresh")
def refresh(ctx: typer.Context) -> None:
    """Add new sessions and corporate actions (FR-017). Implemented in US4 (T075)."""
    get_context(ctx).config()  # the configuration check comes first (TC-004)
    fail(ExitCode.FAILED, "refresh is not implemented yet (tasks T072 to T075)")
