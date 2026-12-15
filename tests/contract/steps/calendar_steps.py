"""Step definitions for features/calendar.feature (api scenarios)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

from pytest_bdd import given, parsers, then, when

from strikelens.calendar.xnys import XnysCalendar
from tests.fakes import FakeCalendar

# Hand-typed closed days and early closes for 2025 to 2026 (published NYSE notices).
CLOSED_2025_2026 = tuple(
    date.fromisoformat(x)
    for x in [
        "2025-01-01",
        "2025-01-09",
        "2025-01-20",
        "2025-02-17",
        "2025-04-18",
        "2025-05-26",
        "2025-06-19",
        "2025-07-04",
        "2025-09-01",
        "2025-11-27",
        "2025-12-25",
        "2026-01-01",
        "2026-01-19",
        "2026-02-16",
        "2026-04-03",
        "2026-05-25",
        "2026-06-19",
        "2026-07-03",
        "2026-09-07",
        "2026-11-26",
        "2026-12-25",
    ]
)
EARLY_2025_2026 = tuple(
    date.fromisoformat(x)
    for x in ["2025-07-03", "2025-11-28", "2025-12-24", "2026-11-27", "2026-12-24"]
)


@dataclass
class CalendarPair:
    fake: FakeCalendar
    real: XnysCalendar
    answers: dict[str, Any] = field(default_factory=dict)


@given("the fake calendar and the real calendar", target_fixture="pair")
def _pair() -> CalendarPair:
    fake = FakeCalendar.regular(
        date(2024, 12, 2), date(2026, 12, 31), closed=CLOSED_2025_2026, early=EARLY_2025_2026
    )
    return CalendarPair(fake=fake, real=XnysCalendar())


def _answer(cal: FakeCalendar | XnysCalendar, day: date) -> tuple[Any, ...]:
    if cal.is_session(day):
        opened, closed = cal.open_close_utc(day)
    else:
        opened = closed = None
    probe = (closed or datetime.combine(day, time(21), UTC)) + timedelta(minutes=1)
    return cal.is_session(day), opened, closed, cal.last_closed_session(probe)


@when(parsers.parse('I ask both about "{day}"'))
def _ask_both(pair: CalendarPair, day: str) -> None:
    d = date.fromisoformat(day)
    pair.answers = {"fake": _answer(pair.fake, d), "real": _answer(pair.real, d)}


@then(
    "both give the same session answer, open, close, and last closed session one minute "
    "after the close"
)
def _same(pair: CalendarPair) -> None:
    assert pair.answers["fake"] == pair.answers["real"]


# --- TC-080: the calendar CLI (uses the shared CLI steps of common_steps.py) -------------------


def _sessions(world: Any) -> list[dict[str, Any]]:
    import json

    assert world.result is not None
    data: dict[str, list[dict[str, Any]]] = json.loads(world.result.output)
    return data["sessions"]


@then(parsers.parse("the output has {count:d} entries"))
def _entries(world: Any, count: int) -> None:
    assert len(_sessions(world)) == count


@then(parsers.parse('"{day}" has close "{et}" ET, "{utc}" UTC and early close true'))
def _early_close(world: Any, day: str, et: str, utc: str) -> None:
    entry = next(e for e in _sessions(world) if e["date"] == day)
    assert (entry["close_et"], entry["close_utc"], entry["early_close"]) == (et, utc, True)
