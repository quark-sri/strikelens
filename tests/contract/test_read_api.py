"""Read API (tasks T038; features/read-api.feature). TC-101 is bound when all functions exist."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.steps.read_api_steps import *  # noqa: F403

FEATURE = "001-market-data-platform/features/read-api.feature"


@scenario(FEATURE, "The read API has all its functions and never calls a vendor")
def test_read_api_functions() -> None:
    """TC-101."""


@scenario(FEATURE, "A read with no adjustment is rejected and the error names the allowed values")
def test_no_adjustment() -> None:
    """TC-102."""


@scenario(FEATURE, "The result names the adjustment that was asked for")
def test_result_names_adjustment() -> None:
    """TC-192."""


@scenario(FEATURE, "A plain string adjustment is accepted")
def test_plain_string() -> None:
    """TC-193."""


@scenario(FEATURE, "An unknown symbol gives a notice, not an error")
def test_unknown_symbol() -> None:
    """TC-191."""


@scenario(FEATURE, "A short reader closes the store at the end of its block")
def test_open_reader_closes() -> None:
    """TC-198."""
