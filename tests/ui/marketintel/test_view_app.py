"""The view app with a busy intel store (plain pytest, support tests)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, cast

import pytest

from strikelens.marketintel.api import StoreBusyError
from strikelens.view import context as view_context
from strikelens.view.data import IntelApi
from tests.ui.marketintel.conftest import UiApp

BUSY = "store busy, try again"


class BusyIntel:
    """A read API whose each function raises the busy error."""

    def __getattr__(self, name: str) -> Any:
        def fail(*args: object, **kwargs: object) -> None:
            raise StoreBusyError("locked")

        return fail


def _texts(elements: Any) -> list[str]:
    return [str(e.value) for e in elements]


@pytest.mark.tc("support")
@pytest.mark.ui
def test_busy_intel_store_keeps_the_pages_that_need_no_snapshot(ui_app: UiApp) -> None:
    view_context.sources_override = replace(ui_app.sources, intel=cast(IntelApi, BusyIntel()))
    app = ui_app.start()
    # The Market data page needs no intel date: it shows its table.
    assert not app.exception
    assert app.sidebar.text_input[0].label == "Symbol"
    assert len(app.dataframe) >= 1
    # The Regime page shows the busy message.
    app.sidebar.radio[0].set_value("Regime").run()
    assert not app.exception
    assert BUSY in _texts(app.info)
    # The Runs page reads the intel store: it shows the message and does not fail.
    app.sidebar.radio[0].set_value("Runs").run()
    assert not app.exception
    assert BUSY in _texts(app.info)
    # The Market data page still renders after the other pages.
    app.sidebar.radio[0].set_value("Market data").run()
    assert not app.exception
    assert len(app.dataframe) >= 1
