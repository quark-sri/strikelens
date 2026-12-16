"""The coverage command (tasks T031; features/boundaries.feature, TC-153)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.marketintel.steps.boundaries_steps import *  # noqa: F403


@scenario(
    "002-market-intelligence/features/boundaries.feature",
    "The coverage command shows the coverage of each year",
)
def test_coverage_command_shows_each_year() -> None:
    """TC-153"""
