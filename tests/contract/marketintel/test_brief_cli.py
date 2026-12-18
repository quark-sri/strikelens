"""The brief commands (tasks T036; features/brief.feature, TC-090 and TC-091)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.marketintel.steps.brief_steps import *  # noqa: F403


@scenario(
    "002-market-intelligence/features/brief.feature",
    "A past brief is shown as it was written",
)
def test_past_brief_is_shown_as_written() -> None:
    """TC-090"""


@scenario(
    "002-market-intelligence/features/brief.feature",
    "The brief write command exit codes",
)
def test_brief_write_exit_codes() -> None:
    """TC-091"""
