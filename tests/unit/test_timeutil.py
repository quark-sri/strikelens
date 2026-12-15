"""Time conversion (tasks T012; features/calendar.feature)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from strikelens.core.errors import InvalidRequestError
from strikelens.core.timeutil import NaiveDatetimeError, to_eastern
from strikelens.marketdata.domain import MembershipData, RawAction, RawBar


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


@pytest.mark.tc("support")
def test_a_vendor_record_with_a_naive_retrieval_time_is_rejected() -> None:
    # FR-022: a naive time is a wrong instant in the store. The record must not exist.
    naive = datetime(2026, 12, 15, 18, 0)
    p = Decimal("10.0000")
    with pytest.raises(NaiveDatetimeError):
        RawBar("AAA", date(2026, 12, 15), None, p, p, p, p, 1, "fake", naive)
    with pytest.raises(NaiveDatetimeError):
        RawAction("AAA", "split", date(2026, 12, 15), "fake", naive)
    with pytest.raises(NaiveDatetimeError):
        MembershipData("SP500", "change_list", "fixture", "v1", naive)
    ok = RawBar("AAA", date(2026, 12, 15), None, p, p, p, p, 1, "fake", naive.replace(tzinfo=UTC))
    assert ok.retrieved_at.tzinfo is UTC
