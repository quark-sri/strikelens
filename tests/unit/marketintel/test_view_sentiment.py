"""Sentiment page, section not available (task T097; features/view.feature, TC-186)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from strikelens.marketintel.domain import SectionStatus
from strikelens.view.data import Message, read_page
from strikelens.view.pages import build_page
from tests.unit.marketintel.test_view_models import FakeIntel, FakeReader, _snapshot, _sources

DAY = date(2026, 3, 10)


@pytest.mark.tc("TC-186")
@pytest.mark.unit
def test_a_section_that_is_not_available_shows_its_reason_with_the_header(tmp_path: Path) -> None:
    # Given the "full day" results with the sentiment section not available
    snapshot = replace(
        _snapshot(DAY),
        sections={**_snapshot(DAY).sections, "sentiment": SectionStatus.NOT_AVAILABLE},
        section_reasons={"sentiment": "VIX source failed"},
    )
    calls: list[str] = []
    intel = FakeIntel(calls, snapshots={(DAY, "cfg1"): snapshot})
    src = _sources(tmp_path, intel, FakeReader((), calls))
    # When the page model of "Sentiment" is built
    data = read_page(src, "Sentiment", DAY)
    assert not isinstance(data, Message)
    model = build_page(data)
    # Then the page shows the section and the reason, the header, and no tables
    assert model.messages == ("sentiment: not available", "VIX source failed")
    assert dict(model.header) == {
        "data date": "2026-03-10",
        "run ID": "01JRUN",
        "configuration version": "cfg1",
        "revision": "2",
    }
    assert model.tables == ()
