"""Steps for features/read-api.feature."""

from __future__ import annotations

import inspect
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
import respx
import yaml
from pytest_bdd import given, parsers, then, when

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketdata import api
from strikelens.marketdata.api import MarketDataReader
from strikelens.marketdata.domain import ActionsResult, BarsResult, MembersResult, Session
from strikelens.marketdata.quality.quarantine import Quarantine
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import IntradayBarRow, Repository
from tests.fakes import FakeClock

D = date.fromisoformat


@dataclass
class ReadWorld:
    reader: MarketDataReader
    clock: FakeClock
    result: BarsResult | None = None
    error: Exception | None = None
    sids: dict[str, int] = field(default_factory=dict)  # tickers, and item IDs as item:...
    last_day: date | None = None  # the bar of the last "has a bar for" step
    actions: ActionsResult | None = None
    members: MembersResult | None = None
    calls: dict[str, object] = field(default_factory=dict)  # TC-101: result of each function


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
    parsers.re(
        r'I read the daily bars of (?P<symbols>[^"]+|"[^"]+") from "(?P<start>[^"]+)" '
        r'to "(?P<end>[^"]+)" with adjustment "(?P<adj>[^"]+)"$'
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
@then(parsers.parse('the notices include "{code}" for symbols "{symbols}" only'))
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


@then(
    parsers.re(
        r"I get (?P<result>the bar|no bar and a QUARANTINED_GAP notice|the \w+ bars"
        r"|no action|the dividend)$"
    )
)
def _get(read: ReadWorld, result: str) -> None:
    assert read.error is None, read.error
    assert read.result is not None or read.actions is not None
    if result == "the bar":
        assert read.result is not None
        assert len(read.result.bars) == 1
    elif result == "no bar and a QUARANTINED_GAP notice":
        assert read.result is not None
        assert read.result.bars == ()
        assert "QUARANTINED_GAP" in [n.code for n in read.result.notices]
    elif result in ("no action", "the dividend"):
        assert read.actions is not None
        kinds = [a.action_type for a in read.actions.actions]
        assert kinds == ([] if result == "no action" else ["cash_dividend"])
    elif result.startswith("the ") and result.endswith(" bars"):
        _got_bars(read, result.removeprefix("the ").removesuffix(" bars"))
    else:
        raise AssertionError(f"unknown result {result!r}")


# --- stale flag and as-of reads (TC-103, TC-104, TC-168, TC-194) -------------------------------


def _clean_bars(read: ReadWorld, ticker: str, last: str) -> None:
    _bars(read, ticker, "2026-03-02", last)


@given(parsers.re(r'(?P<ticker>\w+) has clean daily bars up to "(?P<last>[^"]+)"$'))
def _clean_up_to(read: ReadWorld, ticker: str, last: str) -> None:
    _clean_bars(read, ticker, last)


@given(
    parsers.re(
        r'(?P<ticker>\w+) has clean daily bars up to "(?P<last>[^"]+)", '
        r'and its "(?P<day>[^"]+)" bar is (?P<state>not stored|clean|quarantined)$'
    )
)
def _clean_up_to_with(read: ReadWorld, ticker: str, last: str, day: str, state: str) -> None:
    _clean_bars(read, ticker, last)
    if state == "quarantined":
        _quarantine_bar(read, ticker, D(day), read.reader.calendar.open_close_utc(D(day))[1])
    elif state == "clean":
        assert D(last) >= D(day)  # the bar is in the clean range


@then("the read does not fail")
def _no_fail(read: ReadWorld) -> None:
    assert read.error is None, read.error
    assert read.result is not None


@then(parsers.parse('the last complete session is "{day}"'))
def _last_complete(read: ReadWorld, day: str) -> None:
    assert read.result is not None
    assert read.result.last_complete_session == D(day)


@then(parsers.parse('the notices are "{text}"'))
def _notices_are(read: ReadWorld, text: str) -> None:
    assert read.result is not None
    got = {n.code: n.symbols for n in read.result.notices}
    if text == "none":
        assert got == {}
        return
    codes, _, symbols = text.partition(" for ")
    assert sorted(got) == sorted(c.strip() for c in codes.split(","))
    assert got["STALE_DATA"] == tuple(s.strip() for s in symbols.split(" and "))


def _write_bar(read: ReadWorld, ticker: str, day: date, close: str, at: datetime) -> None:
    repo = Repository(read.reader.store)
    sid = read.sids.get(ticker)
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
    p = Decimal(close)
    saved = read.clock.now()
    read.clock.set(at)
    repo.upsert_daily_bar(sid, day, (p, p, p, p), 1000, source="test", retrieved_at=at, run_id=None)
    read.clock.set(saved)


@given(parsers.parse('{ticker} has a bar for "{day}" with close "{close}" retrieved at "{at}"'))
def _bar_at(read: ReadWorld, ticker: str, day: str, close: str, at: str) -> None:
    _write_bar(read, ticker, D(day), close, _utc(at))
    read.last_day = D(day)


@given(parsers.parse('that bar was corrected to close "{close}" at "{at}"'))
def _corrected(read: ReadWorld, close: str, at: str) -> None:
    assert read.last_day is not None
    _write_bar(read, "AAA", read.last_day, close, _utc(at))


@when(
    parsers.parse(
        'I read the daily bars of {ticker} from "{start}" to "{end}" with adjustment "{adj}" '
        'as of "{as_of}"'
    )
)
def _read_range_as_of(
    read: ReadWorld, ticker: str, start: str, end: str, adj: str, as_of: str
) -> None:
    _call(read, [ticker], D(start), D(end), adjustment=adj, as_of=_utc(as_of))


@then(parsers.parse('the close of "{day}" is "{close}"'))
def _close_is(read: ReadWorld, day: str, close: str) -> None:
    assert read.result is not None
    closes = {b.session_date: b.close for b in read.result.bars}
    assert closes.get(D(day)) == (None if close == "none" else Decimal(close))


@given(parsers.parse('{ticker} has a cash dividend "{amount}" with ex-date "{ex}" known at "{at}"'))
def _dividend(read: ReadWorld, ticker: str, amount: str, ex: str, at: str) -> None:
    repo = Repository(read.reader.store)
    known = _utc(at)
    sid = repo.ensure_security(
        ticker,
        security_type="stock",
        name=ticker,
        source="test",
        retrieved_at=known,
        valid_from=D("2024-01-02"),
    )
    repo.upsert_action(
        sid,
        action_type="cash_dividend",
        ex_date=D(ex),
        source="test",
        retrieved_at=known,
        known_at=known,
        cash_amount=Decimal(amount),
    )


@when(parsers.parse('I read the corporate actions of {ticker} for {year:d} as of "{as_of}"'))
def _read_actions(read: ReadWorld, ticker: str, year: int, as_of: str) -> None:
    with api.use_reader(read.reader):
        read.actions = api.get_corporate_actions(
            [ticker], date(year, 1, 1), date(year, 12, 31), as_of=_utc(as_of)
        )


# --- the functions of the contract (TC-101) ----------------------------------------------------

CONTRACT: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    # function: (parameter names in order, keyword-only names)
    "get_daily_bars": (("symbols", "start", "end", "adjustment", "as_of"), ("adjustment", "as_of")),
    "get_intraday_bars": (
        ("symbols", "start_utc", "end_utc", "interval", "adjustment", "as_of"),
        ("interval", "adjustment", "as_of"),
    ),
    "get_corporate_actions": (("symbols", "start", "end", "as_of"), ("as_of",)),
    "get_index_members": (("index_code", "on"), ()),
    "get_universe": (("name", "on"), ()),
    "is_session": (("day",), ()),
    "sessions": (("start", "end"), ()),
    "session_open_close": (("day",), ()),
    "last_closed_session": (("now",), ()),
}


@given("a store with the standard fixture data")
def _standard_data(read: ReadWorld) -> None:
    read.clock.set(_utc("2026-03-06T23:00:00Z"))
    _bars(read, "AAA", "2026-03-02", "2026-03-06")
    repo = Repository(read.reader.store)
    sid = read.sids["AAA"]
    start = _utc("2026-03-05T14:30:00Z")
    p = Decimal("11.0000")
    rows = [
        IntradayBarRow(sid, "5m", start + timedelta(minutes=5 * i), (p, p, p, p), 400, "test", OLD)
        for i in range(3)
    ]
    repo.write_intraday_bars(rows, None)
    repo.upsert_action(
        sid,
        action_type="split",
        ex_date=D("2026-03-04"),
        source="test",
        retrieved_at=OLD,
        known_at=OLD,
        split_from=1,
        split_to=2,
    )
    repo.open_member("SP500", sid, D("2026-03-01"), source="test", retrieved_at=OLD)


OLD = datetime(2024, 1, 2, tzinfo=UTC)


@when("I call each read function with fixture inputs")
def _call_each(read: ReadWorld) -> None:
    mon, fri = D("2026-03-02"), D("2026-03-06")
    with api.use_reader(read.reader):
        read.calls = {
            "get_daily_bars": api.get_daily_bars(["AAA"], mon, fri, adjustment="raw"),
            "get_intraday_bars": api.get_intraday_bars(
                ["AAA"],
                _utc("2026-03-05T14:30:00Z"),
                _utc("2026-03-05T14:45:00Z"),
                interval="5m",
                adjustment="raw",
            ),
            "get_corporate_actions": api.get_corporate_actions(["AAA"], mon, fri),
            "get_index_members": api.get_index_members("SP500", D("2026-03-05")),
            "get_universe": api.get_universe("default", D("2026-03-05")),
            "is_session": api.is_session(mon),
            "sessions": api.sessions(mon, fri),
            "session_open_close": api.session_open_close(mon),
            "last_closed_session": api.last_closed_session(),
        }


@then("each function has the parameters of contracts/read-api.md")
def _parameters(read: ReadWorld) -> None:
    for name, (expected, _) in CONTRACT.items():
        function = getattr(api, name)
        assert tuple(inspect.signature(function).parameters) == expected, name


@then('"adjustment" is a keyword-only parameter')
def _keyword_only(read: ReadWorld) -> None:
    for name, (_, keyword_only) in CONTRACT.items():
        parameters = inspect.signature(getattr(api, name)).parameters
        for parameter in parameters.values():
            is_keyword_only = parameter.kind is inspect.Parameter.KEYWORD_ONLY
            assert is_keyword_only == (parameter.name in keyword_only), (name, parameter.name)
    for name in ("get_daily_bars", "get_intraday_bars"):
        assert inspect.signature(getattr(api, name)).parameters["adjustment"].kind is (
            inspect.Parameter.KEYWORD_ONLY
        )


@then("each call returns its result type with the expected fixture value")
def _results(read: ReadWorld) -> None:
    c = read.calls
    daily = c["get_daily_bars"]
    assert isinstance(daily, BarsResult) and daily.adjustment == "raw"
    assert len(daily.bars) == 5 and daily.bars[0].close == Decimal("12.0000")
    intraday = c["get_intraday_bars"]
    assert isinstance(intraday, BarsResult)
    assert [b.start_utc for b in intraday.bars] == [
        _utc("2026-03-05T14:30:00Z"),
        _utc("2026-03-05T14:35:00Z"),
        _utc("2026-03-05T14:40:00Z"),
    ]
    actions = c["get_corporate_actions"]
    assert isinstance(actions, ActionsResult)
    assert [(a.symbol, a.action_type, a.ex_date) for a in actions.actions] == [
        ("AAA", "split", D("2026-03-04"))
    ]
    members = c["get_index_members"]
    assert isinstance(members, MembersResult) and members.symbols == ("AAA",)
    universe = c["get_universe"]
    assert isinstance(universe, MembersResult) and universe.symbols == ("AAA",)
    assert c["is_session"] is True
    listed = c["sessions"]
    assert isinstance(listed, tuple) and all(isinstance(x, Session) for x in listed)
    assert [x.day for x in listed] == [D(f"2026-03-0{n}") for n in range(2, 7)]
    assert c["session_open_close"] == (_utc("2026-03-02T14:30:00Z"), _utc("2026-03-02T21:00:00Z"))
    assert c["last_closed_session"] == D("2026-03-06")


@then("no HTTP request was made")
def _no_http(http: respx.MockRouter) -> None:
    assert http.calls.call_count == 0


# TC-198 (FR-032c): a short reader for one block of work.


@given(parsers.parse('a store file on disk with daily bars of {ticker} from "{start}" to "{end}"'))
def _file_bars(read: ReadWorld, ticker: str, start: str, end: str) -> None:
    _bars(read, ticker, start, end)


@when(parsers.parse("I read the daily bars of {ticker} inside an open_reader block on that file"))
def _read_open_reader(
    read: ReadWorld,
    ticker: str,
    config_dict: dict[str, object],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    store = read.reader.store
    data = dict(config_dict)
    data["store"] = {"path": str(store.path)}
    config_file = tmp_path / "marketdata.yaml"
    config_file.write_text(yaml.safe_dump(data), encoding="utf-8")
    monkeypatch.setenv("STRIKELENS_CONFIG", str(config_file))
    store.close()  # the writer of the fixture; a second close is safe
    with api.open_reader(store.path, clock=read.clock):
        read.result = api.get_daily_bars(
            [ticker], date(2026, 3, 2), date(2026, 3, 6), adjustment="raw"
        )


@then("after the block a writer can open the store file")
def _writer_after_block(read: ReadWorld) -> None:
    writer = Store.open(read.reader.store.path, writer=True, clock=read.clock)
    writer.close()
