"""The local view in Streamlit AppTest (tasks T084, T087; features/view.feature).

TC-175 each built page shows its page model, TC-176 opening the pages changes nothing,
TC-182 the menu lists the built pages.
"""

from __future__ import annotations

from datetime import date

import pytest
from pytest_bdd import scenario

from tests.ui.marketintel.conftest import UiApp
from tests.ui.marketintel.steps.view_steps import *  # noqa: F403

FEATURE = "002-market-intelligence/features/view.feature"

# The pages of the menu, in order. Each page task adds its name here (TC-182).
BUILT_PAGES = (
    "Market data",
    "Regime",
    "Breadth",
    "Rotation",
    "Macro",
    "Cross-asset and posture",
    "Sentiment",
    "Brief",
    "Runs",
)
PAGE_TASK: dict[str, str] = {}  # every page is built (T098)


@scenario(FEATURE, "Each built page shows its page model")
def test_each_page_shows_its_model() -> None:
    """TC-175"""


@scenario(FEATURE, "The menu lists exactly the built pages")
def test_menu_lists_built_pages() -> None:
    """TC-182"""


@scenario(FEATURE, "Opening the pages changes nothing")
def test_opening_changes_nothing() -> None:
    """TC-176"""


@pytest.mark.tc("support")
def test_all_nine_pages_are_built_and_no_page_row_is_skipped(ui_app: UiApp) -> None:
    """T098: the menu holds the nine pages, and the skip path of the page rows is not used."""
    from strikelens.view.pages import PAGES

    app = ui_app.open("Regime", date(2026, 3, 10))
    assert tuple(app.sidebar.radio[0].options) == BUILT_PAGES
    assert len(BUILT_PAGES) == 9
    assert set(BUILT_PAGES) == set(PAGES)
    assert PAGE_TASK == {}
