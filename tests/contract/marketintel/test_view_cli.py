"""The view command (tasks T091; features/view.feature, TC-185)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.marketintel.steps.view_steps import *  # noqa: F403


@scenario(
    "002-market-intelligence/features/view.feature",
    "The view command starts the view on the configured address",
)
def test_view_command_starts_the_view() -> None:
    """TC-185"""
