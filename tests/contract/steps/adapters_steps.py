"""Steps for features/adapters.feature (the api scenario TC-156)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import httpx
import pytest
import respx
from pytest_bdd import given, parsers, then, when

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketdata.domain import RawBar
from strikelens.marketdata.ports import DailyBarSource
from tests.fakes import FakeClock, FakeDailyBarSource
from tests.vendor import ALPACA_DATA, alpaca


@dataclass
class PortWorld:
    clock: FakeClock = field(default_factory=lambda: FakeClock(datetime(2026, 3, 10, tzinfo=UTC)))
    source: DailyBarSource | None = None
    result: list[RawBar] = field(default_factory=list)


@pytest.fixture
def port() -> PortWorld:
    return PortWorld()


@given(parsers.parse('the clock is frozen at "{moment}"'))
def _clock(port: PortWorld, moment: str) -> None:
    port.clock.set(datetime.fromisoformat(moment.replace("Z", "+00:00")))


def _bar(day: date) -> RawBar:
    p = Decimal("10.0000")
    return RawBar("AAA", day, None, p, p, p, p, 1000, "fake", datetime(2026, 1, 1, tzinfo=UTC))


def _alpaca_row(day: date) -> dict[str, object]:
    midnight_et = datetime(day.year, day.month, day.day, 4, tzinfo=UTC)  # EDT after 2026-03-08
    t = midnight_et.strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"t": t, "o": 10.0, "h": 10.0, "l": 10.0, "c": 10.0, "v": 1000}


@given(parsers.parse('the {kind} has bars for AAA on "{d1}" and "{d2}"'))
def _source(port: PortWorld, kind: str, d1: str, d2: str, http: respx.MockRouter) -> None:
    days = [date.fromisoformat(d1), date.fromisoformat(d2)]
    calendar = XnysCalendar()
    if kind == "fake daily bar source":
        port.source = FakeDailyBarSource(
            "fake", [_bar(d) for d in days], clock=port.clock, calendar=calendar
        )
    elif kind == "Alpaca adapter with recorded responses":
        body = {"bars": {"AAA": [_alpaca_row(d) for d in days]}, "next_page_token": None}
        http.get(f"{ALPACA_DATA}/v2/stocks/bars").mock(
            return_value=httpx.Response(200, text=json.dumps(body))
        )
        port.source = alpaca(port.clock, calendar)
    else:
        raise AssertionError(f"unknown source {kind!r}")


@when(parsers.parse('it fetches daily bars of "{tickers}" from "{start}" to "{end}"'))
def _fetch(port: PortWorld, tickers: str, start: str, end: str) -> None:
    assert port.source is not None
    names = [t.strip() for t in tickers.split(",")]
    port.result = list(
        port.source.daily_bars(names, date.fromisoformat(start), date.fromisoformat(end))
    )


@then(parsers.parse('the result is only the AAA bar of "{day}"'))
def _only(port: PortWorld, day: str) -> None:
    assert [(b.ticker, b.session_date) for b in port.result] == [("AAA", date.fromisoformat(day))]


@then("the prices are Decimal values and retrieved_at is UTC")
def _types(port: PortWorld) -> None:
    for b in port.result:
        assert all(isinstance(x, Decimal) for x in (b.open, b.high, b.low, b.close))
        assert b.retrieved_at.utcoffset() == timedelta(0)


@then("ZZZZ gives no bar and no error")
def _no_zzzz(port: PortWorld) -> None:
    assert all(b.ticker != "ZZZZ" for b in port.result)
