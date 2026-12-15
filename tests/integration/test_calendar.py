"""Calendar adapter with the real calendar package (tasks T014; features/calendar.feature)."""

from __future__ import annotations

import csv
from datetime import date, datetime
from pathlib import Path

import pytest

from strikelens.calendar.xnys import XnysCalendar

KNOWN_DATES = Path(__file__).parents[1] / "fixtures" / "calendar" / "xnys_known_dates.csv"


@pytest.fixture(scope="module")
def cal() -> XnysCalendar:
    return XnysCalendar()


def d(text: str) -> date:
    return date.fromisoformat(text)


def utc(day: str, hhmm: str) -> datetime:
    return datetime.fromisoformat(f"{day}T{hhmm}:00+00:00")


@pytest.mark.tc("TC-070")
@pytest.mark.parametrize(
    ("day", "is_session"),
    [
        ("2025-12-25", False),
        ("2026-01-01", False),
        ("2025-12-26", True),
        ("2021-12-31", True),
        ("2021-06-18", True),
        ("2022-06-20", False),
        ("2026-07-03", False),
        ("2026-04-03", False),
    ],
)
def test_holidays_are_closed(cal: XnysCalendar, day: str, is_session: bool) -> None:
    assert cal.is_session(d(day)) is is_session


@pytest.mark.tc("TC-071")
@pytest.mark.parametrize(
    ("day", "close"),
    [("2025-11-28", "2025-11-28T18:00:00+00:00"), ("2025-07-03", "2025-07-03T17:00:00+00:00")],
)
def test_early_closes_are_13_et(cal: XnysCalendar, day: str, close: str) -> None:
    assert cal.open_close_utc(d(day))[1] == datetime.fromisoformat(close)


@pytest.mark.tc("TC-072")
@pytest.mark.parametrize(
    ("day", "open_"),
    [
        ("2026-03-06", "14:30"),
        ("2026-03-09", "13:30"),
        ("2025-10-31", "13:30"),
        ("2025-11-03", "14:30"),
    ],
)
def test_open_moves_with_dst(cal: XnysCalendar, day: str, open_: str) -> None:
    opened = cal.open_close_utc(d(day))[0]
    assert opened == utc(day, open_)
    assert opened.tzinfo is not None
    assert opened.utcoffset() is not None and opened.utcoffset().total_seconds() == 0  # type: ignore[union-attr]


@pytest.mark.tc("TC-074")
@pytest.mark.parametrize("day", ["2018-12-05", "2025-01-09"])
def test_unplanned_closures_are_closed(cal: XnysCalendar, day: str) -> None:
    assert not cal.is_session(d(day))


@pytest.mark.tc("TC-075")
def test_sessions_between_two_dates(cal: XnysCalendar) -> None:
    got = [
        (s.day, s.open_utc, s.close_utc, s.early_close)
        for s in cal.sessions(d("2025-11-26"), d("2025-12-01"))
    ]
    assert got == [
        (d("2025-11-26"), utc("2025-11-26", "14:30"), utc("2025-11-26", "21:00"), False),
        (d("2025-11-28"), utc("2025-11-28", "14:30"), utc("2025-11-28", "18:00"), True),
        (d("2025-12-01"), utc("2025-12-01", "14:30"), utc("2025-12-01", "21:00"), False),
    ]


@pytest.mark.tc("TC-076")
def test_configured_extra_closure_is_closed() -> None:
    cal = XnysCalendar(extra_closures=[d("2026-06-15")])
    assert not cal.is_session(d("2026-06-15"))
    assert cal.is_session(d("2026-06-16"))
    assert d("2026-06-15") not in [s.day for s in cal.sessions(d("2026-06-12"), d("2026-06-16"))]


@pytest.mark.tc("TC-077")
def test_calendar_matches_nyse_table(cal: XnysCalendar) -> None:
    lines = KNOWN_DATES.read_text(encoding="utf-8").splitlines()
    declared = int(next(x for x in lines if x.startswith("# rows:")).split(":")[1])
    rows = list(csv.DictReader(x for x in lines if not x.startswith("#")))
    assert len(rows) == declared
    mismatches: list[str] = []
    for row in rows:
        day = d(row["date"])
        expect_session = row["is_session"] == "yes"
        if cal.is_session(day) != expect_session:
            mismatches.append(f"{day} {row['kind']}: session should be {expect_session}")
            continue
        if expect_session:
            opened, closed = cal.open_close_utc(day)
            want = (utc(row["date"], row["open_utc"]), utc(row["date"], row["close_utc"]))
            if (opened, closed) != want:
                mismatches.append(f"{day} {row['kind']}: {opened}-{closed} != {want}")
    assert mismatches == []
