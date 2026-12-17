"""Configuration through the CLI (tasks T011; features/config.feature)."""

from __future__ import annotations

from pytest_bdd import scenarios

from tests.contract.steps.common_steps import *  # noqa: F403

scenarios("001-market-data-platform/features/config.feature")
