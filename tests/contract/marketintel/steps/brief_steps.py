"""Steps for the api scenarios of specs/002 features/brief.feature (TC-090, TC-091)."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest
from pytest_bdd import given, parsers, then, when
from typer.testing import Result

from strikelens.config.marketintel import config_version, load_config
from strikelens.marketintel.store.db import IntelStore
from tests.marketintel.builders import IntelStoreBuilder, spec001_store
from tests.marketintel.conftest import IntelCli
from tests.marketintel.fakes import StepScript

D06 = date(2026, 3, 6)
D09 = date(2026, 3, 9)
D10 = date(2026, 3, 10)
BEFORE_OPEN = datetime(2026, 3, 10, 12, 0, tzinfo=UTC)  # the brief time; the open is 13:30Z
AFTER_OPEN = datetime(2026, 3, 10, 13, 31, tzinfo=UTC)
STORED = "Market brief 2026-03-10\n\nStored line one.\nStored line two.\n\nNot investment advice."
ALL_OK = {"regime": "ok", "breadth": "ok"}
_HOUR = timedelta(hours=1)


class BriefWorld:
    """The state of the TC-090 and TC-091 scenarios."""

    result: Result | None = None


@pytest.fixture
def brief_world() -> BriefWorld:
    return BriefWorld()


def _version(cli: IntelCli) -> str:
    return config_version(load_config(cli.intel_path))


def _snapshot(cli: IntelCli, data_date: date, revision: int = 1, *, run: str = "seed") -> None:
    """Write one snapshot of the CLI configuration version, made one hour before the clock."""
    spec001_store(cli.tmp, cli.clock, {"SPY": [(D09, Decimal("100"))]})
    with IntelStore.open(cli.tmp / "marketintel.duckdb", writer=True, clock=cli.clock) as store:
        IntelStoreBuilder(store, cli.clock).snapshot(
            data_date,
            _version(cli),
            revision,
            created_at=cli.clock.now() - _HOUR,
            sections=ALL_OK,
            run_id=f"{run}-{data_date}-{revision}",
        )


_HOUR = BEFORE_OPEN - datetime(2026, 3, 10, 11, 0, tzinfo=UTC)


@given('the brief of "2026-03-10" is stored and the snapshot of "2026-03-09" has a later revision')
def _stored_brief(intel_cli: IntelCli) -> None:
    intel_cli.clock.set(AFTER_OPEN)
    _snapshot(intel_cli, D09, 1)
    with IntelStore.open(
        intel_cli.tmp / "marketintel.duckdb", writer=True, clock=intel_cli.clock
    ) as store:
        builder = IntelStoreBuilder(store, intel_cli.clock)
        builder.brief(D10, data_date=D09, config_version=_version(intel_cli), content=STORED)
        builder.snapshot(D09, _version(intel_cli), 2, sections=ALL_OK, run_id="seed-rev2")


@given("the snapshot exists with all sections ok, before open")
def _before_open(intel_cli: IntelCli) -> None:
    intel_cli.clock.set(BEFORE_OPEN)
    _snapshot(intel_cli, D09)


@given("the snapshot exists with all sections ok, after open")
def _after_open(intel_cli: IntelCli) -> None:
    intel_cli.clock.set(AFTER_OPEN)
    _snapshot(intel_cli, D09)


@given("no snapshot after the wait")
def _no_snapshot(intel_cli: IntelCli) -> None:
    """Only the snapshot of 2026-03-06 exists. The scripted analysis is too slow to finish."""
    intel_cli.clock.set(BEFORE_OPEN)
    _snapshot(intel_cli, D06)
    intel_cli.runner.scripts["analysis"] = StepScript(duration_seconds=2 * 60 * 60)


@given("any state")
def _any_state(intel_cli: IntelCli) -> None:
    intel_cli.clock.set(BEFORE_OPEN)


@when(parsers.parse('I run "{command}"'), target_fixture="ran")
def _run(intel_cli: IntelCli, brief_world: BriefWorld, command: str) -> bool:
    brief_world.result = intel_cli.run(command)
    return True


@then("the output is the stored content of version 1")
def _stored_content(brief_world: BriefWorld) -> None:
    result = brief_world.result
    assert result is not None
    assert result.exit_code == 0, result.output
    assert result.output.rstrip("\n") == STORED


@then(parsers.parse('the exit code is {code:d} and the output contains "{text}"'))
def _exit_code(brief_world: BriefWorld, code: int, text: str) -> None:
    result = brief_world.result
    assert result is not None
    assert result.exit_code == code, result.output
    assert text in result.output, result.output
