"""Steps for the api scenarios of features/refresh.feature (TC-093, TC-165, TC-166, TC-167)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, then

from strikelens.calendar.xnys import XnysCalendar
from strikelens.cli import context as cli_context
from strikelens.cli.wiring import Sources
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.contract.steps.common_steps import CliWorld, run_cli
from tests.fakes import FakeClock, FakeDailyBarSource
from tests.ingest_support import bar

D = date.fromisoformat
CAL = XnysCalendar()
TABLES = (
    "security",
    "daily_bar",
    "bar_revision",
    "corporate_action",
    "quality_item",
    "ingestion_run",
)


@dataclass
class Vendors:
    """The fake sources of one scenario, and the table counts before the command."""

    primary: FakeDailyBarSource
    fallback: FakeDailyBarSource
    before: dict[str, int] = field(default_factory=dict)
    lock: Store | None = None


@pytest.fixture
def vendors(world: CliWorld, clock: FakeClock) -> Iterator[Vendors]:
    v = Vendors(
        FakeDailyBarSource("alpaca", [], clock=clock, calendar=CAL),
        FakeDailyBarSource("tiingo", [], clock=clock, calendar=CAL),
    )

    def use_fakes(app: cli_context.AppContext) -> None:
        app.sources_factory = lambda _: Sources(v.primary, v.fallback, None, None, None, None)

    world.hooks.append(use_fakes)
    yield v
    if v.lock is not None:
        v.lock.close()


def _counts(store: Store) -> dict[str, int]:
    return {t: int(store.one(f"SELECT count(*) FROM {t}")[0]) for t in TABLES}  # type: ignore[index]


def _snapshot(world: CliWorld, vendors: Vendors, clock: FakeClock) -> None:
    store = Store.open(world.db_path, writer=True, clock=clock)
    try:
        vendors.before = _counts(store)
    finally:
        store.close()


def _seed(world: CliWorld, clock: FakeClock, last: date) -> None:
    store = Store.open(world.db_path, writer=True, clock=clock)
    try:
        repo = Repository(store)
        first = D("2026-03-02")
        sid = repo.ensure_security(
            "AAA",
            security_type="stock",
            name="AAA",
            source="test",
            retrieved_at=CAL.open_close_utc(first)[1],
            valid_from=first,
        )
        p = Decimal("10.0000")
        for s in CAL.sessions(first, last):
            repo.upsert_daily_bar(
                sid, s.day, (p, p, p, p), 1000, source="test", retrieved_at=s.close_utc, run_id=None
            )
    finally:
        store.close()


@given(parsers.parse('the store has bars up to "{last}"'))
def _store_up_to(world: CliWorld, vendors: Vendors, clock: FakeClock, last: str) -> None:
    _seed(world, clock, D(last))
    _snapshot(world, vendors, clock)


@given(parsers.parse('the clock is frozen at "{moment}"'))
def _frozen(clock: FakeClock, moment: str) -> None:
    clock.set(datetime.fromisoformat(moment.replace("Z", "+00:00")))


@given("another ingest job holds the lock of the store")
def _locked(world: CliWorld, vendors: Vendors, clock: FakeClock) -> None:
    _seed(world, clock, D("2026-03-09"))
    vendors.lock = Store.open(world.db_path, writer=True, clock=clock)
    vendors.before = _counts(vendors.lock)


@given("recorded data with one bad bar")
def _one_bad_bar(world: CliWorld, vendors: Vendors, clock: FakeClock) -> None:
    _seed(world, clock, D("2026-03-09"))
    vendors.primary.add(bar("AAA", D("2026-03-10"), "0.0000"))


@given("both sources fail for all requests")
def _both_fail(world: CliWorld, vendors: Vendors, clock: FakeClock) -> None:
    _seed(world, clock, D("2026-03-09"))
    vendors.primary.fail = vendors.fallback.fail = True


@given("a store with a finished backfill")
def _finished_backfill(
    world: CliWorld, vendors: Vendors, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    vendors.primary.add(
        *(bar("AAA", s.day) for s in CAL.sessions(D("2026-03-02"), D("2026-03-10")))
    )
    run_cli(world, "strikelens data backfill --symbols AAA --from 2026-03-02", monkeypatch, clock)
    assert world.result is not None and world.result.exit_code == 0, world.result.output
    _snapshot(world, vendors, clock)


@given('a stopped backfill and a new "history.daily_years" value')
def _stopped_backfill(
    world: CliWorld, vendors: Vendors, clock: FakeClock, monkeypatch: pytest.MonkeyPatch
) -> None:
    vendors.primary.fail = vendors.fallback.fail = True
    run_cli(world, "strikelens data backfill --symbols AAA --from 2026-03-02", monkeypatch, clock)
    assert world.result is not None and world.result.exit_code == 2, world.result.output
    _snapshot(world, vendors, clock)
    world.config_data["history"]["daily_years"] += 1
    world.write_config()


@then(parsers.parse('the output has "{text}"'))
def _output_has(world: CliWorld, text: str) -> None:
    assert world.result is not None
    assert text in world.result.output, world.result.output


@then(parsers.parse('the run result is "{result}" with added {added:d}'))
def _run_result(world: CliWorld, clock: FakeClock, result: str, added: int) -> None:
    store = Store.open(world.db_path, writer=False, clock=clock)
    try:
        run = Repository(store).last_run("refresh")
    finally:
        store.close()
    assert run is not None
    assert (run.result, run.counts["added"]) == (result, added)


@then("no vendor request was made")
def _no_request(vendors: Vendors) -> None:
    assert vendors.primary.requests == []
    assert vendors.fallback.requests == []


@then("the message names the lock")
def _names_lock(world: CliWorld) -> None:
    assert world.result is not None
    assert "lock" in world.result.output


@then("no table has new rows")
@then("no data is written")
def _no_new_rows(world: CliWorld, vendors: Vendors, clock: FakeClock) -> None:
    if vendors.lock is not None:
        assert _counts(vendors.lock) == vendors.before
        return
    store = Store.open(world.db_path, writer=False, clock=clock)
    try:
        assert _counts(store) == vendors.before
    finally:
        store.close()
