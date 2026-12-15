"""The calendar CLI (tasks T048; features/calendar.feature TC-080)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.steps.calendar_steps import *  # noqa: F403
from tests.contract.steps.common_steps import *  # noqa: F403


@scenario(
    "001-market-data-platform/features/calendar.feature",
    "The calendar CLI shows ET and UTC and marks early closes",
)
def test_calendar_cli() -> None:
    """TC-080."""
