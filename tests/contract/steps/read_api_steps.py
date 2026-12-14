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
from strikelens.marketdata.quality.quarantine import Quarantine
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
    sids: dict[str, int] = field(default_factory=dict)  # tickers, and item IDs as item:...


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


def _got_bars(read: ReadWorld, ticker: str) -> None:
    assert read.result is not None
    sessions = [s.day for s in read.reader.calendar.sessions(D("2026-03-02"), D("2026-03-06"))]
    assert [(b.symbol, b.session_date) for b in read.result.bars] == [(ticker, d) for d in sessions]


@then(parsers.parse('the notices include "{code}" for symbols "{symbols}"'))
def _notice(read: ReadWorld, code: str, symbols: str) -> None:
    assert read.result is not None
    match = [n for n in read.result.notices if n.code == code]
    assert match and match[0].symbols == tuple(_symbols(symbols))


# --- quarantine in reads (TC-100, TC-169) ------------------------------------------------------


def _quarantine_bar(read: ReadWorld, ticker: str, day: date, at: datetime) -> int:
    repo = Repository(read.reader.store)
    sid = read.sids.get(ticker) or repo.resolve_latest(ticker)
    if sid is None:
        sid = repo.ensure_security(
            ticker,
            security_type="stock",
            name=ticker,
            source="test",
            retrieved_at=at,
            valid_from=day,
        )
        read.sids[ticker] = sid
    p = Decimal("10.0000")
    repo.upsert_daily_bar(sid, day, (p, p, p, p), 1000, source="test", retrieved_at=at, run_id=None)
    repo.set_bar_status(sid, day, "quarantined", "invalid OHLC values")
    saved = read.clock.now()
    read.clock.set(at)
    item = repo.add_quality_item(
        sid=sid,
        target="daily_bar",
        target_key={"session_date": day.isoformat()},
        check_name="invalid_ohlc",
        severity="quarantine",
        reason="invalid OHLC values",
        values={},
        run_id=None,
    )
    read.clock.set(saved)
    assert item is not None
    return item


@given(parsers.parse('the {ticker} bar of "{day}" is quarantined'))
def _quarantined(read: ReadWorld, ticker: str, day: str) -> None:
    _quarantine_bar(read, ticker, D(day), read.reader.calendar.open_close_utc(D(day))[1])


@given(parsers.parse('the {ticker} bar of "{day}" was quarantined at "{at}"'))
def _quarantined_at(read: ReadWorld, ticker: str, day: str, at: str) -> None:
    read.sids[f"item:{ticker}:{day}"] = _quarantine_bar(read, ticker, D(day), _utc(at))


@given(parsers.parse('the owner accepted it at "{at}"'))
def _accepted_at(read: ReadWorld, at: str) -> None:
    item_id = next(v for k, v in read.sids.items() if k.startswith("item:"))
    saved = read.clock.now()
    read.clock.set(_utc(at))
    Quarantine(Repository(read.reader.store)).accept(item_id, user="owner1", note="ok")
    read.clock.set(saved)


def _utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@when(
    parsers.parse(
        'I read the daily bars of {ticker} for "{day}" with adjustment "{adj}" as of "{as_of}"'
    )
)
def _read_as_of(read: ReadWorld, ticker: str, day: str, adj: str, as_of: str) -> None:
    _call(read, [ticker], D(day), D(day), adjustment=adj, as_of=_utc(as_of))


@then(parsers.parse('I get bars for "{days}"'))
def _bars_for(read: ReadWorld, days: str) -> None:
    assert read.result is not None
    assert [b.session_date for b in read.result.bars] == [D(d) for d in _symbols(days)]


@then(parsers.parse('the only notice is "{code}" for symbols "{symbols}" and dates "{dates}"'))
def _only_notice(read: ReadWorld, code: str, symbols: str, dates: str) -> None:
    assert read.result is not None
    assert [(n.code, n.symbols, n.dates) for n in read.result.notices] == [
        (code, tuple(_symbols(symbols)), tuple(D(d) for d in _symbols(dates)))
    ]


@then(parsers.re(r"I get (?P<result>the bar|no bar and a QUARANTINED_GAP notice|the \w+ bars)$"))
def _get(read: ReadWorld, result: str) -> None:
    assert read.error is None, read.error
    assert read.result is not None
    if result == "the bar":
        assert len(read.result.bars) == 1
    elif result == "no bar and a QUARANTINED_GAP notice":
        assert read.result.bars == ()
        assert "QUARANTINED_GAP" in [n.code for n in read.result.notices]
    elif result.startswith("the ") and result.endswith(" bars"):
        _got_bars(read, result.removeprefix("the ").removesuffix(" bars"))
    else:
        raise AssertionError(f"unknown result {result!r}")
