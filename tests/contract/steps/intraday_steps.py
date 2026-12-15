"""Steps for the api scenario of features/intraday.feature (TC-135)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from pytest_bdd import given, parsers, then, when

from strikelens.marketdata import api
from strikelens.marketdata.store.repositories import IntradayBarRow, Repository
from tests.contract.steps.read_api_steps import ReadWorld

D = date.fromisoformat
OLD = datetime(2024, 1, 2, tzinfo=UTC)


@given(parsers.parse('AAA has 5-minute bars on "{day}" with close {close}'))
def _five_minute_bars(read: ReadWorld, day: str, close: str) -> None:
    repo = Repository(read.reader.store)
    sid = repo.ensure_security(
        "AAA",
        security_type="stock",
        name="AAA",
        source="test",
        retrieved_at=OLD,
        valid_from=D("2024-01-02"),
    )
    read.sids["AAA"] = sid
    open_utc, close_utc = read.reader.calendar.open_close_utc(D(day))
    p = Decimal(close)
    rows = []
    t = open_utc
    while t < close_utc:
        rows.append(IntradayBarRow(sid, "5m", t, (p, p, p, p), 400, "test", close_utc))
        t += timedelta(minutes=5)
    repo.write_intraday_bars(rows, None)
    read.last_day = D(day)


@given(parsers.parse('a split {s_from:d}/{s_to:d} with ex-date "{ex}"'))
def _split(read: ReadWorld, s_from: int, s_to: int, ex: str) -> None:
    Repository(read.reader.store).upsert_action(
        read.sids["AAA"],
        action_type="split",
        ex_date=D(ex),
        source="test",
        retrieved_at=OLD,
        known_at=OLD,
        split_from=s_from,
        split_to=s_to,
    )


def _read(read: ReadWorld, day: str, **kwargs: object) -> None:
    open_utc, close_utc = read.reader.calendar.open_close_utc(D(day))
    read.error = None
    try:
        with api.use_reader(read.reader):
            read.result = api.get_intraday_bars(
                ["AAA"],
                open_utc,
                close_utc,
                interval="5m",
                **kwargs,  # type: ignore[arg-type]
            )
    except Exception as exc:  # the Then steps check the error
        read.error = exc


@when(parsers.parse('I read the 5-minute bars of AAA for "{day}" with no adjustment'))
def _read_no_adj(read: ReadWorld, day: str) -> None:
    _read(read, day)


@when(parsers.parse('I read the 5-minute bars of AAA for "{day}" with adjustment "{adj}"'))
def _read_adj(read: ReadWorld, day: str, adj: str) -> None:
    _read(read, day, adjustment=adj)


@then(
    parsers.parse('the read fails with "{error}" and the message contains "{a}", "{b}" and "{c}"')
)
def _fails_naming(read: ReadWorld, error: str, a: str, b: str, c: str) -> None:
    assert read.error is not None and type(read.error).__name__ == error
    assert all(word in str(read.error) for word in (a, b, c))


@then(parsers.parse("the close is {close}"))
def _close(read: ReadWorld, close: str) -> None:
    assert read.error is None, read.error
    assert read.result is not None and read.result.bars
    assert {b.close for b in read.result.bars} == {Decimal(close)}
