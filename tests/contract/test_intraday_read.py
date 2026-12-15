"""Intraday reads (tasks T093; features/intraday.feature TC-135)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.steps.intraday_steps import *  # noqa: F403
from tests.contract.steps.read_api_steps import *  # noqa: F403


@scenario(
    "001-market-data-platform/features/intraday.feature",
    "Intraday reads need an adjustment and apply splits",
)
def test_intraday_read_adjustment() -> None:
    """TC-135."""
