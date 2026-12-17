"""Vendor ports (tasks T034; features/adapters.feature)."""

from __future__ import annotations

from pytest_bdd import scenarios

from tests.contract.steps.adapters_steps import *  # noqa: F403

scenarios("001-market-data-platform/features/adapters.feature")
