"""Steps for features/read-api.feature."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, then, when

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketdata import api
from strikelens.marketdata.api import MarketDataReader
from strikelens.marketdata.domain import BarsResult
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.fakes import FakeClock

D = date.fromisoformat


@dataclass
class ReadWorld:
    reader: MarketDataReader
    clock: FakeClock
    result: BarsResult | None = None
    error: Exception | None = None
    sids: dict[str, int] = field(default_factory=dict)


@pytest.fixture
def read(store: Store, clock: FakeClock) -> ReadWorld:
    return ReadWorld(MarketDataReader(store, XnysCalendar(), clock), clock)


def _symbols(text: str) -> list[str]:
    return [s.strip() for s in text.split(",")]


@given(parsers.parse('the clock is frozen at "{moment}"'))
def _clock(read: ReadWorld, moment: str) -> None:
    read.clock.set(datetime.fromisoformat(moment.replace("Z", "+00:00")))


@given(parsers.parse('{ticker} has daily bars from "{start}" to "{end}"'))
def _bars(read: ReadWorld, ticker: str, start: str, end: str) -> None:
    repo = Repository(read.reader.store)
    cal = read.reader.calendar
    first = D(start)
    sid = repo.ensure_security(
        ticker,
        security_type="stock",
        name=ticker,
        source="test",
        retrieved_at=cal.open_close_utc(first)[1],
        valid_from=first,
    )
    read.sids[ticker] = sid
    for session in cal.sessions(first, D(end)):
        p = Decimal("10.0000") + session.day.day
        repo.upsert_daily_bar(
            sid,
            session.day,
            (p, p, p, p),
            1000,
            source="test",
            retrieved_at=session.close_utc,
            run_id=None,
        )


def _call(read: ReadWorld, symbols: list[str], start: date, end: date, **kwargs: object) -> None:
    try:
        with api.use_reader(read.reader):
            read.result = api.get_daily_bars(symbols, start, end, **kwargs)  # type: ignore[arg-type]
    except Exception as exc:  # the Then steps check the error
        read.error = exc


@when(
    parsers.parse(
        'I read the daily bars of {symbols} from "{start}" to "{end}" with adjustment "{adj}"'
    )
)
def _read(read: ReadWorld, symbols: str, start: str, end: str, adj: str) -> None:
    _call(read, _symbols(symbols.strip('"')), D(start), D(end), adjustment=adj)


@when(
    parsers.parse('I read the daily bars of {symbols} from "{start}" to "{end}" with no adjustment')
)
def _read_no_adj(read: ReadWorld, symbols: str, start: str, end: str) -> None:
    _call(read, _symbols(symbols.strip('"')), D(start), D(end))


@when(parsers.parse('I read the daily bars of {symbols} with the plain string adjustment "{adj}"'))
def _read_plain(read: ReadWorld, symbols: str, adj: str) -> None:
    _call(read, _symbols(symbols.strip('"')), D("2026-03-02"), D("2026-03-06"), adjustment=adj)


@then(parsers.parse('the read fails with "{error}"'))
def _fails(read: ReadWorld, error: str) -> None:
    assert read.error is not None and type(read.error).__name__ == error


@then(parsers.parse('the error message contains "{a}", "{b}" and "{c}"'))
def _message(read: ReadWorld, a: str, b: str, c: str) -> None:
    text = str(read.error)
    assert all(f'"{x}"' in text for x in (a, b, c)), text


@then(parsers.parse('the result adjustment is "{adj}"'))
def _adjustment(read: ReadWorld, adj: str) -> None:
    assert read.error is None, read.error
    assert read.result is not None and read.result.adjustment == adj


@then(parsers.parse("I get the {ticker} bars"))
def _got_bars(read: ReadWorld, ticker: str) -> None:
    assert read.result is not None
    sessions = [s.day for s in read.reader.calendar.sessions(D("2026-03-02"), D("2026-03-06"))]
    assert [(b.symbol, b.session_date) for b in read.result.bars] == [(ticker, d) for d in sessions]


@then(parsers.parse('the notices include "{code}" for symbols "{symbols}"'))
def _notice(read: ReadWorld, code: str, symbols: str) -> None:
    assert read.result is not None
    match = [n for n in read.result.notices if n.code == code]
    assert match and match[0].symbols == tuple(_symbols(symbols))
