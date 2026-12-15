"""Steps for the api scenarios of features/status.feature (TC-120 to TC-123, TC-182)."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pytest
from pytest_bdd import given, parsers, then, when

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import DailyBarRow, Repository
from tests.contract.steps.common_steps import CliWorld, run_cli
from tests.fakes import FakeClock

D = date.fromisoformat
CAL = XnysCalendar()
OLD = datetime.fromisoformat("2000-01-01T00:00:00+00:00")


def utc(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


@contextmanager
def _repo(world: CliWorld, clock: FakeClock) -> Iterator[Repository]:
    store = Store.open(world.db_path, writer=True, clock=clock)
    try:
        yield Repository(store)
    finally:
        store.close()


def _security(repo: Repository, ticker: str, first: date, kind: str = "stock") -> int:
    return repo.ensure_security(
        ticker, security_type=kind, name=ticker, source="test", retrieved_at=OLD, valid_from=first
    )


def _bars(repo: Repository, sid: int, first: date, last: date, source: str = "alpaca") -> None:
    p = Decimal("10.0000")
    rows = [
        DailyBarRow(sid, s.day, (p, p, p, p), 1000, source, s.close_utc)
        for s in CAL.sessions(first, last)
    ]
    repo.write_daily_bars(rows, None)


def _item(repo: Repository, sid: int, check: str, severity: str, reason: str, day: str) -> None:
    repo.add_quality_item(
        sid=sid,
        target="daily_bar",
        target_key={"session_date": day},
        check_name=check,
        severity=severity,
        reason=reason,
        values={},
        run_id=None,
    )


def _json(world: CliWorld) -> Any:
    assert world.result is not None
    assert world.result.exit_code == 0, world.result.output
    return json.loads(world.result.output)


@given(parsers.parse('the clock is frozen at "{moment}"'))
def _frozen(clock: FakeClock, moment: str) -> None:
    clock.set(utc(moment))


@given(parsers.parse('AAA has bars from "{first}" to "{last}" from source "{source}"'))
def _aaa_bars(world: CliWorld, clock: FakeClock, first: str, last: str, source: str) -> None:
    with _repo(world, clock) as repo:
        _bars(repo, _security(repo, "AAA", D(first)), D(first), D(last), source)


@given(parsers.parse('the last run ended at "{at}"'))
def _last_run(world: CliWorld, clock: FakeClock, at: str) -> None:
    saved = clock.now()
    clock.set(utc(at))
    with _repo(world, clock) as repo:
        repo.finish_run(repo.start_run("refresh", "v"), "succeeded", counts={})
    clock.set(saved)


@given(
    parsers.parse(
        'AAA has 1 gap, 1 open item "{reason}" on "{day}" and a split {s_from:d}/{s_to:d} on "{ex}"'
    )
)
def _aaa_items(
    world: CliWorld, clock: FakeClock, reason: str, day: str, s_from: int, s_to: int, ex: str
) -> None:
    with _repo(world, clock) as repo:
        sid = repo.resolve_latest("AAA")
        assert sid is not None
        _item(repo, sid, "gap", "gap", "missing session", "2025-01-02")
        _item(repo, sid, "large_move", "quarantine", reason, day)
        repo.upsert_action(
            sid,
            action_type="split",
            ex_date=D(ex),
            source="test",
            retrieved_at=OLD,
            known_at=OLD,
            split_from=s_from,
            split_to=s_to,
        )


@given("AAA is a member of SP500 and R1000")
def _aaa_member(world: CliWorld, clock: FakeClock) -> None:
    with _repo(world, clock) as repo:
        sid = repo.resolve_latest("AAA")
        assert sid is not None
        for index in ("SP500", "R1000"):
            repo.open_member(index, sid, D("2016-12-15"), source="test", retrieved_at=OLD)


@given(parsers.parse('full history starts on "{sp}" for SP500 and on "{r1}" for R1000'))
def _coverage(world: CliWorld, clock: FakeClock, sp: str, r1: str) -> None:
    with _repo(world, clock) as repo:
        repo.set_coverage("SP500", D(sp), "change_list")
        repo.set_coverage("R1000", D(r1), "snapshots")


@then(parsers.parse('the first bar is "{first}" and the last bar is "{last}"'))
def _first_last(world: CliWorld, first: str, last: str) -> None:
    data = _json(world)
    assert (data["first_bar"], data["last_bar"]) == (first, last)


@then(parsers.parse('the last refresh is "{et}" and the source is "{source}"'))
def _refresh(world: CliWorld, et: str, source: str) -> None:
    data = _json(world)
    assert (data["last_refresh_et"], data["source"]) == (et, source)


@then("it shows 1 gap and the open item with its date and reason")
def _gap_item(world: CliWorld) -> None:
    data = _json(world)
    assert data["gaps"] == 1
    assert [(i["date"], i["reason"]) for i in data["open_items"]] == [
        ("2024-08-05", "unexplained large move")
    ]


@then(
    parsers.parse(
        'it shows the split with split_from {s_from:d} and split_to {s_to:d} (text "{text}")'
    )
)
def _split(world: CliWorld, s_from: int, s_to: int, text: str) -> None:
    splits = [a for a in _json(world)["actions"] if a["action_type"] == "split"]
    assert [(a["split_from"], a["split_to"], a["text"]) for a in splits] == [(s_from, s_to, text)]


@then("it shows the indexes SP500 and R1000, with a SURVIVORSHIP_BIAS notice for R1000")
def _indexes(world: CliWorld) -> None:
    data = _json(world)
    assert {i["index"] for i in data["indexes"]} == {"SP500", "R1000"}
    bias = [n for n in data["notices"] if n["code"] == "SURVIVORSHIP_BIAS"]
    assert len(bias) == 1 and "R1000" in bias[0]["text"] and "SP500" not in bias[0]["text"]


@then(parsers.parse('the output is "{text}"'))
def _output_is(world: CliWorld, text: str) -> None:
    assert world.result is not None
    assert world.result.output.splitlines()[0] == text


@given(parsers.parse('GGG is delisted on "{day}" with complete history'))
def _ggg(world: CliWorld, clock: FakeClock, day: str) -> None:
    with _repo(world, clock) as repo:
        sid = _security(repo, "GGG", D("2019-05-01"))
        _bars(repo, sid, D("2019-05-01"), D(day))
        repo.update_security(sid, delisted_on=D(day), history_status="complete")


@given(parsers.parse('SPY has bars to "{last}" and no membership'))
def _spy(world: CliWorld, clock: FakeClock, last: str) -> None:
    with _repo(world, clock) as repo:
        _bars(repo, _security(repo, "SPY", D("2026-03-02"), "etf"), D("2026-03-02"), D(last))


@then(parsers.parse('it shows delisted "{day}", last bar "{last}" and history "{history}"'))
def _delisted(world: CliWorld, day: str, last: str, history: str) -> None:
    data = _json(world)
    assert (data["delisted_on"], data["last_bar"], data["history_status"]) == (day, last, history)


@then("it shows no indexes and no SURVIVORSHIP_BIAS notice")
def _no_indexes(world: CliWorld) -> None:
    data = _json(world)
    assert data["indexes"] == []
    assert all(n["code"] != "SURVIVORSHIP_BIAS" for n in data["notices"])


# --- summary (TC-122) ----------------------------------------------------------------------


SUMMARY_FIVE = {
    "AAA": ("2026-03-10", None),
    "BBB": ("2026-03-06", None),
    "CCC": ("2026-03-10", ("gap", "gap")),
    "DDD": ("2026-03-10", ("invalid_ohlc", "quarantine")),
    "EEE": ("2026-03-10", ("stale_price", "warning")),
}


@given(
    parsers.parse(
        'the store state "summary_five_symbols" and a last refresh with result "{result}"'
    )
)
def _summary_state(world: CliWorld, clock: FakeClock, result: str) -> None:
    with _repo(world, clock) as repo:
        for ticker, (last, item) in SUMMARY_FIVE.items():
            sid = _security(repo, ticker, D("2026-03-02"))
            _bars(repo, sid, D("2026-03-02"), D(last))
            if item is not None:
                _item(repo, sid, item[0], item[1], item[0], "2026-03-09")
        repo.finish_run(repo.start_run("refresh", "v"), result, counts={})  # type: ignore[arg-type]


@then(
    parsers.parse(
        "the counts are current {current:d}, stale {stale:d}, with gaps {gaps:d}, "
        "with quarantine {quarantine:d} and with stale price {stale_price:d}"
    )
)
def _counts(
    world: CliWorld, current: int, stale: int, gaps: int, quarantine: int, stale_price: int
) -> None:
    counts = _json(world)["counts"]
    assert (
        counts["current"],
        counts["stale"],
        counts["with_gaps"],
        counts["with_quarantine"],
        counts["with_stale_price"],
    ) == (current, stale, gaps, quarantine, stale_price)


@then(parsers.parse('the last refresh result is "{result}"'))
def _last_refresh(world: CliWorld, result: str) -> None:
    assert _json(world)["last_runs"]["refresh"]["result"] == result


# --- timing (TC-123) -----------------------------------------------------------------------


@pytest.fixture
def timing() -> dict[str, float]:
    return {}


@given("a generated store with 1100 symbols and 2520 bars each")
def _big_store(world: CliWorld, clock: FakeClock) -> None:
    with _repo(world, clock) as repo:
        for i in range(1100):
            _security(repo, f"S{i:04d}", D("2016-12-15"))
        repo.store.query(
            "INSERT INTO daily_bar (sid, session_date, open, high, low, close, volume, source, "
            "retrieved_at) SELECT s.sid, DATE '2016-12-15' + CAST(d.n AS INTEGER), 10, 10, 10, 10, "
            "1000, 'gen', TIMESTAMPTZ '2020-01-01 00:00:00+00' FROM security s, range(2520) d(n)"
        )


@when('I time "data status" for one symbol in process')
def _time_status(
    world: CliWorld, clock: FakeClock, monkeypatch: pytest.MonkeyPatch, timing: dict[str, float]
) -> None:
    started = time.perf_counter()
    run_cli(world, "strikelens data status S0550 --json", monkeypatch, clock)
    timing["seconds"] = time.perf_counter() - started
    assert world.result is not None and world.result.exit_code == 0, world.result.output


@then("it takes less than 2 seconds")
def _fast(timing: dict[str, float]) -> None:
    assert timing["seconds"] < 2.0, timing
