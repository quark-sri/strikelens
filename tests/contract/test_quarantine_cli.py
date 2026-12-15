"""Quarantine and check through the CLI (tasks T056; features/quarantine.feature).

TC-089, TC-170, TC-172.
"""

from __future__ import annotations

from pytest_bdd import scenarios

from tests.contract.steps.common_steps import *  # noqa: F403
from tests.contract.steps.quarantine_steps import *  # noqa: F403

scenarios("001-market-data-platform/features/quarantine.feature")
