"""The Brief page (task T093; features/view.feature, TC-181). The read API results are fakes."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from strikelens.view.data import Message, read_page
from strikelens.view.pages import build_page
from tests.unit.marketintel.test_view_models import (
    DAY,
    FakeBrief,
    FakeIntel,
    FakeReader,
    _bars,
    _sources,
)

BRIEF_DAY = date(2026, 3, 11)


def _brief_sources(tmp_path: Path):  # type: ignore[no-untyped-def]
    calls: list[str] = []
    intel = FakeIntel(
        calls,
        briefs=(
            FakeBrief(BRIEF_DAY, 1, DAY, datetime(2026, 3, 11, 13, 0, tzinfo=UTC), False, False),
            FakeBrief(BRIEF_DAY, 2, DAY, datetime(2026, 3, 11, 15, 0, tzinfo=UTC), True, True),
        ),
    )
    return _sources(tmp_path, intel, FakeReader(_bars([DAY]), calls))


@pytest.mark.tc("TC-181")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("day", "version", "shown", "late", "stale"),
    [(DAY, None, 2, True, True), (DAY, 1, 1, False, False)],
)
def test_brief_page_shows_the_chosen_version(
    tmp_path: Path, day: date, version: int | None, shown: int, late: bool, stale: bool
) -> None:
    # Given the brief of 2026-03-11 for data date 2026-03-10 with versions 1 and 2
    src = _brief_sources(tmp_path)
    # When the page model is built with no version or with version 1
    data = read_page(src, "Brief", day, version=version)
    assert not isinstance(data, Message), data
    model = build_page(data)
    # Then it shows the chosen version with its flags, and the versions list 1, 2
    table = model.tables[0]
    rows = [dict(zip(table.columns, r, strict=True)) for r in table.rows]
    assert [r["version"] for r in rows] == [1, 2]
    assert [r["version"] for r in rows if r["shown"]] == [shown]
    chosen = next(r for r in rows if r["shown"])
    assert chosen["late"] is late
    assert chosen["stale"] is stale
    assert model.messages == ("Brief text.",)  # the content as stored


@pytest.mark.tc("support")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("day", "version", "line"),
    [
        (DAY, 3, "no brief version 3 for 2026-03-11"),
        (date(2026, 3, 9), None, "no brief for data date 2026-03-09"),
    ],
)
def test_brief_page_messages(tmp_path: Path, day: date, version: int | None, line: str) -> None:
    # Given the same briefs
    src = _brief_sources(tmp_path)
    # When the page reads an unknown version, or a date with no brief
    data = read_page(src, "Brief", day, version=version)
    # Then the page shows the message
    assert data == Message((line,))


def _stale_sources(tmp_path: Path):  # type: ignore[no-untyped-def]
    calls: list[str] = []
    d06, d09, d10 = date(2026, 3, 6), date(2026, 3, 9), date(2026, 3, 10)
    at = datetime(2026, 3, 10, 13, 0, tzinfo=UTC)
    intel = FakeIntel(
        calls,
        briefs=(
            FakeBrief(d09, 1, d06, at, False, False, run_id="RUN09"),
            FakeBrief(d10, 1, d06, at, False, True, run_id="RUN10A"),
            FakeBrief(d10, 2, d09, at, False, False, run_id="RUN10B"),
        ),
    )
    return _sources(tmp_path, intel, FakeReader(_bars([d09]), calls))


@pytest.mark.tc("support")
@pytest.mark.unit
@pytest.mark.parametrize(
    ("picked", "brief_day", "version"),
    [
        (date(2026, 3, 6), date(2026, 3, 9), 1),  # the stale 3-10 v1 does not win
        (date(2026, 3, 9), date(2026, 3, 10), 2),
    ],
)
def test_brief_page_after_a_stale_brief(
    tmp_path: Path, picked: date, brief_day: date, version: int
) -> None:
    # Given a brief of 3-09 (data date 3-06) and a brief of 3-10 (v1 stale, 3-06; v2, 3-09)
    src = _stale_sources(tmp_path)
    # When the owner picks a data date
    data = read_page(src, "Brief", picked, version=None)
    assert not isinstance(data, Message), data
    # Then the page shows the brief whose version for that date is not stale
    assert (data.brief_day, data.shown, data.data_date) == (brief_day, version, picked)


@pytest.mark.tc("support")
@pytest.mark.unit
def test_brief_page_header(tmp_path: Path) -> None:
    # Given the brief of 2026-03-11 with versions 1 and 2
    src = _brief_sources(tmp_path)
    # When the page model is built for version 1
    data = read_page(src, "Brief", DAY, version=1)
    assert not isinstance(data, Message), data
    model = build_page(data)
    # Then the header shows the shown version
    assert dict(model.header) == {
        "brief day": "2026-03-11",
        "version": "1",
        "data date": "2026-03-10",
        "configuration version": "cfg1",
        "run ID": "01JBRIEF",
        "late": "False",
        "stale": "False",
    }
