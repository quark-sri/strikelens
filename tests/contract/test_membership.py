"""Membership reads and the membership CLI (tasks T080; features/membership.feature)."""

from __future__ import annotations

from pytest_bdd import scenario

from tests.contract.steps.common_steps import *  # noqa: F403
from tests.contract.steps.membership_steps import *  # noqa: F403
from tests.contract.steps.quarantine_steps import *  # noqa: F403
from tests.contract.steps.read_api_steps import *  # noqa: F403

FEATURE = "001-market-data-platform/features/membership.feature"


@scenario(FEATURE, "The members read gives the survivorship notice and rejects an unknown index")
def test_members_notice_and_unknown_index() -> None:
    """TC-117."""


@scenario(FEATURE, "The membership CLI loads the change lists")
def test_membership_cli() -> None:
    """TC-173."""
