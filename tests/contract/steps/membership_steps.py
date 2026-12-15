"""Steps for the api scenarios of features/membership.feature (TC-117, TC-173)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from pytest_bdd import given, parsers, then, when

from strikelens.marketdata import api
from strikelens.marketdata.store.db import Store
from strikelens.marketdata.store.repositories import Repository
from tests.contract.steps.common_steps import CliWorld
from tests.contract.steps.read_api_steps import ReadWorld
from tests.fakes import FakeClock

D = date.fromisoformat
FIXTURES = Path(__file__).parents[2] / "fixtures" / "membership"


@given(parsers.parse('full history starts on "{day}" for {index}'))
def _coverage(read: ReadWorld, day: str, index: str) -> None:
    Repository(read.reader.store).set_coverage(index, D(day), "snapshots")


@when(parsers.parse('I ask for the {index} members on "{day}"'))
def _members(read: ReadWorld, index: str, day: str) -> None:
    read.error = None
    try:
        with api.use_reader(read.reader):
            read.members = api.get_index_members(index, D(day))
    except Exception as exc:  # the Then steps check the error
        read.error = exc


@then(parsers.parse('the notices include "{code}" naming "{index}"'))
def _notice_names(read: ReadWorld, code: str, index: str) -> None:
    assert read.members is not None
    assert any(n.code == code and index in n.text for n in read.members.notices)


@given("recorded change-list responses")
def _recorded(world: CliWorld) -> None:
    world.config_data["membership"] = {
        "SP500": {
            "method": "change_list",
            "source": str(FIXTURES / "sp500_changes.json"),
            "parser": "sp500_changes",
        },
        "NDX": {
            "method": "change_list",
            "source": str(FIXTURES / "ndx_changes.json"),
            "parser": "ndx_changes",
        },
    }
    world.write_config()


@then("the SP500 members on a fixture date equal the expected set")
def _expected_set(world: CliWorld, clock: FakeClock) -> None:
    check = next(
        c
        for c in json.loads((FIXTURES / "expected_members.json").read_text())["checks"]
        if c["index"] == "SP500"
    )
    store = Store.open(world.db_path, writer=False, clock=clock)
    try:
        sids = Repository(store).member_sids("SP500", D(check["date"]))
        got = {Repository(store).ticker_of(s) for s in sids}
    finally:
        store.close()
    assert len(got) == check["count"]
    assert set(check["in"]) <= got and not set(check["out"]) & got
