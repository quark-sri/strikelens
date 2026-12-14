"""Time conversion (tasks T012; features/calendar.feature)."""

from __future__ import annotations

from datetime import datetime

import pytest

from strikelens.core.errors import InvalidRequestError
from strikelens.core.timeutil import to_eastern


@pytest.mark.tc("TC-073")
@pytest.mark.parametrize(
    ("utc", "eastern"),
    [
        ("2026-03-06T14:30:00+00:00", "09:30 EST"),
        ("2026-03-09T13:30:00+00:00", "09:30 EDT"),
        ("2026-03-09T13:30:00", None),
    ],
)
def test_times_show_in_us_eastern(utc: str, eastern: str | None) -> None:
    value = datetime.fromisoformat(utc)
    if eastern is None:
        with pytest.raises(InvalidRequestError, match="no time zone"):
            to_eastern(value)
    else:
        assert to_eastern(value).strftime("%H:%M %Z") == eastern
