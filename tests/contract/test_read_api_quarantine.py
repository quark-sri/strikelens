"""Quarantine in reads (tasks T057; features/read-api.feature TC-100, TC-169)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.steps.read_api_steps import *  # noqa: F403

FEATURE = "001-market-data-platform/features/read-api.feature"


@scenario(FEATURE, "A quarantined bar is not returned and the caller is told")
def test_quarantined_bar_not_returned() -> None:
    """TC-100."""


@scenario(FEATURE, "A bar that the owner accepted later is hidden in earlier as-of reads")
def test_owner_decision_as_of() -> None:
    """TC-169."""
