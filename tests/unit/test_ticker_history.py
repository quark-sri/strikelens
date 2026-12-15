"""Ticker resolution on a date (tasks T016; features/universe.feature)."""

from __future__ import annotations

from datetime import date

import pytest

from strikelens.marketdata.domain import InvalidRequestError, TickerPeriod, TickerPeriods


def periods(*items: tuple[str, int, str, str | None]) -> TickerPeriods:
    out = TickerPeriods()
    for ticker, sid, start, end in items:
        out.add(
            TickerPeriod(
                ticker, sid, date.fromisoformat(start), date.fromisoformat(end) if end else None
            )
        )
    return out


@pytest.mark.tc("TC-022")
@pytest.mark.parametrize(
    ("day", "sid"),
    [
        ("2017-06-01", 1),
        ("2018-04-30", 1),
        ("2018-05-01", None),
        ("2020-01-02", None),
        ("2022-01-02", None),
        ("2022-01-03", 2),
        ("2022-06-01", 2),
    ],
)
def test_reused_ticker_resolves_on_each_date(day: str, sid: int | None) -> None:
    p = periods(("ABC", 1, "2016-12-15", "2018-05-01"), ("ABC", 2, "2022-01-03", None))
    assert p.resolve("ABC", date.fromisoformat(day)) == sid


@pytest.mark.tc("TC-023")
@pytest.mark.parametrize(
    ("existing", "new"),
    [
        (("ABC", 1, "2016-12-15", None), ("ABC", 2, "2020-01-02", None)),
        (("ABC", 1, "2016-12-15", "2020-01-02"), ("ABD", 1, "2019-06-03", None)),
    ],
)
def test_overlapping_periods_are_rejected(
    existing: tuple[str, int, str, str | None], new: tuple[str, int, str, str | None]
) -> None:
    p = periods(existing)
    before = p.all()
    ticker, sid, start, end = new
    with pytest.raises(InvalidRequestError, match="overlap"):
        p.add(
            TickerPeriod(
                ticker,
                sid,
                date.fromisoformat(start),
                None if end is None else date.fromisoformat(end),
            )
        )
    assert p.all() == before
