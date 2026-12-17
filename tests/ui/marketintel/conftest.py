"""Use the spec 002 fixtures (tests/marketintel/conftest.py) in this test folder."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from strikelens.marketdata.api import open_reader
from strikelens.marketintel import api as intel_api
from strikelens.marketintel.api import use_store
from strikelens.view import context as view_context
from strikelens.view.data import Message, ViewSources, read_page
from strikelens.view.model import PageModel
from strikelens.view.pages import build_page
from tests.fakes import FakeClock
from tests.marketintel.builders import FullDay, build_full_day
from tests.marketintel.conftest import *  # noqa: F403
from tests.marketintel.conftest import REPO_ROOT

VIEW_APP = REPO_ROOT / "src" / "strikelens" / "view" / "app.py"


@dataclass
class UiApp:
    """The Streamlit app over the real stores of the named state "full day"."""

    day: FullDay
    sources: ViewSources
    path: Path

    def start(self) -> AppTest:
        return AppTest.from_file(str(VIEW_APP), default_timeout=30).run()

    def open(self, page: str, day: date) -> AppTest:
        """Run the app, pick the page and the date."""
        app = self.start()
        app.sidebar.radio[0].set_value(page).run()
        app.sidebar.date_input[0].set_value(day).run()
        return app

    def model(self, page: str, day: date) -> PageModel:
        """The page model of the same sources, for the comparison with the rendered page."""
        data = read_page(self.sources, page, day)
        assert not isinstance(data, Message), data
        return build_page(data)


@pytest.fixture
def ui_app(tmp_path: Path, clock: FakeClock, monkeypatch: pytest.MonkeyPatch) -> Iterator[UiApp]:
    """Build "full day", point the view at it, and reset the override at the end."""
    monkeypatch.setenv("STRIKELENS_CONFIG", str(REPO_ROOT / "config" / "marketdata.example.yaml"))
    day = build_full_day(tmp_path, clock)
    now = datetime(2026, 3, 11, 12, 0, tzinfo=UTC)
    view_clock = FakeClock(now)
    with use_store(day.intel_path, config_version="cfg1", clock=view_clock):
        sources = ViewSources(
            intel=intel_api,
            intel_store_path=day.intel_path,
            marketdata_reader=partial(open_reader, day.marketdata_path, clock=view_clock),
            marketdata_store_path=day.marketdata_path,
            clock=view_clock,
        )
        view_context.sources_override = sources
        try:
            yield UiApp(day, sources, tmp_path)
        finally:
            view_context.sources_override = None
