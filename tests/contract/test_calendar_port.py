"""The fake calendar acts like the real calendar (tasks T015; features/calendar.feature)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.steps.calendar_steps import *  # noqa: F403


@scenario("calendar.feature", "The fake calendar acts like the real calendar")
def test_fake_calendar_acts_like_real() -> None:
    """TC-155."""
