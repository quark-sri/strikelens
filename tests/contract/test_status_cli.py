"""Status and summary through the CLI (tasks T087; features/status.feature).

TC-120, TC-121, TC-122, TC-123, TC-182.
"""

from __future__ import annotations

from pytest_bdd import scenarios

from tests.contract.steps.common_steps import *  # noqa: F403
from tests.contract.steps.status_steps import *  # noqa: F403

scenarios("001-market-data-platform/features/status.feature")
