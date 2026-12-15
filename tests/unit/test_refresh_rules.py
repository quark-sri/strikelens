"""Refresh plan, cross-check, revision and run rules (tasks T065; features/refresh.feature)."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest

from strikelens.marketdata.ingest.refresh import plan_refresh, refresh_result
from strikelens.marketdata.quality.checks import close_cross_check
from strikelens.marketdata.store.repositories import bar_changed
from tests.fakes import FakeCalendar

D = date.fromisoformat
N = Decimal
# Weekdays in Eastern time; 2025-11-27 is closed and 2025-11-28 closes at 13:00 ET.
CAL = FakeCalendar.regular(
    D("2025-11-17"),
    D("2026-03-20"),
    closed=(D("2025-11-27"), D("2025-12-25"), D("2026-01-01")),
    early=(D("2025-11-28"),),
)


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@pytest.mark.tc("TC-090")
def test_plan_new_and_recheck_sessions() -> None:
    plan = plan_refresh(
        CAL,
        utc("2026-03-10T22:00:00Z"),
        last_stored=D("2026-03-06"),
        recheck_sessions=5,
        min_delay_minutes=15,
    )
    assert plan.new_sessions == (D("2026-03-09"), D("2026-03-10"))
    assert plan.recheck_sessions == tuple(
        D(d) for d in ("2026-03-02", "2026-03-03", "2026-03-04", "2026-03-05", "2026-03-06")
    )


@pytest.mark.tc("TC-091")
@pytest.mark.parametrize(
    ("last", "now", "fetch", "empty"),
    [
        ("2026-03-09", "2026-03-10T19:00:00Z", [], "no_new_data"),
        ("2026-03-09", "2026-03-10T20:14:00Z", [], "no_new_data"),
        ("2026-03-09", "2026-03-10T20:15:00Z", ["2026-03-10"], None),
        ("2026-03-09", "2026-03-10T20:16:00Z", ["2026-03-10"], None),
        ("2025-11-26", "2025-11-28T18:14:00Z", [], "no_new_data"),
        ("2025-11-26", "2025-11-28T18:16:00Z", ["2025-11-28"], None),
        ("2026-03-13", "2026-03-14T15:00:00Z", [], "market_closed"),
        ("2026-03-12", "2026-03-14T15:00:00Z", ["2026-03-13"], None),
    ],
)
def test_plan_around_the_close(last: str, now: str, fetch: list[str], empty: str | None) -> None:
    plan = plan_refresh(
        CAL, utc(now), last_stored=D(last), recheck_sessions=0, min_delay_minutes=15
    )
    assert plan.new_sessions == tuple(D(d) for d in fetch)
    assert plan.empty_result == empty
    if empty == "market_closed":
        assert plan.sessions == ()  # no vendor request at all


@pytest.mark.tc("TC-157")
@pytest.mark.parametrize(
    ("fallback", "warning"),
    [
        ("201.2000", True),
        ("198.8000", True),
        ("200.8000", False),
        ("201.0000", False),
        ("199.0000", False),
    ],
)
def test_cross_check_tolerance(fallback: str, warning: bool) -> None:
    found = close_cross_check(N("200.0000"), N(fallback), tolerance_pct=0.5)
    assert bool(found) is warning
    if warning:
        assert (found[0].severity, found[0].values) == (
            "warning",
            {"primary_close": "200.0000", "fallback_close": fallback},
        )


STORED = (N("50.0000"), N("51.0000"), N("49.0000"), N("50.0000"), 1000)


@pytest.mark.tc("TC-158")
@pytest.mark.parametrize(
    ("new", "revision"),
    [
        (STORED, False),
        ((N("50.0000"), N("51.0000"), N("49.0000"), N("50.0001"), 1000), True),
        ((N("50.0000"), N("51.0000"), N("49.0000"), N("50.0000"), 1001), True),
        (
            (N("50.00"), N("51.0"), N("49.000"), N("50"), 1000),
            False,
        ),  # the same values from another source
    ],
)
def test_revision_rule(new: tuple[Decimal, Decimal, Decimal, Decimal, int], revision: bool) -> None:
    assert bar_changed(STORED, new) is revision


@pytest.mark.tc("TC-159")
@pytest.mark.parametrize(
    ("planned", "closed_day", "quarantined", "gaps", "error", "result"),
    [
        (0, True, 0, 0, False, "market_closed"),
        (0, False, 0, 0, False, "no_new_data"),
        (1, False, 0, 0, False, "succeeded"),
        (1, False, 1, 0, False, "partial"),
        (1, False, 0, 1, False, "partial"),
        (1, False, 0, 0, True, "failed"),
    ],
)
def test_run_result(
    planned: int, closed_day: bool, quarantined: int, gaps: int, error: bool, result: str
) -> None:
    assert (
        refresh_result(
            planned=planned,
            closed_day=closed_day,
            changed=0,
            quarantined=quarantined,
            gaps=gaps,
            error=error,
        )
        == result
    )
