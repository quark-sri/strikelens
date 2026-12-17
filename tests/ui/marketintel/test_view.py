"""The local view in Streamlit AppTest (tasks T084, T087; features/view.feature).

TC-175 each built page shows its page model, TC-176 opening the pages changes nothing,
TC-182 the menu lists the built pages.
"""

from __future__ import annotations

from pytest_bdd import scenario

from tests.ui.marketintel.steps.view_steps import *  # noqa: F403

FEATURE = "002-market-intelligence/features/view.feature"

# The pages of the menu, in order. Each page task adds its name here (TC-182).
BUILT_PAGES = ("Market data", "Regime", "Breadth", "Runs")
PAGE_TASK = {
    "Brief": "T093",
    "Rotation": "T094",
    "Macro": "T095",
    "Cross-asset and posture": "T096",
    "Sentiment": "T097",
}


@scenario(FEATURE, "Each built page shows its page model")
def test_each_page_shows_its_model() -> None:
    """TC-175"""


@scenario(FEATURE, "The menu lists exactly the built pages")
def test_menu_lists_built_pages() -> None:
    """TC-182"""


@scenario(FEATURE, "Opening the pages changes nothing")
def test_opening_changes_nothing() -> None:
    """TC-176"""
