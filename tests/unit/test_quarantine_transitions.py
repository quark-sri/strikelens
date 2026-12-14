"""Quarantine item transitions (tasks T054; features/quarantine.feature TC-085)."""

from __future__ import annotations

import pytest

from strikelens.marketdata.quality.quarantine import Event, InvalidTransitionError, transition


@pytest.mark.tc("TC-085")
@pytest.mark.parametrize(
    ("start", "event", "note", "end", "accepted"),
    [
        ("open", "accept", "ok", "accepted", True),
        ("open", "replace", "ok", "replaced", True),
        ("open", "fix", None, "closed", True),
        ("open", "accept", None, "open", False),
        ("open", "replace", "  ", "open", False),
        ("accepted", "accept", "ok", "accepted", False),
        ("accepted", "replace", "ok", "accepted", False),
        ("replaced", "accept", "ok", "replaced", False),
        ("closed", "accept", "ok", "closed", False),
        ("closed", "replace", "ok", "closed", False),
    ],
)
def test_transitions(start: str, event: Event, note: str | None, end: str, accepted: bool) -> None:
    if accepted:
        assert transition(start, event, note) == end
    else:
        with pytest.raises(InvalidTransitionError):
            transition(start, event, note)
