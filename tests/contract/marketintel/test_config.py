"""Configuration through the CLI and the example file (tasks T010; features/config.feature)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.marketintel.steps.config_steps import *  # noqa: F403


@scenario(
    "002-market-intelligence/features/config.feature",
    "A command with a bad configuration exits 3",
)
def test_bad_configuration_exits_3() -> None:
    """TC-141"""


@scenario(
    "002-market-intelligence/features/config.feature",
    "The example configuration equals the spec defaults",
)
def test_example_equals_defaults() -> None:
    """TC-142"""
