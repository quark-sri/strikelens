"""The schedule command (tasks T039; features/schedule.feature, TC-139)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.marketintel.steps.schedule_steps import *  # noqa: F403


@scenario(
    "002-market-intelligence/features/schedule.feature",
    "The schedule command shows the next job in Eastern time",
)
def test_schedule_command_shows_the_next_job() -> None:
    """TC-139"""
