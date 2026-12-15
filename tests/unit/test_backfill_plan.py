"""Backfill window and history status (tasks T035).

TC-060 (features/backfill.feature), TC-061 (features/quality.feature), TC-186 (backfill.feature).
"""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from strikelens.marketdata.ingest.backfill import plan_window
from strikelens.marketdata.quality.checks import expected_sessions, gap_check, history_status
from tests.fakes import FakeCalendar

D = date.fromisoformat


@pytest.mark.tc("TC-060")
@pytest.mark.parametrize(
    ("now", "first", "last"),
    [
        ("2026-12-15T23:00:00+00:00", "2016-12-15", "2026-12-15"),
        ("2026-12-17T23:00:00+00:00", "2016-12-19", "2026-12-17"),
    ],
)
def test_backfill_window_is_ten_years(now: str, first: str, last: str) -> None:
    cal = FakeCalendar.regular(D("2016-01-01"), D("2026-12-31"))
    window = plan_window(
        cal, datetime.fromisoformat(now), daily_years=10, listed_on=D("2010-03-01")
    )
    assert window == (D(first), D(last))


@pytest.mark.tc("support")
def test_backfill_window_starts_at_a_later_listing() -> None:
    cal = FakeCalendar.regular(D("2016-01-01"), D("2026-12-31"))
    now = datetime(2026, 12, 15, 23, tzinfo=UTC)
    assert plan_window(cal, now, daily_years=10, listed_on=D("2020-06-15"))[0] == D("2020-06-15")


@pytest.mark.tc("TC-061")
@pytest.mark.parametrize(
    ("bars", "gaps"),
    [(["2020-06-15", "2020-06-16"], []), (["2020-06-15"], ["2020-06-16"])],
)
def test_no_gaps_before_listing(bars: list[str], gaps: list[str]) -> None:
    sessions = [D(d) for d in ("2020-06-11", "2020-06-12", "2020-06-15", "2020-06-16")]
    found = gap_check(sessions, [D(d) for d in bars], listed_on=D("2020-06-15"))
    assert [f.target_key["session_date"] for f in found] == gaps
    assert all(
        (f.check_name, f.severity, f.reason) == ("gap", "gap", "missing session") for f in found
    )


@pytest.mark.tc("TC-186")
@pytest.mark.parametrize(
    ("history", "status"),
    [
        (("2016-12-15", "2019-05-31"), "complete"),
        (("2018-02-01", "2019-05-31"), "partial"),
        (None, "not_available"),
    ],
)
def test_history_status(history: tuple[str, str] | None, status: str) -> None:
    # PPP was an SP500 member from 2017-01-03 to 2019-05-20 and is delisted on 2019-05-31.
    cal = FakeCalendar.regular(D("2016-12-15"), D("2019-05-31"))
    all_sessions = [s.day for s in cal.sessions(D("2016-12-15"), D("2019-05-31"))]
    bars = (
        [] if history is None else [d for d in all_sessions if D(history[0]) <= d <= D(history[1])]
    )
    expected = expected_sessions(all_sessions, None, D("2019-05-31"))
    assert history_status(expected, bars) == status
