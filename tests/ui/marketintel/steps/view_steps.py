"""Steps of the ui scenarios of features/view.feature (TC-175, TC-176, TC-182)."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import duckdb
import pytest
import respx
from pandas import DataFrame
from pytest_bdd import given, parsers, then, when
from streamlit.testing.v1 import AppTest

from strikelens.view.model import FOOTER, PageModel
from tests.ui.marketintel.conftest import UiApp


def _pages() -> tuple[str, ...]:
    """The one literal list of the built pages is in test_view.py (imported late)."""
    from tests.ui.marketintel.test_view import BUILT_PAGES

    return BUILT_PAGES


def _task(page: str) -> str:
    from tests.ui.marketintel.test_view import PAGE_TASK

    return PAGE_TASK[page]


@dataclass
class Opened:
    app: AppTest
    model: PageModel


@dataclass
class Before:
    hashes: dict[Path, str] = field(default_factory=dict)
    runs: int = 0


def _hashes(app: UiApp) -> dict[Path, str]:
    return {
        p: hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (app.day.marketdata_path, app.day.intel_path)
    }


def _run_count(app: UiApp) -> int:
    con = duckdb.connect(str(app.day.intel_path), read_only=True)
    try:
        row = con.execute("select count(*) from intel_run").fetchone()
    finally:
        con.close()
    assert row is not None
    return int(row[0])


@given(
    'an intel store and a spec 001 store with the named state "full day" and the FakeClock at '
    '"2026-03-11T12:00:00Z"'
)
def _full_day_with_clock(ui_app: UiApp) -> None:
    assert ui_app.day.intel_path.exists()


@given(
    'an intel store and a spec 001 store with the named state "full day"',
    target_fixture="before",
)
def _full_day(ui_app: UiApp) -> Before:
    return Before(_hashes(ui_app), _run_count(ui_app))


@given("the expected page list, written in the test as a literal and updated by each page task")
def _expected_list() -> None:
    assert _pages()


@when(parsers.parse('the app opens the page "{page}" for "{day}"'), target_fixture="opened")
def _open_page(ui_app: UiApp, page: str, day: str) -> Opened:
    if page not in _pages():
        pytest.skip(f"page not built yet: {_task(page)}")
    when_day = date.fromisoformat(day)
    return Opened(ui_app.open(page, when_day), ui_app.model(page, when_day))


@when("the app starts", target_fixture="started")
def _start(ui_app: UiApp) -> AppTest:
    return ui_app.start()


@when(
    parsers.parse(
        'the app opens each page for "2026-03-10", then for "2026-03-09", then the brief page '
        'with version 1, then the regime page for "2026-03-12"'
    )
)
def _open_each(ui_app: UiApp) -> None:
    for day in (date(2026, 3, 10), date(2026, 3, 9)):
        for page in _pages():
            app = ui_app.open(page, day)
            assert not app.exception
    app = ui_app.open("Brief", date(2026, 3, 10))
    app.sidebar.number_input[0].set_value(1).run()
    assert not app.exception
    app = ui_app.open("Regime", date(2026, 3, 12))
    assert not app.exception


def _frame_text(frame: DataFrame) -> list[list[str]]:
    return [[_text(v) for v in row] for row in frame.itertuples(index=False)]


def _text(value: object) -> str:
    if value is None or (isinstance(value, float) and value != value):
        return "None"
    if hasattr(value, "date") and hasattr(value, "hour"):  # a timestamp of the data frame
        return str(value)[:19]
    return str(value)


def _model_text(rows: tuple[tuple[object, ...], ...]) -> list[list[str]]:
    return [[_text(v) for v in row] for row in rows]


@then("each rendered table is not empty and equals the table of the page model")
def _tables(opened: Opened) -> None:
    assert not opened.app.exception
    frames = [d.value for d in opened.app.dataframe]
    assert len(frames) == len(opened.model.tables)
    for frame, table in zip(frames, opened.model.tables, strict=True):
        assert len(frame) > 0
        assert list(frame.columns) == list(table.columns)
        assert _frame_text(frame) == _model_text(table.rows), (
            _frame_text(frame),
            _model_text(table.rows),
        )


@then("the rendered header equals the header of the page model")
def _header(opened: Opened) -> None:
    expected = "  \n".join(f"**{label}**: {value}" for label, value in opened.model.header)
    markdown = [m.value for m in opened.app.markdown]
    if opened.model.page == "Runs":  # decisions Q21: the Runs page has no header
        assert not opened.model.header
        assert not [m for m in markdown if m.startswith("**")]
    else:
        assert opened.model.header
        assert expected in markdown


@then(parsers.parse('the page ends with "{text}"'))
def _footer(opened: Opened, text: str) -> None:
    assert text == FOOTER
    last = list(opened.app.main)[-1]
    assert last.type == "caption"
    assert last.value == text


@then("the menu lists exactly the pages of the expected list, in its order")
def _menu(started: AppTest) -> None:
    assert not started.exception
    assert tuple(started.sidebar.radio[0].options) == _pages()


@then("the sha256 of both store files is unchanged")
def _unchanged(ui_app: UiApp, before: Before) -> None:
    assert _hashes(ui_app) == before.hashes


@then('no lock file and no ".wal" file exists next to either store')
def _no_lock(ui_app: UiApp) -> None:
    for path in (ui_app.day.marketdata_path, ui_app.day.intel_path):
        names = [p.name for p in path.parent.iterdir()]
        assert not [n for n in names if n.endswith((".wal", ".lock"))], names


@then("no intel_run row was added")
def _no_run(ui_app: UiApp, before: Before) -> None:
    assert _run_count(ui_app) == before.runs


@then("no HTTP request was made")
def _no_http(http: respx.MockRouter) -> None:
    assert http.calls.call_count == 0
