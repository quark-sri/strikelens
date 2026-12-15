"""Stale flag and as-of reads (tasks T070; features/read-api.feature)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.steps.read_api_steps import *  # noqa: F403

FEATURE = "001-market-data-platform/features/read-api.feature"


@scenario(FEATURE, "After a failed refresh, the answer has a stale flag and still has data")
def test_stale_flag_after_failed_refresh() -> None:
    """TC-103."""


@scenario(FEATURE, "The stale flag names only the symbols that are old")
def test_stale_flag_names_old_symbols() -> None:
    """TC-194."""


@scenario(FEATURE, "An as-of read returns only what was known at that time")
def test_as_of_read() -> None:
    """TC-104."""


@scenario(FEATURE, "Corporate actions as of a past time")
def test_actions_as_of() -> None:
    """TC-168."""
