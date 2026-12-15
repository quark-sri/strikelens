"""Refresh and resume through the CLI (tasks T069; features/refresh.feature).

TC-093, TC-165, TC-166, TC-167.
"""

from __future__ import annotations

from pytest_bdd import scenarios

from tests.contract.steps.common_steps import *  # noqa: F403
from tests.contract.steps.refresh_steps import *  # noqa: F403

scenarios("001-market-data-platform/features/refresh.feature")
