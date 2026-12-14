"""Steps for the CLI scenarios of features/quarantine.feature and the check command."""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from pytest_bdd import given, parsers, then, when

from strikelens.calendar.xnys import XnysCalendar
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.contract.steps.common_steps import CliWorld, run_cli
from tests.fakes import FakeClock

D = date.fromisoformat


@contextmanager
def _repo(world: CliWorld, clock: FakeClock) -> Iterator[Repository]:
    store = Store.open(world.db_path, writer=True, clock=clock)
    try:
        yield Repository(store)
    finally:
        store.close()


def _bars(repo: Repository, ticker: str, days: list[date]) -> int:
    cal = XnysCalendar()
    sid = repo.ensure_security(
        ticker,
        security_type="stock",
        name=ticker,
        source="test",
        retrieved_at=cal.open_close_utc(days[0])[1],
        valid_from=days[0],
    )
    for d in days:
        p = Decimal("10.0000")
        repo.upsert_daily_bar(
            sid,
            d,
            (p, p, p, p),
            1000,
            source="test",
            retrieved_at=cal.open_close_utc(d)[1],
            run_id=None,
        )
    return sid


def _item(repo: Repository, sid: int, day: date, check: str = "invalid_ohlc") -> int:
    repo.set_bar_status(sid, day, "quarantined", "invalid OHLC values")
    item = repo.add_quality_item(
        sid=sid,
        target="daily_bar",
        target_key={"session_date": day.isoformat()},
        check_name=check,
        severity="quarantine",
        reason="invalid OHLC values",
        values={"open": "9.5000", "high": "9.0000", "low": "10.0000", "close": "9.5000"},
        run_id=None,
    )
    assert item is not None
    return item


SESSIONS = [
    D(d)
    for d in (
        "2026-03-02",
        "2026-03-03",
        "2026-03-04",
        "2026-03-05",
        "2026-03-06",
        "2026-03-09",
        "2026-03-10",
    )
]


@pytest.fixture
def items() -> dict[str, Any]:
    return {}


@given("a store with 2 open items and 1 accepted item")
def _two_open(world: CliWorld, clock: FakeClock, items: dict[str, Any]) -> None:
    with _repo(world, clock) as repo:
        sid = _bars(repo, "AAA", SESSIONS)
        items["open"] = [_item(repo, sid, SESSIONS[0]), _item(repo, sid, SESSIONS[1])]
        accepted = _item(repo, sid, SESSIONS[2])
        repo.decide_item(accepted, "accepted", decided_by="owner1", note="ok")


@given("one open invalid-OHLC item and a valid replacement file")
def _one_open(world: CliWorld, clock: FakeClock, items: dict[str, Any]) -> None:
    with _repo(world, clock) as repo:
        sid = _bars(repo, "AAA", SESSIONS)
        items["open"] = [_item(repo, sid, SESSIONS[-1])]
    path = world.tmp / "corrected.json"
    path.write_text(
        json.dumps(
            {
                "open": "10.0000",
                "high": "10.5000",
                "low": "9.8000",
                "close": "10.2000",
                "volume": 500000,
            }
        ),
        encoding="utf-8",
    )
    items["file"] = path


@given("a store with one missing session and no open item for it")
def _missing_session(world: CliWorld, clock: FakeClock) -> None:
    with _repo(world, clock) as repo:
        _bars(repo, "AAA", [d for d in SESSIONS if d != D("2026-03-05")])


def _json(world: CliWorld) -> Any:
    assert world.result is not None
    return json.loads(world.result.output)


@then(parsers.parse("the list has {count:d} items with check, reason and values"))
def _list(world: CliWorld, count: int) -> None:
    listed = _json(world)["items"]
    assert len(listed) == count
    assert all(i["check"] and i["reason"] and i["values"] for i in listed)


@when(parsers.parse('I run "strikelens data quarantine accept <id> --note ok" for an open item'))
def _accept(
    world: CliWorld, items: dict[str, Any], monkeypatch: pytest.MonkeyPatch, clock: FakeClock
) -> None:
    run_cli(
        world, f"strikelens data quarantine accept {items['open'][0]} --note ok", monkeypatch, clock
    )


@when(
    parsers.parse(
        'I run "strikelens data quarantine accept <id>" with no note for the other open item'
    )
)
def _accept_no_note(
    world: CliWorld, items: dict[str, Any], monkeypatch: pytest.MonkeyPatch, clock: FakeClock
) -> None:
    run_cli(world, f"strikelens data quarantine accept {items['open'][1]}", monkeypatch, clock)


@then("that item stays open")
def _stays_open(world: CliWorld, clock: FakeClock, items: dict[str, Any]) -> None:
    with _repo(world, clock) as repo:
        item = repo.get_item(items["open"][1])
        assert item is not None and item["status"] == "open"


@when(
    parsers.parse('I run "strikelens data quarantine replace <id> --file <path> --note corrected"')
)
def _replace(
    world: CliWorld, items: dict[str, Any], monkeypatch: pytest.MonkeyPatch, clock: FakeClock
) -> None:
    item, path = items["open"][0], items["file"]
    command = f"strikelens data quarantine replace {item} --file {path} --note corrected"
    run_cli(world, command, monkeypatch, clock)


@then(parsers.parse('the item is "{status}"'))
def _item_status(world: CliWorld, clock: FakeClock, items: dict[str, Any], status: str) -> None:
    with _repo(world, clock) as repo:
        item = repo.get_item(items["open"][0])
        assert item is not None and item["status"] == status


@then(parsers.parse('"{command}" lists {count:d} items'))
def _lists(
    world: CliWorld, command: str, count: int, monkeypatch: pytest.MonkeyPatch, clock: FakeClock
) -> None:
    run_cli(world, command, monkeypatch, clock)
    assert len(_json(world)["items"]) == count


@then(parsers.parse('there is one run record with run type "{run_type}"'))
def _one_run(world: CliWorld, clock: FakeClock, run_type: str) -> None:
    with _repo(world, clock) as repo:
        assert [r.run_type for r in repo.runs()] == [run_type]


@then("there is one open gap item")
def _one_gap(world: CliWorld, clock: FakeClock) -> None:
    with _repo(world, clock) as repo:
        gaps = [i for i in repo.open_items() if i["check_name"] == "gap"]
        assert [g["target_key"] for g in gaps] == [{"session_date": "2026-03-05"}]
