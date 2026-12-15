"""Fallback choice (tasks T032; features/adapters.feature TC-055)."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from strikelens.marketdata.domain import RawBar, SourceUnavailable
from strikelens.marketdata.ingest.fallback import fetch_daily
from tests.fakes import FakeCalendar, FakeClock, FakeDailyBarSource

NOW = datetime(2024, 3, 6, 22, 0, tzinfo=UTC)
DAY = date(2024, 3, 5)


def raw(source: str) -> RawBar:
    p = Decimal("10.0000")
    return RawBar("AAA", DAY, None, p, p, p, p, 100, source, NOW)


@pytest.mark.tc("TC-055")
@pytest.mark.parametrize(
    ("primary_fails", "primary_has_bar", "fallback_fails", "expected"),
    [
        (True, False, False, ("tiingo", 1)),
        (False, False, False, ("tiingo", 1)),
        (True, False, True, None),
    ],
    ids=["primary-fails", "primary-missing-session", "both-fail"],
)
def test_fallback_records_source(
    primary_fails: bool,
    primary_has_bar: bool,
    fallback_fails: bool,
    expected: tuple[str, int] | None,
) -> None:
    clock = FakeClock(NOW)
    cal = FakeCalendar.regular(date(2024, 3, 4), date(2024, 3, 6))
    primary = FakeDailyBarSource(
        "alpaca",
        [raw("x")] if primary_has_bar else [],
        clock=clock,
        calendar=cal,
        fail=primary_fails,
    )
    fallback = FakeDailyBarSource(
        "tiingo", [raw("x")], clock=clock, calendar=cal, fail=fallback_fails
    )
    if expected is None:
        with pytest.raises(SourceUnavailable):
            fetch_daily(primary, fallback, ["AAA"], [DAY])
        return
    result = fetch_daily(primary, fallback, ["AAA"], [DAY])
    assert [(b.ticker, b.session_date, b.source) for b in result.bars] == [
        ("AAA", DAY, expected[0])
    ]
    assert result.fallback_used == expected[1]
