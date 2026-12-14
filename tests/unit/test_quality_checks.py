"""Quality checks (tasks T052; features/quality.feature, features/storage.feature TC-187)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from strikelens.marketdata.quality.checks import (
    BarValues,
    DayAction,
    closed_day_bar,
    confirm_large_move,
    gap_check,
    invalid_ohlc,
    large_move,
    large_move_base,
    last_readable_close,
    missing_timezone,
    negative_volume,
    non_positive_price,
    split_cross_check,
    stale_price,
    too_many_decimals,
)
from tests.fakes import FakeCalendar

D = date.fromisoformat
N = Decimal
SESSIONS = [D("2026-03-02"), D("2026-03-03"), D("2026-03-04")]


def bar(o: str = "10", h: str = "10", lo: str = "10", c: str = "10", v: int = 100) -> BarValues:
    return BarValues(N(o), N(h), N(lo), N(c), v)


@pytest.mark.tc("TC-041")
def test_missing_session_is_a_gap() -> None:
    found = gap_check(SESSIONS, [D("2026-03-02"), D("2026-03-04")], listed_on=D("2016-01-04"))
    assert [(f.check_name, f.severity, f.target_key) for f in found] == [
        ("gap", "gap", {"session_date": "2026-03-03"})
    ]


@pytest.mark.tc("TC-042")
@pytest.mark.parametrize(
    ("limit", "closes", "volumes", "count"),
    [
        (5, ["12.0000"] * 4, [0] * 4, 0),
        (5, ["12.0000"] * 5, [0] * 5, 1),
        (5, ["12.0000"] * 5, [0, 0, 100, 0, 0], 0),
        (3, ["12.0000"] * 3, [0] * 3, 1),
        (5, ["12.0000", "12.0100", "12.0200", "12.0300", "12.0400"], [0] * 5, 0),
    ],
)
def test_stale_price(limit: int, closes: list[str], volumes: list[int], count: int) -> None:
    days = [date(2026, 3, d) for d in range(2, 2 + len(closes))]
    found = stale_price(list(zip(days, map(N, closes), volumes, strict=True)), limit=limit)
    assert len(found) == count
    assert all(
        (f.check_name, f.severity, f.reason) == ("stale_price", "warning", "stale price")
        for f in found
    )


@pytest.mark.tc("TC-043")
def test_halted_session_is_a_gap_with_reason() -> None:
    found = gap_check(
        SESSIONS, [D("2026-03-02"), D("2026-03-04")], vendor_reasons={D("2026-03-03"): "halted"}
    )
    assert [(f.severity, f.reason) for f in found] == [("gap", "halted")]
    assert not any(f.severity == "quarantine" for f in found)


@pytest.mark.tc("TC-044")
@pytest.mark.parametrize(
    ("values", "flagged"),
    [
        (bar(c="0.0000"), True),
        (bar(lo="-0.0100"), True),
        (bar("0.0001", "0.0001", "0.0001", "0.0001"), False),
    ],
)
def test_non_positive_price(values: BarValues, flagged: bool) -> None:
    found = non_positive_price(values)
    assert [f.reason for f in found] == (["non-positive price"] if flagged else [])
    assert all(f.severity == "quarantine" for f in found)


@pytest.mark.tc("TC-045")
@pytest.mark.parametrize(
    ("o", "h", "lo", "c", "flagged"),
    [
        ("10", "12", "9", "11", False),
        ("10", "10", "10", "10", False),
        ("10", "10.5", "9", "11", True),
        ("11", "12", "10.5", "10", True),
        ("10", "9", "11", "10", True),
        ("12", "11.5", "10", "11", True),
        ("9", "12", "9.5", "11", True),
    ],
)
def test_invalid_ohlc(o: str, h: str, lo: str, c: str, flagged: bool) -> None:
    found = invalid_ohlc(bar(o, h, lo, c))
    assert [(f.severity, f.reason) for f in found] == (
        [("quarantine", "invalid OHLC values")] if flagged else []
    )


CAL = FakeCalendar.regular(
    D("2025-12-22"), D("2025-12-26"), closed=(D("2025-12-25"),), early=(D("2025-12-24"),)
)


@pytest.mark.tc("TC-046")
@pytest.mark.parametrize(
    ("volume", "day", "check", "reason"),
    [
        (-1, None, "negative_volume", "negative volume"),
        (0, None, "negative_volume", None),
        (100, D("2025-12-25"), "closed_day_bar", "bar on a closed day"),
        (100, D("2025-12-24"), "closed_day_bar", None),
    ],
)
def test_negative_volume_and_closed_day(
    volume: int, day: date | None, check: str, reason: str | None
) -> None:
    found = (
        negative_volume(bar(v=volume)) if check == "negative_volume" else closed_day_bar(day, CAL)
    )  # type: ignore[arg-type]
    assert [f.reason for f in found] == ([reason] if reason else [])


@pytest.mark.tc("TC-153")
@pytest.mark.parametrize(
    ("start", "flagged"), [("2025-03-03T14:30:00", True), ("2025-03-03T14:30:00+00:00", False)]
)
def test_missing_timezone(start: str, flagged: bool) -> None:
    found = missing_timezone(start)
    assert [f.reason for f in found] == (["time stamp has no time zone"] if flagged else [])


PREV = D("2026-03-03")


def _prev(close: str) -> list[tuple[date, Decimal, str]]:
    return [(PREV, N(close), "clean")]


@pytest.mark.tc("TC-047")
@pytest.mark.parametrize(
    ("history", "new", "actions", "flagged"),
    [
        (_prev("100.0000"), "125.0000", [], False),
        (_prev("100.0000"), "125.0100", [], True),
        (_prev("100.0000"), "74.9900", [], True),
        (_prev("100.0000"), "75.0000", [], False),
        (_prev("100.0000"), "25.0000", [DayAction("split", 1, 4)], False),
        (
            _prev("100.0000"),
            "70.0000",
            [DayAction("special_dividend", cash_amount=N("30.000000"))],
            False,
        ),
        (_prev("100.0000"), "20.0000", [DayAction("split", 1, 2)], True),
        ([], "50.0000", [], False),  # the first bar after a listing
        # 100.0000 two sessions back, a gap between
        ([(D("2026-03-02"), N("100.0000"), "clean")], "130.0000", [], True),
        # the last readable close is 100.0000; the next bar (1000.0000) is quarantined
        (
            [(D("2026-03-02"), N("100.0000"), "clean"), (PREV, N("1000.0000"), "quarantined")],
            "101.0000",
            [],
            False,
        ),
    ],
)
def test_large_move_limits_and_base(
    history: list[tuple[date, Decimal, str]], new: str, actions: list[DayAction], flagged: bool
) -> None:
    base = large_move_base(last_readable_close(history, D("2026-03-04")), actions)
    assert bool(large_move(base, N(new), limit_pct=25)) is flagged


@pytest.mark.tc("TC-048")
@pytest.mark.parametrize(
    ("fallback", "status"),
    [
        (("131.2000", "100.0000"), "confirmed_large_move"),
        (("131.3000", "100.0000"), "confirmed_large_move"),
        (("131.4000", "100.0000"), "quarantined"),
        (("131.3100", "100.0000"), "quarantined"),
        (("131.2000", "128.0000"), "quarantined"),
        (("130.0000", "101.0000"), "confirmed_large_move"),
        (("130.0000", "101.0100"), "quarantined"),
        (None, "quarantined"),
    ],
)
def test_fallback_confirms_or_quarantines(fallback: tuple[str, str] | None, status: str) -> None:
    fb = (N(fallback[0]), N(fallback[1])) if fallback else None
    result, found = confirm_large_move(N("130.0000"), N("100.0000"), fb, tolerance_pct=1.0)
    assert result == status
    assert [f.reason for f in found] == (
        [] if status == "confirmed_large_move" else ["unexplained large move"]
    )


@pytest.mark.tc("TC-049")
@pytest.mark.parametrize(("new", "flagged"), [("130.0000", False), ("141.0000", True)])
def test_large_move_limit_from_configuration(new: str, flagged: bool) -> None:
    assert bool(large_move(N("100.0000"), N(new), limit_pct=40)) is flagged


@pytest.mark.tc("TC-050")
@pytest.mark.parametrize(
    ("factor", "expected"),
    [
        (N("4.0"), []),
        (N("2.0"), [("quarantine", "split ratio mismatch")]),
        (None, [("warning", "split not confirmed by fallback source")]),
    ],
)
def test_split_ratio_cross_check(factor: Decimal | None, expected: list[tuple[str, str]]) -> None:
    assert [(f.severity, f.reason) for f in split_cross_check(1, 4, factor)] == expected


@pytest.mark.tc("TC-187")
@pytest.mark.parametrize(
    ("field", "value", "flagged"),
    [
        ("close", "1.2345", False),
        ("close", "1.23456", True),
        ("open", "1.23456", True),
        ("high", "1.23456", True),
        ("low", "1.23456", True),
    ],
)
def test_too_many_decimals(field: str, value: str, flagged: bool) -> None:
    prices = {"open": "1.2000", "high": "1.3000", "low": "1.1000", "close": "1.2000"} | {
        field: value
    }
    found = too_many_decimals(bar(prices["open"], prices["high"], prices["low"], prices["close"]))
    assert [f.reason for f in found] == (["price has more than 4 decimals"] if flagged else [])
    if flagged:
        assert found[0].values[field] == value  # the original text is kept
